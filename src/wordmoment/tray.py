"""Windows notification icon, driven by Tk's existing message loop."""
import ctypes
from collections import deque
import uuid
from pathlib import Path
from ctypes import wintypes as w


class NotifyIconData(ctypes.Structure):
    _fields_ = [('cbSize', w.DWORD), ('hWnd', w.HWND), ('uID', w.UINT),
                ('uFlags', w.UINT), ('uCallbackMessage', w.UINT), ('hIcon', w.HICON),
                ('szTip', w.WCHAR * 128), ('dwState', w.DWORD), ('dwStateMask', w.DWORD),
                ('szInfo', w.WCHAR * 256), ('uVersion', w.UINT),
                ('szInfoTitle', w.WCHAR * 64), ('dwInfoFlags', w.DWORD),
                ('guidItem', ctypes.c_byte * 16), ('hBalloonIcon', w.HICON)]


class WindowClass(ctypes.Structure):
    _fields_ = [('style', w.UINT), ('lpfnWndProc', ctypes.c_void_p),
                ('cbClsExtra', ctypes.c_int), ('cbWndExtra', ctypes.c_int),
                ('hInstance', w.HINSTANCE), ('hIcon', w.HICON), ('hCursor', w.HANDLE),
                ('hbrBackground', w.HBRUSH), ('lpszMenuName', w.LPCWSTR), ('lpszClassName', w.LPCWSTR)]


class WindowsTray:
    MESSAGE = 0x8001

    def __init__(self, root, icon_path, on_open, on_exit):
        icon_path = Path(icon_path)
        if not icon_path.is_file():
            raise FileNotFoundError(f'找不到托盘图标：{icon_path}')
        self.root, self.on_open, self.on_exit = root, on_open, on_exit
        self.closed = False
        self.user = ctypes.WinDLL('user32', use_last_error=True)
        self.shell = ctypes.WinDLL('shell32', use_last_error=True)
        self.proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        self.user.GetParent.argtypes = [w.HWND]
        self.user.GetParent.restype = w.HWND
        self.user.LoadImageW.argtypes = [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT]
        self.user.LoadImageW.restype = w.HANDLE
        self.user.DestroyIcon.argtypes = [w.HICON]
        self.user.DefWindowProcW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        self.user.DefWindowProcW.restype = ctypes.c_ssize_t
        self.user.RegisterClassW.argtypes = [ctypes.POINTER(WindowClass)]
        self.user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, ctypes.c_void_p]
        self.user.CreateWindowExW.restype = w.HWND
        self.user.DestroyWindow.argtypes = [w.HWND]
        self.user.UnregisterClassW.argtypes = [w.LPCWSTR, w.HINSTANCE]
        self.actions = deque()
        self.shell.Shell_NotifyIconW.argtypes = [w.DWORD, ctypes.POINTER(NotifyIconData)]
        self.shell.Shell_NotifyIconW.restype = w.BOOL
        self.user.CreatePopupMenu.restype = w.HMENU
        self.user.AppendMenuW.argtypes = [w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR]
        self.user.TrackPopupMenu.argtypes = [w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, ctypes.c_void_p]
        self.user.TrackPopupMenu.restype = w.UINT
        self.user.DestroyMenu.argtypes = [w.HMENU]
        self.user.SetForegroundWindow.argtypes = [w.HWND]
        self.user.GetCursorPos.argtypes = [ctypes.POINTER(w.POINT)]
        self.user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        self.user.RegisterWindowMessageW.argtypes = [w.LPCWSTR]
        self.restart_message = self.user.RegisterWindowMessageW('TaskbarCreated')
        self.callback = self.proc_type(self._window_proc)
        self.class_name = 'WordMomentTray_' + uuid.uuid4().hex
        self.window_class = WindowClass()
        self.window_class.lpfnWndProc = ctypes.cast(self.callback, ctypes.c_void_p)
        self.window_class.lpszClassName = self.class_name
        if not self.user.RegisterClassW(ctypes.byref(self.window_class)):
            raise ctypes.WinError(ctypes.get_last_error())
        self.hwnd = self.user.CreateWindowExW(0, self.class_name, '', 0, 0, 0, 0, 0, None, None, None, None)
        if not self.hwnd:
            error = ctypes.WinError(ctypes.get_last_error())
            self.user.UnregisterClassW(self.class_name, None)
            raise error
        self.user.GetSystemMetrics.argtypes = [ctypes.c_int]
        size = self.user.GetSystemMetrics(49)  # SM_CXSMICON
        if hasattr(self.user, 'GetSystemMetricsForDpi'):
            self.user.GetDpiForSystem.restype = w.UINT
            self.user.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, w.UINT]
            size = self.user.GetSystemMetricsForDpi(49, self.user.GetDpiForSystem())
        self.icon = self.user.LoadImageW(None, str(icon_path), 1, size, size, 0x10)
        if not self.icon:
            error = ctypes.WinError(ctypes.get_last_error())
            self.user.DestroyWindow(self.hwnd)
            self.user.UnregisterClassW(self.class_name, None)
            raise error
        self.poll_id = None
        self.data = NotifyIconData()
        self.data.cbSize = ctypes.sizeof(self.data)
        self.data.hWnd, self.data.uID = self.hwnd, 1
        self.data.uFlags, self.data.uCallbackMessage = 7, self.MESSAGE
        self.data.hIcon, self.data.szTip = self.icon, '词刻 WordMoment · 点击打开，右键退出'
        if not self.shell.Shell_NotifyIconW(0, ctypes.byref(self.data)):
            self.close()
            raise OSError('无法创建系统托盘图标')
        self.poll_id = root.after(100, self._poll)

    def _window_proc(self, hwnd, message, wp, lp):
        if message == self.MESSAGE:
            if lp in (0x202, 0x203):  # left release / double click
                self.actions.append('open')
            elif lp in (0x205, 0x7B):  # right release / context menu
                self._menu()
            return 0
        if message == self.restart_message and not self.closed:
            if not self.shell.Shell_NotifyIconW(0, ctypes.byref(self.data)):
                self.actions.append('open')
        return self.user.DefWindowProcW(hwnd, message, wp, lp)

    def _poll(self):
        self.poll_id = None
        while self.actions and not self.closed:
            action = self.actions.popleft()
            (self.on_open if action == 'open' else self.on_exit)()
        if not self.closed:
            self.poll_id = self.root.after(100, self._poll)

    def _menu(self):
        menu = self.user.CreatePopupMenu()
        try:
            self.user.AppendMenuW(menu, 0, 1, '打开词刻')
            self.user.AppendMenuW(menu, 0x800, 0, None)
            self.user.AppendMenuW(menu, 0, 2, '退出')
            point = w.POINT()
            self.user.GetCursorPos(ctypes.byref(point))
            self.user.SetForegroundWindow(self.hwnd)
            choice = self.user.TrackPopupMenu(menu, 0x100 | 2, point.x, point.y, 0, self.hwnd, None)
            self.user.PostMessageW(self.hwnd, 0, 0, 0)
            if choice == 1:
                self.actions.append('open')
            elif choice == 2:
                self.actions.append('exit')
        finally:
            self.user.DestroyMenu(menu)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.shell.Shell_NotifyIconW(2, ctypes.byref(self.data))
        if self.poll_id is not None:
            self.root.after_cancel(self.poll_id)
            self.poll_id = None
        self.user.DestroyWindow(self.hwnd)
        self.user.UnregisterClassW(self.class_name, None)
        self.user.DestroyIcon(self.icon)
