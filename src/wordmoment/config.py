"""路径、环境变量与保留策略配置。"""
import os
from pathlib import Path

APP_NAME = '词刻'
APP_ID = 'WordMoment'
DATA_ENV_VAR = 'WORDMOMENT_DATA'
LIBRARY_ENV_VAR = 'WORDMOMENT_LIBRARIES'

# 后端默认参数。
LOG_RETENTION = 3
EVENT_RETENTION_DAYS = 0  # 0 表示不自动清理，避免改变历史统计口径。
CARD_TICK_MS = 500
MAINTENANCE_INTERVAL = 3600


def resolve_data_dir(platform, home, environ=None):
    """解析应用数据目录，支持显式环境变量覆盖。

    home 可以是路径或可调用对象；后者用于惰性求值，避免环境变量覆盖时
    仍需读取 HOME/USERPROFILE。
    """
    environ = os.environ if environ is None else environ
    override = environ.get(DATA_ENV_VAR)
    if override:
        return Path(override).expanduser()
    home = home() if callable(home) else home
    if platform == 'win32':
        base = Path(environ.get('LOCALAPPDATA', str(home)))
        current = base / APP_ID
    elif platform == 'darwin':
        base = Path(home) / 'Library' / 'Application Support'
        current = base / APP_ID
    else:
        base = Path(environ.get('XDG_DATA_HOME', str(Path(home) / '.local/share')))
        current = base / 'wordmoment'
    return current


def resolve_library_dir(project_root, environ=None, data_path=None):
    """个人词库使用固定数据目录，独立于程序安装或源码位置。"""
    environ = os.environ if environ is None else environ
    override = environ.get(LIBRARY_ENV_VAR)
    if override:
        return Path(override).expanduser()
    candidate = Path(project_root) / '词库'
    return Path(data_path) / '词库' if data_path is not None else candidate


def default_card_config(root):
    return {'ui_font_size':10,'word_font_size':36,'meaning_font_size':14,
            'interval':120,'opacity':92,'width':420,'height':300,
            'x':max(0,root.winfo_screenwidth()-450),'y':max(0,root.winfo_screenheight()-380)}
