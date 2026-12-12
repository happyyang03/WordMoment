"""后端基础能力回归：配置、领域逻辑、迁移、并发与维护。"""
from contextlib import closing
from pathlib import Path
import hashlib
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from wordmoment import config, domain, maintenance, migrations, vocabulary
from wordmoment import concurrency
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
                root / 'data' / '词库')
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
    def test_schema_initialization_and_reopen(self):
        with tempfile.TemporaryDirectory() as folder:
            with closing(sqlite3.connect(Path(folder) / 'state.sqlite3')) as db:
                self.assertEqual(migrations.migrate(db), 0)
                db.execute("INSERT INTO words(english,meaning,key) VALUES('word','词','word')")
                self.assertEqual(migrations.migrate(db), migrations.CURRENT_SCHEMA)
                self.assertEqual(db.execute('SELECT english FROM words').fetchone()[0], 'word')

    def test_unsupported_word_schema_is_rejected_without_data_loss(self):
        with tempfile.TemporaryDirectory() as folder:
            with closing(sqlite3.connect(Path(folder) / 'state.sqlite3')) as db:
                db.execute('CREATE TABLE words(id INTEGER PRIMARY KEY,english TEXT,pos TEXT,meaning TEXT,key TEXT)')
                db.execute("INSERT INTO words VALUES(1,'old','n.','旧','old')")
                with self.assertRaisesRegex(ValueError, '不受支持'):
                    migrations.migrate(db)
                self.assertEqual(db.execute('SELECT pos FROM words').fetchone()[0], 'n.')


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
                with exclusive_file_lock(root / 'words.tsv'):
                    self.assertTrue((root / '.lock').exists())
            self.assertFalse((root / '.running').exists())

    def test_crash_leftover_is_recoverable(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first = SingleInstance(root)
            self.assertTrue(first.acquire())
            first._stop.set()
            first._thread.join()
            first._lock_stream.close()  # 模拟进程退出时内核释放句柄。
            first.acquired = False
            (root / '.running' / 'pid').write_text('99999999', encoding='ascii')
            with patch('wordmoment.concurrency._pid_alive', return_value=False):
                second = SingleInstance(root)
                self.assertTrue(second._stale())
                self.assertTrue(second.acquire())
                self.assertTrue((root / '.running' / 'pid').exists())
                self.assertNotEqual(
                    (root / '.running' / 'pid').read_text(encoding='ascii'),
                    '99999999')
            second.release()
            self.assertFalse((root / '.running').exists())

    def test_long_running_instance_is_not_stale(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            instance = SingleInstance(root)
            self.assertTrue(instance.acquire())
            old = time.time() - 10 * 24 * 3600
            import os
            os.utime(root / '.running', (old, old))
            with patch('wordmoment.concurrency._pid_alive', return_value=True):
                self.assertFalse(SingleInstance(root)._stale())
            (root / '.running' / 'stamp').write_text(str(old), encoding='ascii')
            with patch('wordmoment.concurrency._pid_alive', return_value=True):
                self.assertTrue(SingleInstance(root)._stale())
            instance.release()


class LibraryLockTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        seed = self.root / 'seed.tsv'
        seed.write_bytes(vocabulary.tsv_bytes([('hello', 'int. 你好')]))
        self.manager = vocabulary.LibraryManager(self.root / '词库', seed)

    def tearDown(self):
        self.temp.cleanup()

    def test_read_verify_write_is_serialized(self):
        lib = self.manager.create_empty('个人')
        self.manager.add_word(lib.id, ('hello', 'int. 你好'))
        source = self.root / 'incoming.tsv'
        source.write_bytes(vocabulary.tsv_bytes([('world', 'n. 世界')]))
        report = self.manager.inspect(source, mode='existing', target_id=lib.id)
        started, proceed, done = threading.Event(), threading.Event(), threading.Event()
        original_read = self.manager.read
        observed = {}

        def paused_read(library):
            started.set()
            proceed.wait(5)
            return original_read(library)

        self.manager.read = paused_read

        def commit():
            try:
                self.manager.commit(report, confirmed=True)
                observed['ok'] = True
            except Exception as exc:
                observed['error'] = str(exc)
            finally:
                done.set()

        worker = threading.Thread(target=commit)
        worker.start()
        self.assertTrue(started.wait(5))
        self.assertFalse(done.wait(0.3), '校验到写入之间未持锁')
        proceed.set()
        self.assertTrue(done.wait(5))
        self.assertTrue(observed.get('ok'), observed)
        self.assertEqual(
            [row[0] for row in self.manager.read(lib)], ['hello', 'world'])


class MaintenanceTests(unittest.TestCase):
    def test_periodic_maintenance_runs_all_tasks(self):
        from wordmoment.services import MaintenanceService

        calls = []
        service = MaintenanceService(object())
        service.compact_events = lambda: calls.append('events') or 1
        service.rebuild_daily_stats = lambda: calls.append('daily') or 3
        self.assertEqual(
            service.run_periodic(), {'events': 1, 'daily_days': 3})
        self.assertEqual(calls, ['events', 'daily'])

    def test_event_retention_and_rollup(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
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
