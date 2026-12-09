"""Interactive desktop layout regression checks with temporary data."""
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from wordmoment.vocabulary import LibraryManager, tsv_bytes, atomic_write
from wordmoment.app import App, Store, enable_dpi_awareness, parse_words
from wordmoment.ui import Button, COLORS
def snapshot(path, bounds):
    if '--capture' in sys.argv:
        from PIL import ImageGrab
        path.parent.mkdir(parents=True, exist_ok=True)
        ImageGrab.grab(bbox=bounds).save(path)


enable_dpi_awareness()

with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,{'WORDMOMENT_DATA':folder}):
    store=Store(Path(folder)/'words.sqlite3')
    store.add(parse_words((ROOT/'src/wordmoment/data/default.tsv').read_text(encoding='utf-8'),'\t'))
    root=tk.Tk()
    manager=LibraryManager(Path(folder)/'词库',ROOT/'src/wordmoment/data/default.tsv')
    app=App(root,store,manager)
    root.after_cancel(app.timer_id)
    app.closed=True
    app.status.set('等待空闲，让下一次单词相遇自然发生。')
    try:
        root.update()
        # All side navigation actions must select the correct view and state.
        for index,name in enumerate(app.pages):
            app.nav_buttons[name].invoke()
            root.update()
            assert app.tabs.select()==str(app.pages[name])
            assert app.nav_buttons[name].variant=='selected'
            assert all(b.variant=='ghost' for n,b in app.nav_buttons.items() if n!=name)
            # Capture only our client area; no unrelated desktop content is saved.
            x,y=root.winfo_rootx(),root.winfo_rooty()
            snapshot(ROOT/f'work/ui-{index}.png',(x,y,x+root.winfo_width(),y+root.winfo_height()))
        app.search.set('journey')
        app.refresh_list()
        assert len(app.tree.get_children())>=1
        first=app.tree.get_children()[0]
        app.tree.selection_set(first)
        root.update()
        assert not app.list_buttons[0].disabled
        app.list_buttons[0].invoke()
        assert store.state(app.tree.item(first,'values')[0])[0]==1
        app.filter.set('已标熟')
        app.search.set('')
        app.refresh_list()
        assert len(app.tree.get_children())==1
        app.search.set('NO-SUCH-WORD-12345')
        app.refresh_list()
        assert not app.tree.get_children()
        assert all(b.disabled for b in app.list_buttons)
        assert '没有找到' in app.list_summary.get()
        # Primary button: invoke, focus, disabled state and keyboard activation.
        actions=[]
        probe=Button(app.pages['单词列表'].body,text='检查',command=lambda:actions.append(1))
        probe.pack()
        root.update()
        probe.invoke()
        probe.configure(state='disabled')
        probe.invoke()
        assert actions==[1]
        probe.configure(state='normal')
        probe.focus_force()
        root.update()
        probe.event_generate('<Return>')
        root.update()
        assert actions==[1,1]
        assert probe.focused
        probe.destroy()
        # Saving via styled fields must retain behavior; invalid values do not save.
        app.fields['interval'].set('180')
        app.save()
        assert store.get('interval',0)==180
        assert '已保存' in app.notice.get()
        app.fields['interval'].set('0')
        with patch('wordmoment.app.messagebox.showerror') as error:
            app.save()
            error.assert_called_once()
        assert store.get('interval',0)==180
        # Check the smallest supported card for clipped button labels.
        app.config.update(width=360,height=240,opacity=100,x=150,y=150)
        app.preview()
        root.update()
        assert app.meaning_label.winfo_viewable()
        assert app.meaning_label.winfo_height()>=20,app.meaning_label.winfo_height()
        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)
        buttons=[w for w in descendants(app.card) if isinstance(w,Button)]
        for button in buttons:
            assert button.winfo_viewable(),button.text
            assert button.winfo_width() >= button.font.measure(button.text)+4,(button.text,button.winfo_width())
            assert button.winfo_rootx()+button.winfo_width()<=app.card.winfo_rootx()+app.card.winfo_width(),button.text
        x,y=app.card.winfo_rootx(),app.card.winfo_rooty()
        snapshot(ROOT/'work/ui-floating.png',(x,y,x+app.card.winfo_width(),y+app.card.winfo_height()))
        # Each page remains reachable and scrollable at the minimum window size.
        root.geometry(f'{root.minsize()[0]}x{root.minsize()[1]}')
        for name,page in app.pages.items():
            app.nav_buttons[name].invoke()
            root.update()
            assert page.winfo_viewable()
            page.canvas.yview_moveto(1)
            root.update()
            assert page.canvas.yview()[1]>=0.99
        print('UI review passed: all views, navigation, search, selection, empty state, keyboard, disabled buttons, save/validation, minimum card, scrolling')
    finally:
        app.quit()
