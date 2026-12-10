"""维护任务：备份轮换、事件保留与按日聚合。

默认不自动删除任何历史数据；所有清理都必须显式调用并设置保留期。
"""
from datetime import datetime, timedelta
from pathlib import Path
import re

STAMPED = re.compile(r'^\d{8}-\d{6}-[0-9a-f]{8}\.tsv$')


def prune_backups(folder, keep=20):
    """只保留 original.tsv 与最近 keep 份时间戳备份，返回清理数量。"""
    folder = Path(folder)
    if not folder.is_dir():
        return 0
    files = [p for p in folder.iterdir()
             if p.is_file() and STAMPED.match(p.name)]
    files.sort(key=lambda p: p.name, reverse=True)
    removed = 0
    for old in files[max(0, keep):]:
        try:
            old.unlink()
            removed += 1
        except OSError:
            pass
    return removed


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
    """按当前事件表回填按日聚合；identity 兼容新旧事件列。"""
    ensure_daily_rollup(db)
    columns = {row[1] for row in db.execute('PRAGMA table_info(events)')}
    identity = ('COALESCE(english, CAST(word_id AS TEXT))'
                if 'english' in columns else 'CAST(word_id AS TEXT)')
    where = "kind='display'" if 'kind' in columns else '1'
    with db:
        db.execute('DELETE FROM daily_stats')
        db.execute(
            'INSERT INTO daily_stats(day,displays,unique_words) '
            f'SELECT day, COUNT(*), COUNT(DISTINCT {identity}) '
            f'FROM events WHERE {where} GROUP BY day')
    return db.execute('SELECT COUNT(*) FROM daily_stats').fetchone()[0]
