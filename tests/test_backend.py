"""后端基础能力回归：配置、领域逻辑、迁移、并发与维护。"""
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from wordmoment import config, domain, maintenance, migrations
from wordmoment.concurrency import SingleInstance, exclusive_file_lock


class ConfigTests(unittest.TestCase):
    def test_environment_override_and_library_root(self):
        env = {'WORDMOMENT_DATA': 'data', 'WORDMOMENT_LIBRARIES': 'libs'}
        self.assertEqual(config.resolve_data_dir('win32', Path('home'), env),
                         Path('data'))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'pyproject.toml').write_text('', encoding='utf-8')
            self.assertEqual(
                config.resolve_library_dir(root, {}, root / 'data'),
                root / '词库')
            self.assertEqual(
                config.resolve_library_dir(root, env, root / 'data'),
                Path('libs'))


class DomainTests(unittest.TestCase):
    def test_weights_and_candidate_filtering(self):
        rows = [(1, 'a', 'n. 甲', 0, 1), (2, 'b', 'n. 乙', 0, 0),
                (3, 'c', 'n. 丙', 1, 0)]
        self.assertEqual(domain.priority_weights(rows[:2], [5, 0]), [0.5, 1.0])
        self.assertEqual([row[0] for row in domain.active_candidates(rows)], [1, 2])
        self.assertEqual([row[0] for row in domain.active_candidates(rows, last_id=1)], [2])
        self.assertEqual([row[0] for row in domain.active_candidates(rows[:1], last_id=1)], [1])


class MigrationTests(unittest.TestCase):
    def test_schema_meta_and_legacy_index(self):
        with tempfile.TemporaryDirectory() as folder:
            db = sqlite3.connect(Path(folder) / 'state.sqlite3')
            db.executescript(
                'CREATE TABLE words(id INTEGER PRIMARY KEY,english TEXT,pos TEXT,'
                'meaning TEXT,key TEXT);'
                "INSERT INTO words VALUES(1,'old','n.','旧','old');"
                'CREATE TABLE events(id INTEGER PRIMARY KEY,word_id INTEGER,'
                'day TEXT,at TEXT);'
                "INSERT INTO events VALUES(1,1,'2000-01-01','now');")
            previous = migrations.migrate(db)
            self.assertEqual(previous, 0)
            self.assertNotIn('pos', {r[1] for r in db.execute('PRAGMA table_info(words)')})
            self.assertEqual(db.execute('SELECT version FROM schema_meta').fetchone()[0],
                             migrations.CURRENT_SCHEMA)
            self.assertEqual(db.execute('SELECT word_id FROM events').fetchone()[0], -1)
            db.close()


class ConcurrencyTests(unittest.TestCase):
    def test_single_instance_and_file_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first, second = SingleInstance(root), SingleInstance(root)
            self.assertTrue(first.acquire())
            self.assertFalse(second.acquire())
            first.release()
            self.assertTrue(second.acquire())
            second.release()
            with exclusive_file_lock(root / 'words.tsv'):
                self.assertTrue((root / '.lock').exists())
            self.assertFalse((root / '.running').exists())


class MaintenanceTests(unittest.TestCase):
    def test_backup_prune_event_retention_and_rollup(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            backups = root / 'backups'
            backups.mkdir()
            (backups / 'original.tsv').write_text('', encoding='utf-8')
            for index in range(25):
                (backups / f'20261210-12{index:04d}-abcdef12.tsv').write_text(
                    '', encoding='utf-8')
            self.assertEqual(maintenance.prune_backups(backups, 20), 5)
            self.assertTrue((backups / 'original.tsv').exists())
            self.assertEqual(len(list(backups.glob('2026*.tsv'))), 20)

            db = sqlite3.connect(root / 'events.sqlite3')
            db.execute('CREATE TABLE events(id INTEGER PRIMARY KEY,word_id INTEGER,'
                       'day TEXT,at TEXT)')
            old = time.strftime('%Y-%m-%d', time.localtime(time.time() - 60 * 86400))
            today = time.strftime('%Y-%m-%d')
            db.executemany('INSERT INTO events(word_id,day,at) VALUES(?,?,?)',
                           [(1, old, 'old'), (2, today, 'now'), (2, today, 'now')])
            self.assertEqual(maintenance.compact_events(db, 30), 1)
            self.assertEqual(maintenance.rebuild_daily_rollup(db), 1)
            self.assertEqual(
                db.execute('SELECT displays,unique_words FROM daily_stats').fetchone(),
                (2, 1))
            db.close()


if __name__ == '__main__':
    unittest.main()
