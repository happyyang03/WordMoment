"""Large-list refresh, scrolling and rotation regression on temporary data."""
from pathlib import Path
import statistics
import sys
import tempfile
import time
import tkinter as tk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.app import App, Store
from wordmoment.vocabulary import LibraryManager, tsv_bytes


def run():
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        seed = folder / 'seed.tsv'
        seed.write_bytes(tsv_bytes([(f'word{i}', 'n. 测试') for i in range(5000)]))
        manager = LibraryManager(folder / 'libraries', seed)
        store = Store(folder / 'state.sqlite3')
        root = tk.Tk()
        root.withdraw()
        errors = []
        root.report_callback_exception = lambda *args: errors.append(args)
        app = App(root, store, manager)
        root.after_cancel(app.timer_id)
        try:
            today = time.strftime('%Y-%m-%d')
            with store.db:
                store.db.executemany('INSERT INTO events(word_id,day,at) VALUES(?,?,?)',
                                     [(i % 5000 + 1, today, 'now') for i in range(50000)])
            def measure(fn):
                samples = []
                for _ in range(5):
                    start = time.perf_counter()
                    fn()
                    samples.append((time.perf_counter() - start) * 1000)
                return round(statistics.median(samples), 2)

            with patch.object(app.tree, 'delete', wraps=app.tree.delete) as delete:
                timing = {'list_refresh_ms': measure(app.refresh_list),
                          'stats_ms': measure(store.stats)}
                delete.assert_not_called()
                app.set_card_enabled(True)
                app.next_word()
                delete.assert_not_called()
            assert store.stats() == (50002, 5000, 50002, 5000)
            root.deiconify()
            app.tabs.select(app.pages['单词列表'])
            root.update()
            item = app.tree.get_children()[2500]
            app.tree.selection_set(item)
            app.tree.focus(item)
            app.tree.yview_moveto(0.5)
            root.update()
            scroll = app.tree.yview()[0]
            app.mark_word(int(item), 'priority', True)
            root.update()
            assert app.tree.selection() == (item,) and app.tree.focus() == item
            assert abs(app.tree.yview()[0] - scroll) < 0.01
            assert app.list_rows[item][4] == 1
            app.search.set('not-a-matching-word')
            app.refresh_list()
            assert not app.tree.get_children() and not app.tree.selection()
            assert not errors, errors
            print('Responsiveness GUI passed: unchanged refresh/rotation do not rebuild; '
                  'marking retains scroll/focus/selection; filtering clears hidden selection')
            print('Median of 5 runs, 5000 words / 50000 events:', timing)
        finally:
            app.quit()


if __name__ == '__main__':
    run()
