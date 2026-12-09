from pathlib import Path
import hashlib
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.app import Store
from wordmoment.vocabulary import LibraryManager,tsv_bytes


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


class EmptyDeleteTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.seed=self.root/'seed.tsv'
        self.rows=[('hello','int.','你好'),('quiet','adj.','安静')]
        self.seed.write_bytes(tsv_bytes(self.rows))
        self.manager=LibraryManager(self.root/'词库',self.seed)

    def tearDown(self):self.temp.cleanup()

    def test_empty_create_restart_add_and_import(self):
        lib=self.manager.create_empty('空白词库')
        identity=(lib.directory/'meta.json').read_bytes()
        self.assertEqual(lib.path.read_bytes(),tsv_bytes([]))
        self.assertEqual(self.manager.read(lib),[])
        newer=LibraryManager(self.manager.root,self.seed)
        self.assertEqual(newer.read(newer.get(lib.id)),[])
        self.manager.add_word(lib.id,('hello','int.','你好'))
        source=self.root/'new.csv'
        source.write_text('quiet,adj.,安静',encoding='utf-8')
        report=self.manager.inspect(source,mode='existing',target_id=lib.id)
        self.manager.commit(report,confirmed=True)
        self.assertEqual(len(self.manager.read(lib)),2)
        self.assertEqual((lib.directory/'meta.json').read_bytes(),identity)
        self.assertFalse((lib.directory/'backups').exists())

    def test_custom_delete_is_scoped_and_preserves_progress(self):
        lib=self.manager.create_empty('我的词库')
        for row in self.rows:self.manager.add_word(lib.id,row)
        store=Store(self.root/'progress.sqlite3')
        try:
            self.manager.synchronize(store)
            word=store.words(lib.id)[0]
            store.record(word[0])
            store.mark(word[0],'mastered',1)
            count,backup=self.manager.delete_words(lib.id,[self.rows[0]],digest(lib.path))
            self.assertEqual((count,backup),(1,None))
            self.manager.synchronize(store)
            self.assertEqual(len(store.words(lib.id)),1)
            self.assertEqual(len(store.words('default')),2)
            self.assertEqual(store.stats(),(1,1,1,1))
            self.assertEqual(store.state('hello'),(1,0))
            self.manager.delete_words(lib.id,[self.rows[1]],digest(lib.path))
            newer=LibraryManager(self.manager.root,self.seed)
            newer.synchronize(store)
            self.assertEqual(newer.read(newer.get(lib.id)),[])
            self.assertIsNone(store.choose(library_id=lib.id))
            self.assertFalse((lib.directory/'backups').exists())
        finally:store.db.close()

    def test_default_delete_all_backs_up_and_restores(self):
        lib=self.manager.get('default')
        before=lib.path.read_bytes()
        count,backup=self.manager.delete_words('default',self.rows,digest(lib.path))
        self.assertEqual(count,2)
        self.assertEqual(backup.read_bytes(),before)
        self.assertEqual(self.manager.read(lib),[])
        self.manager.reset_default()
        self.assertEqual(lib.path.read_bytes(),before)

    def test_changed_file_or_stale_rows_block_deletion(self):
        lib=self.manager.get('default')
        before=lib.path.read_bytes()
        with self.assertRaises(ValueError):self.manager.delete_words(lib.id,[self.rows[0]],'invalid-hash')
        with self.assertRaises(ValueError):self.manager.delete_words(lib.id,[('absent','n.','不存在')],digest(lib.path))
        self.assertEqual(lib.path.read_bytes(),before)
        self.assertFalse((lib.directory/'backups').exists())

    def test_delete_write_failure_preserves_file(self):
        lib=self.manager.create_empty('用户词库')
        self.manager.add_word(lib.id,self.rows[0])
        before=lib.path.read_bytes()
        with patch('wordmoment.vocabulary.os.replace',side_effect=OSError('无法写入')):
            with self.assertRaises(OSError):self.manager.delete_words(lib.id,[self.rows[0]],digest(lib.path))
        self.assertEqual(lib.path.read_bytes(),before)

    def test_bulk_import_still_rejects_an_empty_upload(self):
        lib=self.manager.create_empty('空白库')
        source=self.root/'empty.tsv'
        source.write_bytes(tsv_bytes([]))
        report=self.manager.inspect(source,mode='existing',target_id=lib.id)
        self.assertFalse(report.ok)
        with self.assertRaises(ValueError):self.manager.commit(report,confirmed=True)
        self.assertEqual(self.manager.read(lib),[])


if __name__=='__main__':unittest.main()
