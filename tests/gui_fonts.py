"""Live independent typography, dynamic dialogs and theme preservation."""
from pathlib import Path
import sys,tempfile,tkinter as tk
from tkinter import font as tkfont,ttk
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.app import App,Store,enable_dpi_awareness
from wordmoment.vocabulary import LibraryManager,tsv_bytes
from wordmoment.ui import COLORS,app_font


def run():
    enable_dpi_awareness()
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp);seed=folder/'seed.tsv';seed.write_bytes(tsv_bytes([('moment','n. 时刻；瞬间\nv. 把握时刻'),('create','v. 创造')]))
        manager=LibraryManager(folder/'词库',seed);path=folder/'state.sqlite3'
        root=tk.Tk();store=Store(path);app=App(root,store,manager);root.after_cancel(app.timer_id)
        def size(widget):
            value=widget.cget('font');parts=root.tk.splitlist(value)
            return int(parts[1]) if len(parts)>1 else int(root.tk.call('font','configure',value,'-size'))
        def set_sizes(ui,word,meaning):
            for key,value in [('ui_font_size',ui),('word_font_size',word),('meaning_font_size',meaning)]:app.fields[key].set(str(value))
            app.save();root.update()
        try:
            root.update();assert app.config['ui_font_size']==10
            app.set_card_enabled(True);root.update();count=store.stats()[2];word=app.last_id
            app.entries[0].insert(0,'typed-content')
            set_sizes(14,48,24)
            assert size(app.word_label)==-48 and size(app.meaning_label)==-24
            assert app.nav_buttons['学习首页'].font.actual('size')==14
            assert size(app.entries[0].entry)==14
            assert size(app.list_meaning)==14
            assert size(app.library_menu)==14
            assert app.card_next_button.font.cget('size')==-12
            assert int(ttk.Style(root).lookup('Treeview','rowheight'))>=app_font(root).metrics('linespace')
            assert app.entries[0].get()=='typed-content' and store.stats()[2]==count and app.last_id==word
            app.change_theme('blue');root.update()
            assert size(app.list_meaning)==14 and size(app.word_label)==-48
            assert app.card_title.cget('fg')==COLORS['accent_text']=='#005cb9'
            app.change_theme('red');root.update();assert app.card_title.cget('fg')==COLORS['accent_text']=='#ea0034'
            # New dialogs inherit the saved interface size, not the old defaults.
            app.customize_theme();root.update();dialog=app.theme_dialog
            assert size(dialog.name_input.entry)==14
            assert dialog.save_button.font.actual('size')==14
            assert dialog.save_button.winfo_y()+dialog.save_button.winfo_height()<=dialog.footer.winfo_height()
            dialog.close();app.next_word();root.update()
            with patch('wordmoment.app.messagebox.showerror') as error:
                app.fields['ui_font_size'].set('20');app.save();error.assert_called_once()
                assert store.get('ui_font_size',0)==14 and app.config['ui_font_size']==14
            for ui in (8,10,14,10):
                set_sizes(ui,36,14)
                assert app.nav_buttons['学习首页'].font.actual('size')==ui
                assert size(app.word_label)==-36
            # Largest card font in the smallest supported card keeps the controls visible.
            app.fields['width'].set('360');app.fields['height'].set('240')
            set_sizes(14,56,28)
            assert size(app.word_label)==-56 and size(app.meaning_label)==-28
            assert app.card_next_button.winfo_viewable() and app.meaning_label.winfo_height()>0
            if '--capture' in sys.argv:
                from PIL import ImageGrab
                output=Path(sys.argv[sys.argv.index('--capture')+1])
                app.hide();app.tabs.select(app.pages['卡片设置']);root.update()
                # Scroll to the font card rather than leaving it below the fold.
                app.pages['卡片设置'].canvas.yview_moveto(.3);root.update()
                x,y=root.winfo_rootx(),root.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+root.winfo_width(),y+root.winfo_height())).save(output)
                app.set_card_enabled(True);root.update();x,y=app.card.winfo_rootx(),app.card.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+app.card.winfo_width(),y+app.card.winfo_height())).save(output.with_name(output.stem+'-card.png'))
            set_sizes(12,42,20)
        finally:app.quit()
        root=tk.Tk();store=Store(path);app=App(root,store,manager);root.after_cancel(app.timer_id)
        try:
            app.set_card_enabled(True);root.update()
            assert app.config['ui_font_size']==12 and size(app.word_label)==-42 and size(app.meaning_label)==-20
            assert app.nav_buttons['学习首页'].font.actual('size')==12
            assert app.theme_id=='red' and app.card_title.cget('fg')==COLORS['accent_text']
        finally:app.quit()
    print('Typography GUI passed: independent card/UI fonts, live updates, validation, theme, new dialogs, min card and restart')


if __name__=='__main__':run()
