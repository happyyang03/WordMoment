"""并发安全：单实例控制与词库文件锁。

不依赖第三方包；后续封装为 EXE 时无需修改即可复用。
"""
import os
from contextlib import contextmanager
from pathlib import Path
import time

_STALE_SECONDS = 7 * 24 * 3600


def _pid_alive(pid):
    if os.name == 'nt':
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class SingleInstance:
    """基于锁目录 + PID 的跨平台单实例控制，陈旧锁可自动回收。"""

    def __init__(self, folder):
        self.path = Path(folder) / '.running'
        self.acquired = False

    def acquire(self):
        try:
            self.path.mkdir(exist_ok=False)
        except FileExistsError:
            if not self._stale():
                return False
            try:
                self.path.rmdir()
            except OSError:
                return False
            return self.acquire()
        (self.path / 'pid').write_text(str(os.getpid()), encoding='ascii')
        self.acquired = True
        return True

    def release(self):
        if not self.acquired:
            return
        try:
            (self.path / 'pid').unlink(missing_ok=True)
            self.path.rmdir()
        except OSError:
            pass
        self.acquired = False

    def _stale(self):
        pid_file = self.path / 'pid'
        try:
            if time.time() - self.path.stat().st_mtime > _STALE_SECONDS:
                return True
            pid = int(pid_file.read_text(encoding='ascii').strip())
            return not _pid_alive(pid)
        except (OSError, ValueError):
            return True


@contextmanager
def exclusive_file_lock(target):
    """对目标文件所在目录加排他锁，保护词库的读改写序列。"""
    lock = Path(target).parent / '.lock'
    if os.name == 'nt':
        import msvcrt
        with open(lock, 'a+b') as stream:
            stream.seek(0)
            stream.truncate()
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        with open(lock, 'a+b') as stream:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
