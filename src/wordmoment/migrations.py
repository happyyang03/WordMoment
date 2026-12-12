"""SQLite schema 版本化迁移。

替代散落在仓储构造函数中的 PRAGMA 判断；新增迁移只需追加版本步骤。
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
    """把数据库升级到 CURRENT_SCHEMA，返回升级前的版本号。"""
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'schema_meta' in tables:
        version = db.execute('SELECT MAX(version) FROM schema_meta').fetchone()[0] or 0
        if version > CURRENT_SCHEMA:
            raise ValueError('数据由更新版本的软件生成，请使用相同或更新版本打开。')
    columns = {row[1] for row in db.execute('PRAGMA table_info(words)')}
    if 'pos' in columns:
        # 旧三列索引一次删除；曝光事件改为负数 word_id 隔离，保留历史统计。
        with db:
            db.execute('DROP TABLE words')
            tables = {row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            if 'library_members' in tables:
                db.execute('DELETE FROM library_members')
            if 'events' in tables:
                db.execute('UPDATE events SET word_id=-abs(word_id) WHERE word_id>0')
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
