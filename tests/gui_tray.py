"""Windows desktop check: real notification icon and window-message callbacks."""
import ctypes
import os
import time
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.app import App, Store


def run():
    if sys.platform != 'win32':
        print('Tray GUI requires Windows')
        return
    with tempfile.TemporaryDirectory() as folder:
        with patch.dict(os.environ, {'WORDMOMENT_DATA': folder,
                'WORDMOMENT_LIBRARIES': str(Path(folder) / '词库')}):
            root = tk.Tk()
            app = App(root, Store(Path(folder) / 'words.sqlite3'))
            try:
                root.update()
                tray = app.tray
                assert tray is not None, 'Windows notification icon was not created'
                app.set_card_enabled(True)
                root.update()
                tray.user.PostMessageW(tray.user.GetParent(root.winfo_id()), 0x10, 0, 0)  # WM_CLOSE
                root.update()
                assert root.state() == 'withdrawn' and app.card_enabled
                assert app.store.db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
                tray.user.PostMessageW(tray.hwnd, tray.MESSAGE, 1, 0x202)
                root.update()
                time.sleep(0.15)
                root.update()
                assert root.state() == 'normal'
                tray.shell.Shell_NotifyIconW(2, ctypes.byref(tray.data))
                tray.user.PostMessageW(tray.hwnd, tray.restart_message, 0, 0)
                root.update()
                assert tray.shell.Shell_NotifyIconW(1, ctypes.byref(tray.data))
                with patch.object(tray.user, 'TrackPopupMenu', return_value=2):
                    tray._menu()
                time.sleep(0.15)
                root.update()
                assert tray.closed and app._quitting
                assert not tray.shell.Shell_NotifyIconW(1, ctypes.byref(tray.data))
            finally:
                if not app._quitting:
                    app.quit()
    print('Tray GUI passed: native icon, close to tray, restore, card persistence, Explorer recovery and exit cleanup')


if __name__ == '__main__':
    run()
