"""Bounded repeated-use regression on temporary files; not a long-running soak."""
from pathlib import Path
import hashlib
import sys
import tempfile
import tkinter as tk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.app import App, Store
from wordmoment.vocabulary import LibraryManager, tsv_bytes


def run():
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        seed = folder / 'seed.tsv'
        seed.write_bytes(tsv_bytes([(f'word{i}', 'n. 测试') for i in range(100)]))
        original = hashlib.sha256(seed.read_bytes()).hexdigest()
        manager = LibraryManager(folder / 'libraries', seed)
        personal = manager.create_empty('个人')
        path = folder / 'state.sqlite3'
        root = tk.Tk()
        root.withdraw()
        errors = []
        root.report_callback_exception = lambda *args: errors.append(args)
        store = Store(path)
        app = App(root, store, manager)
        root.after_cancel(app.timer_id)
        try:
            app.set_card_enabled(True)
            before = store.stats()[2]
            for i in range(120):
                app.next_word()
                if i % 10 == 0:
                    app.change_theme(('black', 'blue', 'purple')[i//10 % 3])
                    app.mark_current('priority')
                if i % 20 == 0:
                    manager.add_word(personal.id, (f'personal{i}', 'n. 个人词条'))
                    store.sync_library(personal.id, manager.read(personal))
                    app.list_library_choice.set('全部词库')
                    app.select_list_library()
                    app.search.set('personal')
                    app.refresh_list()
                    exported = folder / 'export.tsv'
                    manager.export(personal.id, exported)
                root.update()
            assert store.stats()[2] == before + 120
            assert len(manager.read(personal)) == 6
            assert hashlib.sha256(seed.read_bytes()).hexdigest() == original
            assert store.db.execute('PRAGMA integrity_check').fetchone() == ('ok',)
            assert len(root.tk.splitlist(root.tk.call('after', 'info'))) < 15
            assert not errors, errors
            expected = store.stats()
        finally:
            app.quit()
        store = Store(path)
        try:
            assert store.stats() == expected
            assert store.db.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        finally:
            store.close()
    print('Stress GUI passed: 120 rotations, 12 theme/mark changes, 6 imports/exports, '
          'bounded timers, unchanged default, SQLite integrity and restart persistence')


if __name__ == '__main__':run()
