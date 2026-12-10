"""本地轮转日志与脱敏诊断摘要。

日志只写入应用数据目录，不采集词库内容；诊断摘要只含系统信息与异常类型，
可安全地由用户手动导出给维护者。
"""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import platform
import sys

from .config import LOG_RETENTION

LOG_FILE = 'wordmoment.log'
MAX_BYTES = 1024 * 1024
_configured = False


def log_path(folder):
    return Path(folder) / 'logs' / LOG_FILE


def configure_logging(folder, debug=False):
    """初始化根日志器；重复调用安全，返回日志文件路径。"""
    global _configured
    path = log_path(folder)
    if _configured:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        path, maxBytes=MAX_BYTES, backupCount=LOG_RETENTION, encoding='utf-8')
    handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s %(name)s: %(message)s'))
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    root.addHandler(handler)
    _configured = True
    logging.getLogger(__name__).info('日志已初始化：%s', path)
    return path


def diagnostic_summary(exc=None):
    """生成可复制的诊断文本，不包含用户词库内容。"""
    lines = [
        '词刻诊断信息',
        f'系统：{platform.platform()}',
        f'Python：{sys.version.split()[0]}',
        f'Tk：{"可用" if _tk_available() else "不可用"}',
    ]
    if exc is not None:
        lines += ['', f'异常类型：{type(exc).__name__}', f'异常信息：{exc}']
    return '\n'.join(lines)


def _tk_available():
    try:
        import tkinter
        return True
    except ImportError:
        return False
