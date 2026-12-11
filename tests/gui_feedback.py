"""Feedback timing, interrupted animations, reduced motion and callback cleanup."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.app import App, Store, enable_dpi_awareness
from wordmoment.vocabulary import LibraryManager, tsv_bytes
from wordmoment.ui import COLORS, Button


def run():
    enable_dpi_awareness()
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        seed = folder / 'seed.tsv'
        seed.write_bytes(tsv_bytes([('moment', 'n. 时刻'), ('quiet', 'adj. 安静的')]))
        libraries = LibraryManager(folder / '词库', seed)
        path = folder / 'state.sqlite3'
        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda *args: errors.append(args)
        app = App(root, Store(path), libraries)
        root.after_cancel(app.timer_id)

        def wait(ms):
            root.after(ms, root.quit)
            root.mainloop()

        try:
            root.update()
            switch = app.display_toggle
            for _ in range(5):
                switch.invoke()
            wait(220)
            assert app.card_enabled and app.card.winfo_viewable()
            assert switch._switch_position == 1
            switch.invoke()
            wait(220)
            assert not app.card_enabled and switch._switch_position == 0

            button = app.nav_buttons['学习首页']
            for _ in range(5):
                button.event_generate('<Enter>')
                button.event_generate('<Leave>')
            wait(200)
            assert not button.hover and not button._animations
            button.configure(state='disabled')
            button.event_generate('<Enter>')
            assert not button.hover and button.cget('cursor') == 'arrow'
            button.configure(state='normal')

            app.feedback.timeout = 250
            app.notify('第一条反馈')
            wait(150)
            app.notify('第二条反馈')
            wait(150)
            assert app.notice.get() == '第二条反馈', '旧提示不能清除新提示'
            wait(150)
            assert app.feedback.badge.cget('text') == '就绪'
            assert not app.feedback.close_button.winfo_manager()
            app.notify('可以关闭的反馈')
            app.feedback.close_button.invoke()
            assert app.feedback._timer is None

            switch.invoke()
            app.reduce_motion.set(True)
            app.set_reduce_motion()
            assert switch._switch_position == 1 and not switch._animations
            switch.invoke()
            assert switch._switch_position == 0 and not switch._animations
            app.change_theme('blue')
            root.update()
            assert app.feedback.badge.cget('fg') == COLORS['accent_text']
            root.reduce_motion = False
            temporary = Button(root, text='临时控件')
            temporary._hover(True)
            assert temporary._animations
            temporary.destroy()
            wait(200)
            assert not temporary._animations and not errors, errors
            root.reduce_motion = True
            # Pending status and hover callbacks must disappear with their widgets.
            app.notify('关闭窗口前的反馈')
            button.event_generate('<Enter>')
            assert not errors, errors
            if '--capture' in sys.argv:
                from PIL import ImageGrab
                output = Path(sys.argv[sys.argv.index('--capture')+1])
                output.parent.mkdir(parents=True, exist_ok=True)
                root.update()
                x, y = root.winfo_rootx(), root.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+root.winfo_width(),y+root.winfo_height())).save(output)
        finally:
            app.quit()
        assert not errors, errors
        root = tk.Tk()
        app = App(root, Store(path), libraries)
        root.after_cancel(app.timer_id)
        try:
            assert root.reduce_motion and app.reduce_motion.get()
            app.reset_settings()
            assert not root.reduce_motion and not app.reduce_motion.get()
            assert not app.store.get('reduce_motion', True)
        finally:
            app.quit()
    print('Feedback GUI passed: rapid toggles, hover interruption, disabled state, '
          'notice replacement/dismissal, theme, reduced motion persistence and reset')


if __name__ == '__main__':
    run()
