from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.app import App


class TrayBehaviorTests(unittest.TestCase):
    def test_close_hides_window_without_stopping_cards_or_database(self):
        app = SimpleNamespace(root=Mock(), tray=SimpleNamespace(closed=False), quit=Mock())
        with patch('wordmoment.app.sys.platform', 'win32'):
            App.close_window(app)
        app.root.withdraw.assert_called_once()
        app.root.iconify.assert_not_called()
        app.quit.assert_not_called()

    def test_unavailable_tray_keeps_taskbar_entry(self):
        app = SimpleNamespace(root=Mock(), tray=None, quit=Mock())
        with patch('wordmoment.app.sys.platform', 'win32'):
            App.close_window(app)
        app.root.iconify.assert_called_once()
        app.root.withdraw.assert_not_called()
        app.quit.assert_not_called()

    def test_restore_and_exit_cleanup(self):
        app = SimpleNamespace(root=Mock(), tray=Mock(), store=Mock(), timer_id='timer', _quitting=False)
        App.restore_window(app)
        app.root.deiconify.assert_called_once()
        App.quit(app)
        App.quit(app)
        app.tray.close.assert_called_once()
        app.store.db.close.assert_called_once()
        app.root.destroy.assert_called_once()
