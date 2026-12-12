"""SQLite schema 版本化迁移。

初始化当前结构并检查版本，拒绝不支持的数据格式。
"""
from datetime import datetime

CURRENT_SCHEMA = 2

SCHEMA_SQL = '''
CREATE TABLE IF NOT EXISTS words (
    id INTEGER PRIMARY KEY, english TEXT, meaning TEXT,
    key TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, word_id INTEGER, day TEXT, at TEXT);
CREATE INDEX IF NOT EXISTS events_word_id ON events(word_id);
CREATE TABLE IF NOT EXISTS word_state (
    english TEXT PRIMARY KEY, mastered INTEGER DEFAULT 0, priority INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS library_members (
    library_id TEXT, word_id INTEGER, PRIMARY KEY(library_id,word_id));
CREATE INDEX IF NOT EXISTS library_members_word_id ON library_members(word_id,library_id);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
'''


def migrate(db):
    """初始化当前数据库结构并记录版本，返回已有版本号。"""
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'schema_meta' in tables:
        version = db.execute('SELECT MAX(version) FROM schema_meta').fetchone()[0] or 0
        if version > CURRENT_SCHEMA:
            raise ValueError('数据由更新版本的软件生成，请使用相同或更新版本打开。')
    columns = {row[1] for row in db.execute('PRAGMA table_info(words)')}
    if columns and columns != {'id', 'english', 'meaning', 'key'}:
        raise ValueError('数据库词条结构不受支持，不会修改现有数据。')
    db.executescript(SCHEMA_SQL)
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS schema_meta '
                   '(version INTEGER PRIMARY KEY, applied_at TEXT)')
        row = db.execute('SELECT MAX(version) FROM schema_meta').fetchone()
        previous = row[0] or 0
        if previous < CURRENT_SCHEMA:
            db.execute('INSERT OR REPLACE INTO schema_meta VALUES(?,?)',
                       (CURRENT_SCHEMA, datetime.now().isoformat(timespec='seconds')))
    return previous
