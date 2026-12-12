"""设置和个人词库经过两次界面启动仍然保留。"""
from pathlib import Path
import shutil
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.app import App, Store
from wordmoment.vocabulary import LibraryManager, tsv_bytes


def run():
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        seed = folder/'seed.tsv'
        seed.write_bytes(tsv_bytes([('hello', '你好')]))
        manager = LibraryManager(folder/'stable'/'词库', seed)
        personal = manager.create_empty('我的单词')
        manager.add_word(personal.id, ('world', '世界'))
        path = folder/'words.sqlite3'
        store = Store(path)
        manager.synchronize(store)
        preferences = {'interval': 37, 'ui_font_size': 12, 'theme': 'blue',
                       'mask_english': True, 'mask_meaning': True, 'reduce_motion': True,
                       'active_library': personal.id, 'card_enabled': False,
                       'width': 480, 'height': 330, 'word_font_size': 42}
        store.set_many(preferences)
        word = store.words(personal.id)[0][0]
        store.record(word)
        store.mark(word, 'priority', True)
        store.close()
        package_root = folder/'old'/'src'/'wordmoment'
        shutil.copytree(Path(__file__).resolve().parents[1]/'src/wordmoment/data/v2', package_root/'data/v2')
        shutil.copytree(Path(__file__).resolve().parents[1]/'src/wordmoment/assets', package_root/'assets')
        for _ in range(2):
            store = Store(path)
            root = tk.Tk()
            root.withdraw()
            with patch('wordmoment.app.ROOT', package_root), \
                    patch('wordmoment.app.library_dir', return_value=folder/'stable'/'词库'), \
                    patch('wordmoment.app.data_dir', return_value=folder/'stable'), \
                    patch.dict('os.environ', {'WORDMOMENT_LIBRARIES': ''}):
                app = App(root, store)
            manager = app.libraries
            try:
                root.update()
                assert {key: store.get(key, None) for key in preferences} == preferences
                assert app.period == 37 and app.theme_id == 'blue'
                assert app.active_library == personal.id
                assert app.mask_english.get() and app.mask_meaning.get()
                assert app.config['width'] == 480 and app.config['height'] == 330
                assert store.state('world') == (0, 1)
                assert store.db.execute('SELECT COUNT(*) FROM events').fetchone()[0] == 1
                assert manager.read(manager.get(personal.id)) == [('world', '世界')]
            finally:
                app.quit()
    print('Upgrade GUI passed: saved settings, interval, library, marks and history survive two starts')


if __name__ == '__main__':
    run()
