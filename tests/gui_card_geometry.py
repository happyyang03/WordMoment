"""Virtual screen simulation, grip events, persistence and geometry-only reset."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.app import App, Store, default_card_config
from wordmoment.vocabulary import LibraryManager, tsv_bytes


def run():
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        seed = folder / 'seed.tsv'
        seed.write_bytes(tsv_bytes([('screen', 'n. 屏幕'), ('resize', 'v. 调整大小')]))
        manager = LibraryManager(folder/'libraries', seed)
        path = folder/'state.sqlite3'
        root = tk.Tk()
        root.withdraw()
        errors = []
        root.report_callback_exception = lambda *args: errors.append(args)
        app = App(root, Store(path), manager)
        root.after_cancel(app.timer_id)
        try:
            app.set_card_enabled(True)
            root.update()
            app.change_theme('blue')
            with patch('wordmoment.controllers.cards.desktop_bounds', return_value=(-1920,-1080,5760,3240)):
                app.fields['x'].set('-1400')
                app.fields['y'].set('-600')
                app.save()
                root.update()
                assert (app.config['x'], app.config['y']) == (-1400,-600)
                assert (app.card.winfo_x(), app.card.winfo_y()) == (-1400,-600)
                assert app.store.get('x',0) == -1400
                grip = app.resize_grips['se']
                grip.event_generate('<ButtonPress-1>', x=2,y=2,rootx=100,rooty=100)
                grip.event_generate('<B1-Motion>', x=2,y=2,rootx=280,rooty=220)
                grip.event_generate('<ButtonRelease-1>', x=2,y=2,rootx=280,rooty=220)
                root.update()
                assert app.config['width']==600 and app.config['height']==420
                assert app.store.get('width',0)==600 and app.fields['height'].get()=='420'
                assert root.grab_current() is None
                # North-west grip keeps the opposite corner fixed, respecting minimum size.
                grip = app.resize_grips['nw']
                grip.event_generate('<ButtonPress-1>',x=2,y=2,rootx=0,rooty=0)
                grip.event_generate('<B1-Motion>',x=2,y=2,rootx=1000,rooty=1000)
                grip.event_generate('<ButtonRelease-1>',x=2,y=2,rootx=1000,rooty=1000)
                root.update()
                assert app.config['width']==360 and app.config['height']==240
                assert app.config['x']+360 == -800 and app.config['y']+240 == -180
                count = app.store.stats()
                app.card_geometry_reset_button.invoke()
                root.update()
                defaults = default_card_config(root)
                assert all(app.config[k]==defaults[k] for k in ('x','y','width','height'))
                assert app.theme_id=='blue' and app.card_enabled and app.store.stats()==count
                app.fields['x'].set('-1200');app.fields['y'].set('-500')
                app.fields['width'].set('560');app.fields['height'].set('380')
                app.save()
                assert not errors, errors
        finally:
            app.quit()
        root = tk.Tk();root.withdraw()
        app = App(root, Store(path), manager)
        root.after_cancel(app.timer_id)
        try:
            assert app.config['width']==560 and app.config['height']==380
            assert app.config['x']==-1200 and app.config['y']==-500
            # A removed screen brings the card back into the remaining desktop.
            with patch('wordmoment.controllers.cards.desktop_bounds',return_value=(0,0,1920,1080)):
                app.set_card_enabled(True)
                assert app.config['x']==0 and app.config['y']==0
        finally:
            app.quit()
    print('Card geometry GUI passed: negative positions, corner resize/minimum size, '
          'grab release, saved geometry, reset, restart and screen removal simulation')


if __name__ == '__main__':run()
