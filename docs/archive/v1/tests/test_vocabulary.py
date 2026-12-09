import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.app import Store
from wordmoment.vocabulary import LibraryManager, inspect_file, tsv_bytes, valid_name, DEFAULT


def workbook(formula=False):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        z.writestr('xl/workbook.xml','''<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="词汇" sheetId="1" r:id="rId1"/></sheets></workbook>''')
        z.writestr('xl/_rels/workbook.xml.rels','''<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>''')
        row=''.join(f'<c r="{column}1" t="inlineStr"><is><t>{value}</t></is></c>' for column,value in zip('ABC',('journey','n.','旅程')))
        if formula:
            row='<c r="A1"><f>1+1</f><v>2</v></c>'+row[row.index('<c r="B1"'):]
        z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1">{row}</row></sheetData></worksheet>')
    return out.getvalue()


class VocabularyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.seed=self.root/'seed.tsv'
        self.seed.write_bytes(tsv_bytes([('hello','int.','你好'),('quiet','adj.','安静')]))
        self.manager=LibraryManager(self.root/'词库',self.seed)

    def tearDown(self):
        self.temp.cleanup()

    def source(self,name,text,encoding='utf-8'):
        p=self.root/name
        p.write_bytes(text if isinstance(text,bytes) else text.encode(encoding))
        return p

    def test_clean_and_report_without_import(self):
        source=self.source('raw.csv','\ufeffenglish,pos,meaning\n Journey , n. ,"旅程\n  路途"\njourney,N.,旅程 路途\n\n')
        before={p.name for p in self.manager.root.iterdir()}
        report=self.manager.inspect(source,'旅行词汇')
        self.assertTrue(report.ok,report.text())
        self.assertEqual(report.rows,[('journey','N.','旅程 路途')])
        self.assertEqual(report.duplicates,1)
        self.assertEqual(report.blank,1)
        self.assertTrue(Path(report.report_path).is_file())
        self.assertEqual({p.name for p in self.manager.root.iterdir()}-before,{'_reports'})
        self.assertFalse((self.manager.root/'旅行词汇').exists())
        self.assertTrue(json.loads(Path(report.report_path).read_text(encoding='utf-8'))['can_import'])

    def test_formats_and_encodings(self):
        for name,text,encoding in [
            ('a.tsv','英文\t词性\t中文释义\njourney\tn.\t旅程','utf-16'),
            ('a.txt','journey;n.;旅程','gb18030'),
            ('a.unknown','journey|n.|旅程','utf-8'),
            ('a.json',json.dumps([{'english':'journey','pos':'n.','meaning':'旅程'}]),'utf-8'),
            ('b.json',json.dumps({'words':[['journey','n.','旅程']]}),'utf-8'),
            ('a.xlsx',workbook(),'utf-8')]:
            with self.subTest(name=name):
                report=inspect_file(self.source(name,text,encoding),'词汇')
                self.assertTrue(report.ok,report.text())
                self.assertEqual(report.rows,[('journey','n.','旅程')])

    def test_errors_block_entire_import(self):
        for filename,text in [('bad.csv','word,n.,词\nbroken,,缺少词性\n中文,n.,错误'),
                ('bad.json','[{"english":"a","meaning":"错误"}]'),
                ('bad.xlsx',workbook(True)),('bad.pdf',b'%PDF-1.0'),
                ('long.tsv','word\tn.\t'+'长'*301),('empty.csv','english,pos,meaning\n')]:
            with self.subTest(filename=filename):
                report=self.manager.inspect(self.source(filename,text),'错误词汇')
                self.assertFalse(report.ok)
                self.assertTrue(report.errors)
                with self.assertRaises(ValueError): self.manager.commit(report,confirmed=True)
                self.assertFalse((self.manager.root/'错误词汇').exists())

    def test_name_safety(self):
        for name in ('../outside','a/b','CON','NUL.txt','a.','.hidden','a:b','_reports','_private',''):
            with self.subTest(name=name), self.assertRaises(ValueError): valid_name(name)

    def test_confirmation_changed_source_and_duplicate_name(self):
        source=self.source('source.csv','journey,n.,旅程')
        report=self.manager.inspect(source,'旅行')
        with self.assertRaises(ValueError): self.manager.commit(report)
        source.write_text('changed,n.,变化',encoding='utf-8')
        with self.assertRaises(ValueError): self.manager.commit(report,confirmed=True)
        report=self.manager.inspect(source,'旅行')
        lib=self.manager.commit(report,confirmed=True)
        self.assertEqual(self.manager.read(lib),[('changed','n.','变化')])
        self.assertEqual(lib.path.suffix,'.tsv')
        self.assertEqual(lib.path.read_bytes(),tsv_bytes(report.rows))
        self.assertFalse(self.manager.inspect(source,'旅行').ok)

    def test_single_custom_default_backups_and_reset(self):
        custom=self.manager.commit(self.manager.inspect(self.source('a.csv','journey,n.,旅程'),'旅行'),confirmed=True)
        baseline=self.manager.get('default').path.read_bytes()
        count,backup=self.manager.add_word(custom.id,('calm','adj.','平静'))
        self.assertEqual(count,1)
        self.assertIsNone(backup)
        self.assertFalse((custom.directory/'backups').exists())
        with self.assertRaises(ValueError): self.manager.add_word('default',('bad','','错误'))
        self.assertFalse((self.manager.default/'backups').exists())
        count,backup=self.manager.add_word('default',('calm','adj.','平静'))
        self.assertEqual(count,1)
        self.assertEqual(backup.read_bytes(),baseline)
        original=self.manager.default/'backups/original.tsv'
        self.assertEqual(original.read_bytes(),baseline)
        self.manager.add_word('default',('bright','adj.','明亮'))
        self.assertEqual(original.read_bytes(),baseline)
        count,backup=self.manager.add_word('default',('bright','adj.','明亮'))
        self.assertEqual((count,backup),(0,None))
        custom_before=custom.path.read_bytes()
        self.manager.reset_default()
        self.assertEqual(self.manager.get('default').path.read_bytes(),baseline)
        self.assertEqual(custom.path.read_bytes(),custom_before)

    def test_failed_write_leaves_original_intact(self):
        path=self.manager.get('default').path
        before=path.read_bytes()
        with patch('wordmoment.vocabulary.os.replace',side_effect=OSError('disk error')):
            with self.assertRaises(OSError): self.manager.add_word('default',('new','adj.','新的'))
        self.assertEqual(path.read_bytes(),before)

    def test_upgrades_preserve_user_files_and_stable_metadata(self):
        self.manager.add_word('default',('custom','adj.','自定义'))
        path=self.manager.get('default').path
        before=path.read_bytes()
        metadata=(path.parent/'meta.json').read_bytes()
        self.seed.write_bytes(tsv_bytes([('replacement','n.','不应覆盖')]))
        newer=LibraryManager(self.manager.root,self.seed)
        self.assertEqual(newer.get('default').path.read_bytes(),before)
        self.assertEqual((path.parent/'meta.json').read_bytes(),metadata)

    def test_legacy_migration_selection_and_progress(self):
        store=Store(self.root/'old.sqlite3')
        try:
            store.add([('hello','int.','你好'),('legacy','adj.','历史自定义')])
            original_id=store.words()[0][0]
            store.record(original_id)
            store.mark(original_id,'mastered',1)
            self.manager.synchronize(store)
            libraries=self.manager.libraries()
            migrated=next(lib for lib in libraries if lib.name=='历史自定义词库')
            self.assertEqual([w[1] for w in store.words(migrated.id)],['legacy'])
            self.assertEqual({w[1] for w in store.words('default')},{'hello','quiet'})
            self.assertEqual(store.words('default')[0][0],original_id)
            self.assertEqual(store.choose(library_id='default')[1],'quiet')
            self.assertEqual(store.choose(library_id=migrated.id)[1],'legacy')
            self.assertEqual(store.stats(),(1,1,1,1))
            # A second launch must not rewrite source files or create more migrated folders.
            before={lib.path:lib.path.read_bytes() for lib in libraries}
            self.manager.synchronize(store)
            self.assertEqual(len(self.manager.libraries()),2)
            self.assertEqual(before,{p:p.read_bytes() for p in before})
            migrated.directory.rename(self.manager.root/'历史词汇改名')
            self.manager.synchronize(store)
            self.assertEqual(self.manager.get(migrated.id).name,'历史词汇改名')
            self.assertEqual(store.choose(library_id=migrated.id)[1],'legacy')
        finally:
            store.db.close()

    def test_external_file_updates_and_unknown_version_are_not_overwritten(self):
        store=Store(self.root/'test.sqlite3')
        try:
            self.manager.synchronize(store)
            lib=self.manager.commit(self.manager.inspect(self.source('a.csv','journey,n.,旅程'),'旅行'),confirmed=True)
            self.manager.synchronize(store)
            self.assertEqual(len(store.words(lib.id)),1)
            lib.path.write_bytes(tsv_bytes([('updated','adj.','已更新')]))
            self.manager.synchronize(store)
            self.assertEqual(store.words(lib.id)[0][1],'updated')
            meta=lib.directory/'meta.json'
            changed=json.loads(meta.read_text(encoding='utf-8'))
            changed['schema_version']=99
            meta.write_text(json.dumps(changed),encoding='utf-8')
            before=meta.read_bytes(),lib.path.read_bytes()
            warnings=self.manager.synchronize(store)
            self.assertTrue(warnings)
            self.assertEqual(store.words(lib.id),[])
            self.assertEqual(before,(meta.read_bytes(),lib.path.read_bytes()))
        finally:
            store.db.close()


if __name__=='__main__': unittest.main()
