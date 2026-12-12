"""事件保留与按日聚合；事件保留期为 0 时不清理事件。"""
from datetime import datetime, timedelta


def compact_events(db, retention_days=0):
    """删除超过保留期的展示事件；retention_days<=0 表示不清理。"""
    if not retention_days or retention_days <= 0:
        return 0
    cutoff = (datetime.now() - timedelta(days=int(retention_days))).strftime('%Y-%m-%d')
    with db:
        cursor = db.execute('DELETE FROM events WHERE day < ?', (cutoff,))
    return cursor.rowcount


def ensure_daily_rollup(db):
    """创建按日聚合表；不改动现有统计查询，避免改变历史口径。"""
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS daily_stats ('
                   'day TEXT PRIMARY KEY, displays INTEGER DEFAULT 0, '
                   'unique_words INTEGER DEFAULT 0)')
    return True


def rebuild_daily_rollup(db):
    """按展示事件回填每日统计。"""
    ensure_daily_rollup(db)
    with db:
        db.execute('DELETE FROM daily_stats')
        db.execute(
            'INSERT INTO daily_stats(day,displays,unique_words) '
            'SELECT day, COUNT(*), COUNT(DISTINCT word_id) '
            'FROM events GROUP BY day')
    return db.execute('SELECT COUNT(*) FROM daily_stats').fetchone()[0]
