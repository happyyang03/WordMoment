from pathlib import Path
import csv
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.app import Store, parse_words
from wordmoment.vocabulary import LibraryManager,inspect_file,tsv_bytes,merge_rows
from wordmoment.meanings import normalize_meaning,POS
ROOT=Path(__file__).resolve().parents[1]


class V2Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.seed=self.root/'seed.tsv'
        self.seed.write_bytes(tsv_bytes([('hello','int. 你好'),('quiet','adj. 安静')]))
        self.manager=LibraryManager(self.root/'词库',self.seed)
    def tearDown(self):self.temp.cleanup()
    def source(self,text,suffix='.csv'):
        p=self.root/('incoming'+suffix);p.write_text(text,encoding='utf-8');return p
    def test_two_columns_only(self):
        self.assertEqual(parse_words('english,meaning\nword,n. 词'),[('word','n. 词')])
        for text in ('english,pos,meaning\nword,n.,词','word,n.,词','word,',''):
            with self.subTest(text=text),self.assertRaises(ValueError):parse_words(text)
    def test_supported_files_only(self):
        for extension in ('.json','.xlsx','.docx','.txt'):
            self.assertFalse(inspect_file(self.source('word,n. 词',extension),'词库').ok)
    def test_meaning_groups(self):
        result=normalize_meaning('n. 树皮vt. 剥皮n. 狗叫adj. 棕色的')
        self.assertEqual(result,'n. 树皮；狗叫\nvt. 剥皮\nadj. 棕色的')
        self.assertTrue(all(len(POS.findall(line))==1 for line in result.splitlines()))
    def test_joint_and_fullwidth(self):
        self.assertEqual(normalize_meaning('a./ad. 最坏(的)'),'adj. 最坏(的)\nadv. 最坏(的)')
        self.assertEqual(normalize_meaning('n．城市'),'n. 城市')
    def test_no_invented_pos_and_phonetic_removed(self):
        self.assertEqual(normalize_meaning('马克思主义'),'马克思主义')
        self.assertEqual(normalize_meaning('[ˈwɜːd] n. 词'),'n. 词')
    def test_multiline_csv_roundtrip(self):
        rows=[('word','n. 词\nv. 措辞')]
        p=self.root/'words.tsv';p.write_bytes(tsv_bytes(rows))
        self.assertEqual(inspect_file(p,'词库').rows,rows)
    def test_empty_create_and_reopen(self):
        lib=self.manager.create_empty('我的词库')
        self.assertEqual(self.manager.read(lib),[])
        self.assertEqual(json.loads((lib.directory/'meta.json').read_text(encoding='utf-8'))['schema_version'],2)
        self.assertEqual(LibraryManager(self.manager.root,self.seed).read(lib),[])
    def test_latest_input_wins(self):
        p=self.source('word,n. 第一\nWORD,v. 第二\nword,n. 第一')
        report=self.manager.inspect(p,'新库')
        self.assertEqual(report.rows,[('word','n. 第一')]);self.assertEqual(report.duplicates,2)
    def test_confirm_cancel_and_file_change(self):
        p=self.source('word,n. 词');report=self.manager.inspect(p,'新库')
        with self.assertRaises(ValueError):self.manager.commit(report)
        self.assertFalse((self.manager.root/'新库').exists())
        p.write_text('new,n. 新',encoding='utf-8')
        with self.assertRaises(ValueError):self.manager.commit(report,confirmed=True)
    def test_target_change_protection(self):
        lib=self.manager.create_empty('个人')
        report=self.manager.inspect(self.source('hello,n. 新义'),mode='existing',target_id=lib.id)
        self.manager.add_word(lib.id,('other','n. 其他'))
        with self.assertRaises(ValueError):self.manager.commit(report,confirmed=True)
    def test_custom_updates_without_backup(self):
        lib=self.manager.create_empty('自定义')
        self.manager.add_word(lib.id,('word','n. 词'))
        report=self.manager.inspect(self.source('WORD,v. 措辞'),mode='existing',target_id=lib.id)
        self.manager.commit(report,confirmed=True)
        self.assertEqual(self.manager.read(lib),[('WORD','v. 措辞')])
        self.assertFalse((lib.directory/'backups').exists())
    def test_default_is_readonly(self):
        lib=self.manager.get('default');before=lib.path.read_bytes()
        with self.assertRaises(ValueError):self.manager.add_word(lib.id,('word','n. 词'))
        with self.assertRaises(ValueError):self.manager.delete_words(lib.id,self.manager.read(lib),hashlib.sha256(before).hexdigest())
        with self.assertRaises(ValueError):self.manager.inspect(self.source('word,n. 词'),mode='existing',target_id=lib.id)
        with self.assertRaises(ValueError):self.manager.reset_default()
        self.assertEqual(lib.path.read_bytes(),before)
    def test_delete_scoped_and_failed_write(self):
        lib=self.manager.create_empty('自定义');self.manager.add_word(lib.id,('hello','int. 你好'))
        digest=hashlib.sha256(lib.path.read_bytes()).hexdigest()
        with patch('wordmoment.vocabulary.os.replace',side_effect=OSError('disk')):
            with self.assertRaises(OSError):self.manager.delete_words(lib.id,self.manager.read(lib),digest)
        self.assertEqual(len(self.manager.read(lib)),1)
        self.manager.delete_words(lib.id,self.manager.read(lib),digest)
        self.assertEqual(len(self.manager.read(self.manager.get('default'))),2)
    def test_progress_and_selection(self):
        store=Store(self.root/'state.sqlite3')
        try:
            self.manager.synchronize(store);word=store.words('default')[0]
            store.record(word[0]);store.mark(word[0],'mastered',1);store.mark(word[0],'priority',1)
            personal=self.manager.create_empty('个人')
            self.manager.add_word(personal.id,('hello','n. 新释义'));self.manager.synchronize(store)
            self.assertEqual(store.state('hello'),(1,1));self.assertEqual(store.stats(),(1,1,1,1))
            self.assertEqual(store.choose(library_id='default')[1],'quiet')
        finally:store.db.close()
    def test_old_index_is_deleted(self):
        dbpath=self.root/'old.sqlite3';db=sqlite3.connect(dbpath)
        db.executescript("CREATE TABLE words(id INTEGER PRIMARY KEY,english TEXT,pos TEXT,meaning TEXT,key TEXT); INSERT INTO words VALUES(1,'old','n.','旧','old'); CREATE TABLE events(id INTEGER PRIMARY KEY,word_id INTEGER,day TEXT,at TEXT); INSERT INTO events VALUES(1,1,'2000-01-01','time'); CREATE TABLE library_members(library_id TEXT,word_id INTEGER);")
        db.close();store=Store(dbpath)
        try:
            self.assertNotIn('pos',{r[1] for r in store.db.execute('PRAGMA table_info(words)')})
            self.assertEqual(store.words(),[]);self.assertEqual(store.stats()[2:],(1,1))
        finally:store.db.close()
    def test_four_new_defaults(self):
        base=ROOT/'src/wordmoment/data/v2';m=LibraryManager(self.root/'all',base)
        expected={'cet4':3849,'cet6':5407,'postgraduate':4801,'ielts':5040}
        self.assertEqual({lib.id for lib in m.libraries()},set(expected))
        for lib in m.libraries():
            rows=m.read(lib);self.assertTrue(lib.is_default);self.assertEqual(len(rows),expected[lib.id])
            for english,meaning in rows:
                self.assertTrue(all(len(POS.findall(line))<=1 for line in meaning.splitlines()),english)
                self.assertNotRegex(meaning,r'[əɪʊɔæʌɑɛθðŋʃʒˈˌː]')
    def test_catalog_no_old_format(self):
        reports=json.loads((ROOT/'src/wordmoment/data/v2/conversion-report.json').read_text(encoding='utf-8'))
        self.assertTrue(all(not r['rejected'] and r['commit'] for r in reports))
        self.assertEqual(len(reports),4)


if __name__=='__main__':unittest.main()
