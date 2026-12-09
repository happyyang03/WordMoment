"""Run on a graphical desktop. Does not interact with actual user data."""
import sys
from pathlib import Path
import tempfile
import tkinter as tk
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.app import App, Store, enable_dpi_awareness
from unittest.mock import patch
from wordmoment.vocabulary import LibraryManager, tsv_bytes, atomic_write

with tempfile.TemporaryDirectory() as folder:
    store = Store(Path(folder) / 'test.sqlite3')
    store.add([('hello', 'int.', '你好'), ('calm', 'adj.', '平静的')])
    enable_dpi_awareness()
    root = tk.Tk()
    seed=Path(folder)/'seed.tsv'
    seed.write_bytes(tsv_bytes([tuple(w[1:4]) for w in store.words()]))
    manager=LibraryManager(Path(folder)/'词库',seed)
    app = App(root, store,manager)
    root.after_cancel(app.timer_id)
    root.update()
    assert root.title() == '词刻 · 仪表盘'
    assert len(app.tabs.tabs()) == 4
    assert app.period == 120
    app.preview()
    root.update()
    assert app.card.winfo_viewable()
    first = app.last_id
    app.show_word()
    root.update()
    assert app.last_id != first
    assert store.stats() == (2, 2, 2, 2)
    app.pause()
    root.update()
    assert not app.card.winfo_viewable()
    app.show_word()
    assert store.stats()[2] == 2
    app.restore()
    app.show_word()
    root.update()
    app.close_card()
    root.update()
    assert not app.card.winfo_viewable()
    app.show_word()
    assert store.stats()[2] == 3
    app.restore()
    app.preview()
    root.update()
    assert app.card.winfo_viewable()
    if sys.platform == 'win32':
        import ctypes
        style = ctypes.windll.user32.GetWindowLongW(ctypes.c_void_p(app.hwnd), -20)
        assert style & 0x08000000, 'WS_EX_NOACTIVATE missing'
    app.restore()
    with patch('wordmoment.app.idle_seconds', return_value=120), patch('wordmoment.app.time.monotonic', return_value=1000):
        before = store.stats()[2]
        app.tick()
        root.update_idletasks()
        assert app.card.winfo_viewable()
        assert store.stats()[2] == before + 1
        app.tick()
        assert store.stats()[2] == before + 1
    with patch('wordmoment.app.idle_seconds', return_value=120), patch('wordmoment.app.time.monotonic', return_value=1121):
        app.tick()
        assert store.stats()[2] == before + 2
    with patch('wordmoment.app.idle_seconds', return_value=0), patch.object(root, 'winfo_pointerxy', return_value=(-1,-1)):
        app.tick()
        root.update_idletasks()
        assert not app.card.winfo_viewable()
    app.preview()
    current = app.last_id
    app.mark_current('priority')
    assert store.state(store.db.execute('SELECT english FROM words WHERE id=?',(current,)).fetchone()[0])[1]
    app.mark_current('mastered')
    assert app.last_id != current
    app.mark_current('mastered')
    root.update()
    assert not app.card.winfo_viewable()
    for word in store.words(): store.mark(word[0],'mastered',0)
    app.fields['opacity'].set('65')
    app.fields['width'].set('520')
    app.fields['height'].set('340')
    app.fields['x'].set('99999')
    app.fields['y'].set('99999')
    with patch('wordmoment.app.messagebox.showinfo'):
        app.save()
    app.preview()
    root.update()
    assert abs(app.card.attributes('-alpha')-0.65)<0.01
    assert app.card.winfo_width()==520
    assert app.config['x']+520 <= root.winfo_screenwidth()
    assert store.get('opacity',0)==65
    if sys.platform == 'win32':
        assert ctypes.windll.user32.GetWindowLongW(ctypes.c_void_p(app.hwnd), -20) & 0x08000000
    from types import SimpleNamespace
    app.drag_start(SimpleNamespace(x_root=100,y_root=100))
    app.drag_move(SimpleNamespace(x_root=80,y_root=80))
    app.drag_end(None)
    assert store.get('x', -1)==app.config['x']
    assert store.get('y', -1)==app.config['y']
    # Separate capture is optional; normal smoke tests never need Pillow.
    if '--capture' in sys.argv:
        from PIL import ImageGrab
        from wordmoment.app import ROOT, parse_words
        store.add(parse_words((ROOT/'data/default.tsv').read_text(encoding='utf-8'),'\t'))
        atomic_write(manager.get('default').path,tsv_bytes([tuple(w[1:4]) for w in store.words()]))
        manager.synchronize(store)
        app.refresh()
        assert len(app.tree.get_children())==7704
        app.tabs.select(app.pages['仪表盘'])
        root.update()
        ImageGrab.grab().save('work/dashboard.png')
    app.quit()
print('GUI smoke passed: preview, skip, pause, close, restore, statistics, native style, idle transitions, timed switching')
