"""Real pointer/keyboard selection and live theme checks on temporary data."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.app import App,Store,enable_dpi_awareness
from wordmoment.vocabulary import LibraryManager,tsv_bytes
from wordmoment.ui import COLORS,THEMES,normalize_color
from unittest.mock import patch


def run():
    enable_dpi_awareness()
    with tempfile.TemporaryDirectory() as folder:
        folder=Path(folder);seed=folder/'seed.tsv'
        seed.write_bytes(tsv_bytes([(f'word{i}',f'n. 释义{i}\nv. 动词释义{i}') for i in range(15)]))
        manager=LibraryManager(folder/'词库',seed);path=folder/'state.sqlite3'
        store=Store(path);root=tk.Tk();app=App(root,store,manager);root.after_cancel(app.timer_id)
        try:
            app.tabs.select(app.pages['单词列表']);root.update()
            children=app.tree.get_children()
            def click(index,column='word',state=0):
                app.tree.see(children[index]);root.update()
                x,y,w,h=app.tree.bbox(children[index],column)
                app.tree.event_generate('<ButtonPress-1>',x=x+w//2,y=y+h//2,state=state)
                app.tree.event_generate('<ButtonRelease-1>',x=x+w//2,y=y+h//2,state=state)
                root.update()
            click(0)
            assert app.tree.selection()==(children[0],)
            assert app.tree.set(children[0],'select')=='☑'
            assert 'word0' in app.selection_title.get()
            assert '释义0' in app.list_meaning.get('1.0','end')
            assert '已选 1' in app.selection_count.get()
            assert app.tree['displaycolumns']==('word','meaning','source','state')
            click(1,state=4);click(4,state=1)
            assert app.tree.selection()==(children[4],)
            app.tree.focus_set();app.tree.event_generate('<Control-a>');root.update()
            assert len(app.tree.selection())==1 and app.select_all_button.disabled
            app.tree.event_generate('<Down>',state=1);root.update()
            assert len(app.tree.selection())==1
            app.tree.event_generate('<space>');root.update()
            assert len(app.tree.selection())==1
            app.multi_select.set(True)
            assert app.tree['displaycolumns']==('select','word','meaning','source','state')
            assert not app.select_all_button.disabled
            click(0);app.clear_selection();click(1,'select')
            assert app.tree.selection()==(children[1],)
            click(3)
            assert set(app.tree.selection())=={children[1],children[3]}
            app.multi_select.set(False)
            assert len(app.tree.selection())==1
            app.multi_select.set(True)
            app.clear_selection();click(1);click(5,state=1)
            assert set(app.tree.selection())==set(children[1:6])
            click(7,state=4)
            assert set(app.tree.selection())==set(children[1:6])|{children[7]}
            app.tree.focus_set();app.tree.event_generate('<space>');root.update()
            assert children[7] not in app.tree.selection()
            # Each palette changes selected rows, including when focus is elsewhere.
            for theme in THEMES:
                before=set(app.tree.selection())
                app.theme_buttons[theme].invoke();root.update()
                assert store.get('theme','')==theme
                assert COLORS['primary']==THEMES[theme][1]
                assert set(app.tree.selection())==before
                assert ttk.Style(root).lookup('Treeview','background',('selected',))==COLORS['primary']
                assert ttk.Style(root).lookup('Treeview','foreground',('selected',))=='#ffffff'
                app.display_toggle.focus_set();root.update()
                assert ttk.Style(root).lookup('Treeview','background',('selected','!focus'))==COLORS['primary']
                assert app.delete_button.variant=='destructive'
                assert app.theme_header.cget('bg')==COLORS['primary']
                assert app.header_title.cget('fg')==COLORS['header_fg']
                assert app.sidebar.cget('bg')==COLORS['rail']
                assert app.pages['卡片设置'].body.cget('bg')==COLORS['workspace']
                assert app.header_toggle.variant=='header'
            # Popups and cards created after changing theme inherit the new tokens.
            app.set_card_enabled(True);root.update();assert app.card.winfo_viewable()
            app.theme_buttons['indigo'].invoke();root.update()
            assert app.card.winfo_viewable()
            app.tree.focus_set();app.tree.event_generate('<Escape>');root.update()
            assert not app.tree.selection()
            assert all(app.tree.set(item,'select')=='☐' for item in children)
            app.tree.event_generate('<Control-a>');root.update()
            assert len(app.tree.selection())==len(children)
            app.clear_selection();app.multi_select.set(True)
            click(0)
            app.tree.event_generate('<Down>',state=1);root.update()
            assert set(app.tree.selection())==set(children[:2])
            app.search.set('word14');app.refresh_list();root.update()
            assert not app.tree.selection()
            assert app.delete_button.disabled
            app.select_all_visible();root.update()
            assert len(app.tree.selection())==1
            assert '已选 1 / 1' in app.selection_count.get()
            # A custom theme is only committed by Save; picker cancellation is harmless.
            icon_before=app.logo.image.get(20,20)
            app.customize_theme();root.update();dialog=app.theme_dialog
            dialog.name.set('测试浅色');dialog.color.set('#ff');dialog.save()
            assert dialog.winfo_exists() and dialog.error.get()
            dialog.color.set('#cfe');assert normalize_color(dialog.color.get())=='#ccffee'
            with patch('wordmoment.theme_dialog.colorchooser.askcolor',return_value=(None,None)):
                dialog.choose();assert dialog.color.get()=='#cfe'
            with patch('wordmoment.theme_dialog.colorchooser.askcolor',return_value=((204,255,238),'#ccffee')):
                dialog.palette_button.invoke();assert dialog.color.get()=='#CCFFEE'
            if sys.platform=='win32':
                dialog.pick();root.update();assert dialog.picker.winfo_viewable()
                dialog.picker.event_generate('<Escape>');root.update();assert dialog.picker is None
                from wordmoment.theme_dialog import screen_pixel
                sample=screen_pixel(root.winfo_rootx()+5,root.winfo_rooty()+5)
                assert len(sample)==7
                dialog.pick();root.update()
                with patch('wordmoment.theme_dialog.screen_pixel',return_value='#ccffee') as pixel:
                    from types import SimpleNamespace
                    dialog.capture(SimpleNamespace(x_root=20,y_root=20));dialog.update()
                    dialog.after_cancel(dialog.sample_job);dialog.sample(20,20)
                    pixel.assert_called_once_with(20,20)
                assert dialog.picker is None and dialog.color.get()=='#CCFFEE'
                # Real desktop sample after removing the overlay, without mocking GDI.
                patch_window=tk.Toplevel(root);patch_window.overrideredirect(True)
                patch_window.configure(bg='#2679ab');patch_window.geometry('80x80+30+30')
                patch_window.attributes('-topmost',True);root.update()
                dialog.pick();root.update();dialog.capture(SimpleNamespace(x_root=60,y_root=60))
                done=tk.BooleanVar(value=False);root.after(300,lambda:done.set(True));root.wait_variable(done)
                assert dialog.color.get()=='#2679AB',dialog.color.get()
                patch_window.destroy();dialog.color.set('#CCFFEE')
            if '--capture' in sys.argv:
                root.update()
                from PIL import ImageGrab
                output=Path(sys.argv[sys.argv.index('--capture')+1])
                x,y=dialog.winfo_rootx(),dialog.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+dialog.winfo_width(),y+dialog.winfo_height())).save(output.with_name(output.stem+'-dialog.png'))
            dialog.save_button.invoke();root.update();custom=app.theme_id
            assert custom.startswith('custom_') and COLORS['primary']=='#ccffee'
            assert COLORS['primary_fg']=='#000000'
            assert store.get('custom_themes',[])[0]['name']=='测试浅色'
            assert app.logo.image.get(20,20)==icon_before
            assert ttk.Style(root).lookup('Treeview','foreground',('selected',))=='#000000'
            app.edit_custom_theme();root.update();dialog=app.theme_dialog
            dialog.name.set('晨间薄荷');dialog.color.set('#fff');dialog.save()
            assert app.theme_id==custom and COLORS['primary']=='#ffffff'
            assert ttk.Style(root).lookup('Treeview','background',('selected',))!='#ffffff'
            assert COLORS['ring']!='#ffffff'
            assert app.theme_header.cget('bg')=='#ffffff'
            assert app.header_title.cget('fg')=='#000000'
            app.change_theme('blue');root.update()
            assert app.pages['卡片设置'].body.cget('bg')==COLORS['workspace']
            assert app.tree.selection()
            app.change_theme(custom);root.update()
            app.set_card_enabled(True);root.update()
            assert app.card.winfo_viewable()
            for surface in app.drag_surfaces:assert surface.cget('cursor')=='fleur'
            assert all('拖动' not in str(surface.cget('text')) for surface in app.drag_surfaces if 'text' in surface.keys())
            from types import SimpleNamespace
            start_x,start_y=app.config['x'],app.config['y']
            app.drag_start(SimpleNamespace(x_root=50,y_root=50))
            app.drag_move(SimpleNamespace(x_root=30,y_root=30));app.drag_end(None)
            assert store.get('x',-1)==app.config['x'] and app.config['x']==max(0,start_x-20)
            assert store.get('y',-1)==app.config['y'] and app.config['y']==max(0,start_y-20)
            app.theme_buttons['indigo'].invoke();root.update()
            if '--capture' in sys.argv:
                root.update()
                from PIL import ImageGrab
                output=Path(sys.argv[sys.argv.index('--capture')+1])
                x,y=app.card.winfo_rootx(),app.card.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+app.card.winfo_width(),y+app.card.winfo_height())).save(output.with_name(output.stem+'-card.png'))
            if '--capture' in sys.argv:
                from PIL import ImageGrab
                app.hide();app.search.set('');app.refresh_list();app.multi_select.set(True)
                app.tree.selection_set(children[:3]);app.tree.focus(children[1]);app.selection_changed();root.update()
                output=Path(sys.argv[sys.argv.index('--capture')+1]);output.parent.mkdir(parents=True,exist_ok=True)
                x,y=root.winfo_rootx(),root.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+root.winfo_width(),y+root.winfo_height())).save(output)
                app.tabs.select(app.pages['卡片设置']);root.update()
                x,y=root.winfo_rootx(),root.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+root.winfo_width(),y+root.winfo_height())).save(output.with_name(output.stem+'-settings.png'))
        finally:app.quit()
        # Reopening must preserve the palette without overwriting library data.
        store=Store(path);root=tk.Tk();app=App(root,store,manager);root.after_cancel(app.timer_id)
        try:
            assert app.theme_id=='indigo'
            assert THEMES[custom]==('晨间薄荷','#ffffff')
            app.change_theme(custom);assert COLORS['primary']=='#ffffff'
            assert app.logo.image.get(20,20)==icon_before
        finally:app.quit()
    print('Theme/selection GUI passed: gated multi-select, shortcuts, saved named custom palettes, hex validation, real Windows screen sampling/cancel, independent icon, theme repaint and draggable card')

if __name__=='__main__':run()
