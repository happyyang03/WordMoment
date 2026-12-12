"""程序重启与更新后的用户数据延续。"""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment import config, migrations
from wordmoment.app import Store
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
        self.manager = LibraryManager(self.destination, self.seed)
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
        self.assertEqual(config.resolve_data_dir('win32', self.root, {'LOCALAPPDATA': str(self.root)}), data)

    def test_update_preserves_settings_events_marks_and_library_identity(self):
        self.destination.parent.mkdir(exist_ok=True)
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
