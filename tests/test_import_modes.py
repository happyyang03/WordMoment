import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.vocabulary import LibraryManager, tsv_bytes, merge_rows


class ImportModeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.seed=self.root/'seed.tsv'
        self.seed.write_bytes(tsv_bytes([('Word','n.','旧释义'),('word','v.','旧动词义'),('quiet','adj.','安静')]))
        self.manager=LibraryManager(self.root/'词库',self.seed)

    def tearDown(self): self.temp.cleanup()

    def source(self,content):
        p=self.root/'incoming.csv'
        p.write_text(content,encoding='utf-8')
        return p

    def test_existing_import_preview_confirmation_and_backup(self):
        library=self.manager.get('default')
        baseline=library.path.read_bytes()
        report=self.manager.inspect(self.source('WORD,adj.,新释义\nnew,n.,新词\nquiet,adj.,安静'),'ignored',mode='existing',target_id='default')
        self.assertTrue(report.ok,report.text())
        self.assertEqual((report.added,report.updated,report.unchanged),(1,1,1))
        self.assertEqual(library.path.read_bytes(),baseline)
        with self.assertRaises(ValueError): self.manager.commit(report)
        self.assertEqual(library.path.read_bytes(),baseline)
        imported=self.manager.commit(report,confirmed=True)
        self.assertEqual(imported.id,'default')
        rows=self.manager.read(imported)
        self.assertEqual(rows,[('WORD','adj.','新释义'),('quiet','adj.','安静'),('new','n.','新词')])
        self.assertEqual((library.directory/'backups/original.tsv').read_bytes(),baseline)
        payload=json.loads(Path(report.report_path).read_text(encoding='utf-8'))
        self.assertEqual(payload['updated'],1)

    def test_last_occurrence_wins_even_if_it_repeats_an_earlier_row(self):
        report=self.manager.inspect(self.source('word,n.,第一条\nWORD,v.,第二条\nword,n.,第一条'),'新词库')
        self.assertEqual(report.rows,[('word','n.','第一条')])
        self.assertEqual(report.duplicates,2)
        self.assertEqual(report.added,1)

    def test_target_change_after_preview_blocks_commit(self):
        report=self.manager.inspect(self.source('word,n.,最新'),mode='existing',target_id='default')
        self.manager.add_word('default',('another','n.','其他'))
        current=self.manager.get('default').path.read_bytes()
        with self.assertRaisesRegex(ValueError,'词库已变化'):
            self.manager.commit(report,confirmed=True)
        self.assertEqual(self.manager.get('default').path.read_bytes(),current)

    def test_custom_single_updates_without_backup(self):
        custom=self.manager.commit(self.manager.inspect(self.source('word,n.,自定义旧义'),'自定义'),confirmed=True)
        initial=custom.path.read_bytes()
        default_before=self.manager.get('default').path.read_bytes()
        count,backup=self.manager.add_word(custom.id,('WORD','adj.','自定义新义'))
        self.assertEqual(count,1)
        self.assertIsNone(backup)
        self.assertEqual(self.manager.read(custom),[('WORD','adj.','自定义新义')])
        self.assertEqual(self.manager.get('default').path.read_bytes(),default_before)
        changed=custom.path.read_bytes()
        self.manager.reset_default()
        self.assertEqual(custom.path.read_bytes(),changed)
        self.assertFalse((custom.directory/'backups').exists())

    def test_backup_failure_prevents_import(self):
        lib=self.manager.get('default')
        before=lib.path.read_bytes()
        report=self.manager.inspect(self.source('word,n.,更新'),mode='existing',target_id=lib.id)
        with patch.object(self.manager,'backup_library',side_effect=OSError('备份失败')):
            with self.assertRaises(OSError):self.manager.commit(report,confirmed=True)
        self.assertEqual(lib.path.read_bytes(),before)

    def test_read_and_restart_do_not_collapse_untouched_multi_sense_file(self):
        lib=self.manager.get('default')
        before=lib.path.read_bytes()
        self.assertEqual(len(self.manager.read(lib)),3)
        newer=LibraryManager(self.manager.root,self.seed)
        self.assertEqual(newer.get('default').path.read_bytes(),before)
        rows,a,u,n=merge_rows(self.manager.read(lib),[('bright','adj.','明亮')])
        self.assertEqual(len(rows),4)
        self.assertEqual((a,u,n),(1,0,0))

    def test_default_restore_without_older_backups_is_repeatable(self):
        library=self.manager.get('default')
        library.path.write_bytes(tsv_bytes([('manual','n.','手动编辑')]))
        self.manager.reset_default()
        first=library.path.read_bytes()
        self.assertEqual(first,self.seed.read_bytes())
        self.manager.reset_default()
        self.assertEqual(library.path.read_bytes(),first)

    def test_updated_word_keeps_mastery_and_exposure_history(self):
        from wordmoment.app import Store
        store=Store(self.root/'progress.sqlite3')
        try:
            self.manager.synchronize(store)
            old_id=store.words('default')[0][0]
            store.mark(old_id,'mastered',1)
            store.mark(old_id,'priority',1)
            store.record(old_id)
            report=self.manager.inspect(self.source('WORD,adj.,新释义'),mode='existing',target_id='default')
            self.manager.commit(report,confirmed=True)
            self.manager.synchronize(store)
            self.assertEqual(store.state('word'),(1,1))
            self.assertEqual(store.stats(),(1,1,1,1))
            self.assertEqual([w[1] for w in store.candidates(library_id='default')],['quiet'])
        finally:
            store.db.close()


if __name__=='__main__':unittest.main()
