"""真实进程竞争、崩溃恢复与启动故障回归；只使用临时数据。"""
from contextlib import ExitStack
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment import app
from wordmoment.concurrency import SingleInstance, exclusive_file_lock
from wordmoment.repositories import ProgressRepository


class ProcessLockTests(unittest.TestCase):
    def child(self, folder, code):
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
        process = subprocess.Popen(
            [sys.executable, '-u', '-c', code, str(folder)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=env)
        self.addCleanup(self.stop, process)
        return process

    @staticmethod
    def stop(process):
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=10)

    def test_competing_processes_have_exactly_one_owner(self):
        with tempfile.TemporaryDirectory() as folder:
            code = (
                'import sys; from wordmoment.concurrency import SingleInstance; '
                'sys.stdin.readline(); lock=SingleInstance(sys.argv[1]); '
                'print(lock.acquire(), flush=True); sys.stdin.readline(); lock.release()')
            children = [self.child(folder, code) for _ in range(6)]
            try:
                for child in children:
                    child.stdin.write('start\n')
                    child.stdin.flush()
                results = [child.stdout.readline().strip() for child in children]
                self.assertEqual(results.count('True'), 1, results)
                self.assertEqual(results.count('False'), 5, results)
            finally:
                for child in children:
                    self.stop(child)

    def test_killed_process_releases_lock_and_recovers_leftovers(self):
        with tempfile.TemporaryDirectory() as folder:
            child = self.child(folder,
                'import sys; from wordmoment.concurrency import SingleInstance; '
                'lock=SingleInstance(sys.argv[1]); print(lock.acquire(), flush=True); '
                'sys.stdin.readline()')
            try:
                self.assertEqual(child.stdout.readline().strip(), 'True')
                contender = SingleInstance(folder)
                self.assertFalse(contender.acquire())
                self.stop(child)
                self.assertTrue(contender.acquire())
                contender.release()
            finally:
                self.stop(child)

    def test_damaged_diagnostics_cannot_steal_live_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            first, second = SingleInstance(folder), SingleInstance(folder)
            self.assertTrue(first.acquire())
            try:
                (first.path / 'pid').unlink()
                (first.path / 'stamp').write_text('0', encoding='ascii')
                self.assertFalse(second.acquire())
            finally:
                first.release()
            self.assertTrue(second.acquire())
            second.release()

    def test_nonempty_lock_file_still_locks_first_byte(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'words.tsv'
            (Path(folder) / '.lock').write_bytes(b'existing lock data')
            child = self.child(folder,
                'import sys; from pathlib import Path; '
                'from wordmoment.concurrency import exclusive_file_lock; '
                'print("ready", flush=True); '
                'ctx=exclusive_file_lock(Path(sys.argv[1])/"words.tsv"); '
                'ctx.__enter__(); print("locked", flush=True); ctx.__exit__(None,None,None)')
            try:
                with exclusive_file_lock(target):
                    self.assertEqual(child.stdout.readline().strip(), 'ready')
                    # 子进程成功加锁后才创建标记；用 communicate 超时验证它在等待。
                    with self.assertRaises(subprocess.TimeoutExpired):
                        child.communicate(timeout=0.3)
                out, err = child.communicate(timeout=10)
                self.assertIn('locked', out, err)
                self.assertEqual(child.returncode, 0, err)
            finally:
                self.stop(child)

    def test_initialization_failure_releases_kernel_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            first = SingleInstance(folder)
            with patch.object(first, '_write_stamp', side_effect=OSError('disk full')):
                with self.assertRaises(OSError):
                    first.acquire()
            second = SingleInstance(folder)
            self.assertTrue(second.acquire())
            second.release()


class StartupTests(unittest.TestCase):
    def test_tick_retries_after_database_error_and_recovers(self):
        from types import SimpleNamespace
        state = SimpleNamespace(root=Mock(), dialogs=[], next_maintenance=float('inf'),
            update_display_controls=Mock(side_effect=[sqlite3.OperationalError('locked'),
                sqlite3.OperationalError('locked'), None]),
            card_enabled=False, can_display=False, hide=Mock(), notify=Mock(), tick=Mock())
        with patch('wordmoment.app.logging.getLogger') as logger:
            app.App.tick(state)
            self.assertEqual(state.root.after.call_args.args[0], 5000)
            app.App.tick(state)
            logger.return_value.exception.assert_called_once()
            state.notify.assert_called_once()
            app.App.tick(state)
        self.assertFalse(state._tick_error)
        self.assertEqual(state.root.after.call_args.args[0], app.config.CARD_TICK_MS)
        state.hide.assert_called_once()

    def test_unwritable_data_directory(self):
        with patch.object(app, 'data_dir', side_effect=PermissionError('read only')), \
             patch.object(app.messagebox, 'showerror') as dialog, \
             self.assertLogs(level='ERROR'):
            app.main()
        dialog.assert_called_once()

    def test_duplicate_start_does_not_open_database(self):
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(app, 'data_dir', return_value=Path(folder)), \
             patch.object(app, 'configure_logging'), \
             patch.object(app, 'SingleInstance') as lock, \
             patch.object(app, 'Store') as store, \
             patch.object(app.messagebox, 'showerror') as dialog:
            lock.return_value.acquire.return_value = False
            app.main()
            store.assert_not_called()
            dialog.assert_called_once()

    def run_failure(self, stage):
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            stack.enter_context(patch.object(app, 'data_dir', return_value=Path(folder)))
            stack.enter_context(patch.object(app, 'configure_logging'))
            instance = stack.enter_context(patch.object(app, 'SingleInstance')).return_value
            store_factory = stack.enter_context(patch.object(app, 'Store'))
            root_factory = stack.enter_context(patch.object(app.tk, 'Tk'))
            application = stack.enter_context(patch.object(app, 'App'))
            dialog = stack.enter_context(patch.object(app.messagebox, 'showerror'))
            stack.enter_context(patch.object(app, 'enable_dpi_awareness'))
            if stage == 'database':
                store_factory.side_effect = sqlite3.DatabaseError('corrupt database')
            elif stage == 'window':
                root_factory.side_effect = app.tk.TclError('no display')
                dialog.side_effect = app.tk.TclError('no display')
            else:
                application.side_effect = ValueError('broken library')
            with self.assertLogs(level='ERROR'):
                app.main()
            instance.release.assert_called_once()
            if stage != 'database':
                store_factory.return_value.close.assert_called_once()
            if stage == 'application':
                root_factory.return_value.destroy.assert_called_once()

    def test_database_failure(self):
        self.run_failure('database')

    def test_window_and_error_dialog_failure(self):
        self.run_failure('window')

    def test_application_initialization_failure(self):
        self.run_failure('application')

    def test_repository_initialization_failure_closes_connection(self):
        connection = Mock()
        with patch('wordmoment.repositories.sqlite3.connect', return_value=connection), \
             patch('wordmoment.repositories.migrations.migrate', side_effect=sqlite3.DatabaseError):
            with self.assertRaises(sqlite3.DatabaseError):
                ProgressRepository('unused.sqlite3')
        connection.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
