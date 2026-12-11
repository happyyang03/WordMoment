"""并发安全：单实例控制与词库文件锁。

不依赖第三方包；后续封装为 EXE 时无需修改即可复用。
"""
import os
import errno
from contextlib import contextmanager
from pathlib import Path
import shutil
import threading
import time

HEARTBEAT_INTERVAL = 30
_STALE_AFTER = 10 * 60
_local = threading.local()


def _pid_alive(pid):
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel32.CloseHandle.restype = wintypes.BOOL
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        kernel32.CloseHandle(handle)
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
    """进程生命周期内持有内核锁，退出或崩溃后由操作系统释放。

    PID 和心跳仅用于诊断，休眠或线程停顿不会导致重复实例。
    """

    def __init__(self, folder):
        self.path = Path(folder) / '.running'
        self.acquired = False
        self._stop = threading.Event()
        self._thread = None

    def acquire(self):
        if self.acquired:
            return False
        # 内核锁覆盖整个生命周期；PID/心跳只作诊断，不能授权删除活实例。
        # 文件必须保留，删除后重建会让不同进程锁住不同的 inode。
        stream = open(self.path.parent / '.instance.lock', 'a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            stream.close()
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                return False
            raise
        self._lock_stream = stream
        self.acquired = True
        try:
            # 只有拿到内核锁的进程才可清理崩溃遗留或创建诊断目录。
            if self.path.exists():
                shutil.rmtree(self.path)
            self.path.mkdir()
            self._write_stamp()
            (self.path / 'pid').write_text(str(os.getpid()), encoding='ascii')
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._heartbeat_loop, daemon=True,
                name='wordmoment-single-instance')
            self._thread.start()
            return True
        except BaseException:
            self.release()
            raise

    def release(self):
        if not self.acquired:
            return
        self._stop.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join()
        self._thread = None
        try:
            shutil.rmtree(self.path)
        except OSError:
            pass
        finally:
            self._lock_stream.close()
        self.acquired = False

    def _write_stamp(self):
        try:
            (self.path / 'stamp').write_text(str(time.time()), encoding='ascii')
        except OSError:
            pass

    def _heartbeat_loop(self):
        while not self._stop.wait(HEARTBEAT_INTERVAL):
            self._write_stamp()

    def _stale(self):
        try:
            pid = int((self.path / 'pid').read_text(encoding='ascii').strip())
        except (OSError, ValueError):
            return True
        if not _pid_alive(pid):
            return True
        try:
            stamp = float((self.path / 'stamp').read_text(encoding='ascii').strip())
        except (OSError, ValueError):
            return True
        return time.time() - stamp > _STALE_AFTER


@contextmanager
def exclusive_file_lock(target):
    """对目标文件所在目录加排他锁，保护词库的读改写序列。

    同一线程内可重入：外层已持锁时，内部的 atomic_write 不会重复加锁
    也不会自锁。target 为被保护的文件路径，锁文件固定为其同目录的 .lock。
    """
    lock = Path(target).parent / '.lock'
    key = str(lock.absolute())
    held = getattr(_local, 'held', None)
    if held is None:
        held = _local.held = {}
    if key in held:
        held[key] += 1
        try:
            yield
        finally:
            held[key] -= 1
            if not held[key]:
                del held[key]
        return
    lock.parent.mkdir(parents=True, exist_ok=True)
    if os.name == 'nt':
        import msvcrt
        with open(lock, 'a+b') as stream:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
            held[key] = 1
            try:
                yield
            finally:
                del held[key]
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        with open(lock, 'a+b') as stream:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
            held[key] = 1
            try:
                yield
            finally:
                del held[key]
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
