"""Cross-library search, source details, marking and deletion scope."""
from pathlib import Path
import hashlib
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.app import App, Store
from wordmoment.vocabulary import LibraryManager, tsv_bytes


def run():
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        seed = folder / 'seed.tsv'
        seed.write_bytes(tsv_bytes([('apple', 'n. 苹果'), ('banana', 'n. 香蕉')]))
        manager = LibraryManager(folder / 'libraries', seed)
        first = manager.create_empty('随手记')
        second = manager.create_empty('阅读词汇')
        manager.add_word(first.id, ('apple', 'n. 苹果'))
        manager.add_word(second.id, ('apple', 'n. 苹果树'))
        store = Store(folder / 'state.sqlite3')
        store.add([('orphan', 'n. 已移除词条')])
        root = tk.Tk()
        root.withdraw()
        errors = []
        root.report_callback_exception = lambda *args: errors.append(args)
        app = App(root, store, manager)
        root.after_cancel(app.timer_id)
        try:
            active = app.active_library
            assert '全部词库' in app.list_library_menu['values']
            app.list_library_choice.set('全部词库')
            app.select_list_library()
            app.search.set('apple')
            app.refresh_list()
            children = app.tree.get_children()
            assert len(children) == 2 and app.active_library == active
            item = next(i for i in children if app.list_rows[i][2] == 'n. 苹果')
            assert '默认词库' in app.tree.set(item, 'source')
            assert '随手记' in app.tree.set(item, 'source')
            app.tree.selection_set(item)
            app.selection_changed()
            assert '随手记' in app.selection_source.get()
            assert app.delete_button.disabled
            with patch.object(manager, 'delete_words') as delete:
                app.delete_selected()
                delete.assert_not_called()
            app.mark_selected('priority', 1)
            assert all(w[4] for w in app.list_rows.values())
            app.multi_select.set(True)
            assert 'source' in app.tree['displaycolumns']
            app.update_library_options()
            assert app.list_library is None and app.list_library_choice.get() == '全部词库'
            app.search.set('orphan')
            app.refresh_list()
            assert not app.tree.get_children() and not app.selection_source.get()
            app.list_library_choice.set(first.name)
            app.select_list_library()
            app.search.set('apple')
            app.refresh_list()
            app.tree.selection_set(app.tree.get_children()[0])
            app.selection_changed()
            assert not app.delete_button.disabled
            # Removing one membership updates sources without losing the other.
            manager.delete_words(first.id, manager.read(first),
                hashlib.sha256(first.path.read_bytes()).hexdigest())
            app.list_library_choice.set('全部词库')
            app.select_list_library()
            assert all('随手记' not in app.tree.set(i, 'source') for i in app.tree.get_children())
            first.path.write_bytes(tsv_bytes([(f'extra{i}', 'n. 分页词条') for i in range(300)]))
            app.search.set('')
            app.select_list_library()
            page_one = set(app.tree.get_children())
            assert len(page_one) == 250 and not app.next_page.disabled
            app.select_all_visible()
            assert len(app.tree.selection()) == 250
            app.next_page.invoke()
            assert 0 < len(app.tree.get_children()) < 250 and not app.tree.selection()
            assert not page_one.intersection(app.tree.get_children())
            app.search.set('extra299')
            app.refresh_list()
            assert app.list_page == 0 and len(app.tree.get_children()) == 1
            assert '随手记' in app.tree.set(app.tree.get_children()[0], 'source')
            assert not errors, errors
        finally:
            app.quit()
    print('All-library GUI passed: sources, same/different meanings, marks, filters, '
          'scope persistence, historical exclusion and deletion guard')


if __name__ == '__main__':run()
