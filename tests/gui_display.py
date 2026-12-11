"""Persistent on/off, scheduled/manual rotation and dialogs on temporary data."""
from pathlib import Path
import tempfile
import sys
import tkinter as tk
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.app import App,Store,enable_dpi_awareness
from wordmoment.vocabulary import LibraryManager,tsv_bytes
from wordmoment.ui import COLORS


def run():
    enable_dpi_awareness()
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp);seed=folder/'seed.tsv'
        seed.write_bytes(tsv_bytes([('apple','n. 苹果'),('book','n. 书；v. 预订'),('quiet','adj. 安静的')]))
        manager=LibraryManager(folder/'词库',seed);path=folder/'state.sqlite3'
        def open_app():
            store=Store(path);root=tk.Tk();app=App(root,store,manager)
            root.after_cancel(app.timer_id);root.update();return root,store,app
        root,store,app=open_app()
        def tick_at(moment):
            with patch('wordmoment.app.time.monotonic',return_value=moment):app.tick()
            root.after_cancel(app.timer_id);root.update()
        try:
            assert not app.card_enabled and not app.display_enabled.get()
            assert app.card is None and not hasattr(app,'next_button')
            assert 'threshold' not in app.fields and 'threshold' not in app.config
            app.display_toggle.invoke();root.update()
            assert app.card_enabled and app.card.winfo_viewable()
            assert store.get('card_enabled',False)
            assert app.header_toggle.text==app.settings_toggle.text=='隐藏卡片'
            if sys.platform=='win32':
                import ctypes
                assert ctypes.windll.user32.GetWindowLongW(ctypes.c_void_p(app.hwnd),-20) & 0x08000000
            app.display_toggle.focus_force();root.update()
            app.display_toggle.event_generate('<Return>');root.update()
            assert not app.card_enabled and not app.card.winfo_viewable()
            app.display_toggle.event_generate('<space>');root.update()
            assert app.card_enabled and app.card.winfo_viewable()
            first=app.last_id;count=store.stats()[2]
            root.event_generate('<Motion>',x=10,y=10);root.event_generate('<KeyPress>',keysym='a')
            tick_at(app.next_at-1)
            assert app.card.winfo_viewable() and store.stats()[2]==count
            app.card_next_button.invoke();root.update()
            assert app.last_id!=first and store.stats()[2]==count+1
            prior=app.last_id;tick_at(app.next_at+1)
            assert app.last_id!=prior and store.stats()[2]==count+2
            app.change_theme('blue');root.update()
            assert app.card_title.cget('fg')==COLORS['accent_text']
            app.change_theme('purple');root.update()
            assert app.card_title.cget('fg')==COLORS['accent_text']
            # Opening a modal temporarily hides the card, without switching off.
            app.customize_theme();root.update();count=store.stats()[2]
            tick_at(app.next_at+1)
            assert not app.card.winfo_viewable() and store.stats()[2]==count
            app.theme_dialog.close();tick_at(app.next_at+1)
            assert app.card.winfo_viewable() and app.card_enabled
            app.close_card();root.update();count=store.stats()[2]
            assert not app.display_enabled.get() and not store.get('card_enabled',True)
            tick_at(app.next_at+1000);app.next_word()
            assert not app.card.winfo_viewable() and store.stats()[2]==count
            assert app.header_toggle.text==app.settings_toggle.text=='显示卡片'
            app.settings_toggle.invoke();root.update()
            assert app.card.winfo_viewable() and app.card_enabled
            # Marked words are excluded; all-mastered keeps the switch controllable.
            for word in store.words(app.active_library):store.mark(word[0],'mastered',1)
            app.refresh();tick_at(app.next_at+1)
            assert app.card_enabled and not app.card.winfo_viewable()
            for word in store.words(app.active_library):store.mark(word[0],'mastered',0)
            app.refresh();tick_at(app.next_at+1)
            assert app.card.winfo_viewable()
            original_name=app.current_library_name()
            app.create_empty_library('空白检查');app.library_choice.set('空白检查');app.select_library()
            tick_at(app.next_at+1)
            assert app.card_enabled and app.library_size==0 and not app.card.winfo_viewable()
            assert '词库为空' in app.status.get()
            app.library_choice.set(original_name);app.select_library();tick_at(app.next_at+1)
            assert app.card.winfo_viewable()
            app.tabs.select(app.pages['学习首页']);root.update()
            if '--capture' in sys.argv:
                from PIL import ImageGrab
                output=Path(sys.argv[sys.argv.index('--capture')+1])
                app.hide();root.update();x,y=root.winfo_rootx(),root.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+root.winfo_width(),y+root.winfo_height())).save(output)
        finally:app.quit()
        # Both switch values survive restart; enabled startup uses the same tick path.
        root,store,app=open_app()
        try:
            assert app.card_enabled and app.display_enabled.get()
            app.tick();root.after_cancel(app.timer_id);root.update()
            assert app.card.winfo_viewable()
            app.set_card_enabled(False)
        finally:app.quit()
        root,store,app=open_app()
        try:
            app.tick();root.after_cancel(app.timer_id);root.update()
            assert not app.card_enabled and app.card is None
        finally:app.quit()
    print('Display GUI passed: on/off persistence, next, timer, activity, dialogs, close/reopen, mastered and title theme')


if __name__=='__main__':run()
