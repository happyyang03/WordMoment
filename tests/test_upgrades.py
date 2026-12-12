"""更新程序后用户数据延续与旧词库位置迁移。"""
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment import config, migrations
from wordmoment.app import Store
from wordmoment.upgrades import migrate_library_location
from wordmoment.vocabulary import LibraryManager, tsv_bytes


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.seed = self.root/'seed.tsv'
        self.seed.write_bytes(tsv_bytes([('hello', '你好')]))
        self.source = self.root/'old-program'/'词库'
        self.destination = self.root/'userdata'/'词库'
        self.manager = LibraryManager(self.source, self.seed)
        self.lib = self.manager.create_empty('个人')
        self.manager.add_word(self.lib.id, ('world', '世界'))

    def test_program_location_does_not_change_user_paths(self):
        data = config.resolve_data_dir('win32', self.root, {'LOCALAPPDATA': str(self.root)})
        for name in ('old-program', 'new-program'):
            program = self.root/name
            program.mkdir(exist_ok=True)
            (program/'pyproject.toml').touch()
            self.assertEqual(config.resolve_library_dir(program, {}, data), data/'词库')
        legacy = self.root/'DesktopWords'
        legacy.mkdir()
        (legacy/'words.sqlite3').touch()
        self.assertEqual(config.resolve_data_dir('win32', self.root, {'LOCALAPPDATA': str(self.root)}), legacy)

    def test_update_preserves_settings_events_marks_and_library_identity(self):
        self.destination.parent.mkdir()
        path = self.destination.parent/'words.sqlite3'
        store = Store(path)
        self.manager.synchronize(store)
        word = store.words(self.lib.id)[0][0]
        settings = {'interval': 37, 'theme': 'blue', 'mask_english': True,
                    'active_library': self.lib.id, 'custom_themes': [{'id': 'mine'}]}
        store.set_many(settings)
        store.record(word)
        store.mark(word, 'priority', True)
        store.mark(word, 'mastered', True)
        events = store.db.execute('SELECT * FROM events').fetchall()
        store.close()
        self.assertEqual(migrate_library_location(self.source, self.destination), [])
        self.seed.write_bytes(tsv_bytes([('hello', '更新的默认释义')]))
        updated = LibraryManager(self.destination, self.seed)
        store = Store(path)
        try:
            self.assertEqual(updated.synchronize(store), [])
            self.assertEqual(updated.read(updated.get(self.lib.id)), [('world', '世界')])
            self.assertEqual(store.db.execute('SELECT * FROM events').fetchall(), events)
            self.assertEqual(store.state('world'), (1, 1))
            self.assertEqual({key: store.get(key, None) for key in settings}, settings)
            self.assertEqual(store.words(self.lib.id)[0][0], word)
        finally:
            store.close()
        self.assertTrue(self.lib.path.exists())

    def test_repeat_does_not_overwrite_or_resurrect_deleted_library(self):
        self.assertEqual(migrate_library_location(self.source, self.destination), [])
        updated = LibraryManager(self.destination, self.seed)
        updated.add_word(self.lib.id, ('new', '新词'))
        self.assertEqual(migrate_library_location(self.source, self.destination), [])
        self.assertEqual(len(updated.read(updated.get(self.lib.id))), 2)
        shutil.rmtree(self.destination/self.lib.name)
        self.assertEqual(migrate_library_location(self.source, self.destination), [])
        self.assertFalse((self.destination/self.lib.name).exists())

    def test_conflicting_library_is_not_replaced(self):
        other = LibraryManager(self.destination, self.seed).create_empty('个人')
        before = (other.directory/'meta.json').read_bytes()
        self.assertTrue(migrate_library_location(self.source, self.destination))
        self.assertEqual((other.directory/'meta.json').read_bytes(), before)
        self.assertTrue(self.lib.path.exists())

    def test_failed_copy_leaves_source_and_no_partial_library(self):
        before = self.lib.path.read_bytes()
        with patch('wordmoment.upgrades.atomic_write', side_effect=OSError('写入失败')):
            self.assertTrue(migrate_library_location(self.source, self.destination))
        self.assertEqual(self.lib.path.read_bytes(), before)
        self.assertEqual(list(self.destination.iterdir()), [])
        self.assertEqual(migrate_library_location(self.source, self.destination), [])

    def test_future_database_is_rejected_before_modification(self):
        path = self.root/'future.sqlite3'
        with closing(sqlite3.connect(path)) as db:
            db.executescript('CREATE TABLE schema_meta(version INTEGER PRIMARY KEY, applied_at TEXT);'
                             f"INSERT INTO schema_meta VALUES({migrations.CURRENT_SCHEMA+1},'later');"
                             'CREATE TABLE private_content(value TEXT);'
                             "INSERT INTO private_content VALUES('keep');")
            db.commit()
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, '更新版本'):
            Store(path)
        self.assertEqual(path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
