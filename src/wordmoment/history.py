"""Portable browsing history; imports merge without duplicating repeated backups."""
from collections import Counter
from datetime import date, datetime
import json
from pathlib import Path

from .vocabulary import atomic_write


def records(store):
    english = 'COALESCE(e.english,w.english)' if 'english' in store.event_columns else 'w.english'
    where = "WHERE e.kind='display'" if 'kind' in store.event_columns else ''
    return [dict(english=e, meaning=m if e is None else (m or ''), legacy_id=-abs(i) if e is None else None, day=d, at=a)
            for e, m, i, d, a in store.db.execute(
                f'SELECT {english},w.meaning,e.word_id,e.day,e.at FROM events e '
                f'LEFT JOIN words w ON w.id=e.word_id {where} ORDER BY e.id')]


def export_history(store, destination):
    path = Path(destination)
    if path.resolve() == store.path.resolve() or path.suffix.lower() != '.json':
        raise ValueError('请选择 JSON 文件，不能覆盖学习数据库。')
    data = records(store)
    atomic_write(path, json.dumps({'format': 'wordmoment-history', 'version': 1,
                                  'records': data}, ensure_ascii=False).encode('utf-8'))
    return len(data)


def read_history(source):
    with Path(source).open('rb') as stream:
        raw = stream.read(100 * 1024 * 1024 + 1)
    if len(raw) > 100 * 1024 * 1024:
        raise ValueError('记录文件不能超过 100 MB。')
    try:
        data = json.loads(raw)
        if (not isinstance(data, dict) or data.get('format') != 'wordmoment-history'
                or data.get('version') != 1 or not isinstance(data.get('records'), list)):
            raise ValueError()
        if len(data['records']) > 500000:
            raise ValueError()
        for row in data['records']:
            if not isinstance(row, dict):
                raise ValueError()
            e, m, i, d, a = (row[k] for k in ('english', 'meaning', 'legacy_id', 'day', 'at'))
            if e is None:
                if type(i) is not int or not -(2**63) < i < 0:
                    raise ValueError()
            elif not isinstance(e, str) or not e.strip() or len(e) > 300:
                raise ValueError()
            if m is not None and (not isinstance(m, str) or len(m) > 8000):
                raise ValueError()
            if not isinstance(d, str) or not isinstance(a, str) or len(a) > 40:
                raise ValueError()
            if date.fromisoformat(d).isoformat() != d or datetime.fromisoformat(a).date().isoformat() != d:
                raise ValueError()
        return data['records']
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError) as exc:
        raise ValueError('无效的浏览记录文件，请选择词刻导出的 JSON 文件。') from exc


def _key(row):
    return (row['english'], row['meaning'], row['legacy_id'], row['day'], row['at'])


def import_history(store, data):
    existing = Counter(_key(row) for row in records(store))
    added = 0
    with store.db:
        for row in data:
            key = _key(row)
            if existing[key]:
                existing[key] -= 1
                continue
            e, m = row['english'], row['meaning']
            if e is not None:
                word_key = json.dumps([e.casefold(), (m or '').casefold()], ensure_ascii=False)
                store.db.execute('INSERT OR IGNORE INTO words(english,meaning,key) VALUES(?,?,?)',
                                 (e, m or '', word_key))
                word_id = store.db.execute('SELECT id FROM words WHERE key=?', (word_key,)).fetchone()[0]
            else:
                word_id = -abs(row['legacy_id'])
            fields, values = ['word_id', 'day', 'at'], [word_id, row['day'], row['at']]
            if 'english' in store.event_columns:
                fields.append('english'); values.append(e.casefold() if e else None)
            if 'kind' in store.event_columns:
                fields.append('kind'); values.append('display')
            store.db.execute(f"INSERT INTO events({','.join(fields)}) VALUES({','.join('?' for _ in fields)})", values)
            added += 1
        store.db.execute('DELETE FROM daily_stats')
        where = "WHERE kind='display'" if 'kind' in store.event_columns else ''
        identity = 'COALESCE(english,CAST(word_id AS TEXT))' if 'english' in store.event_columns else 'word_id'
        store.db.execute('INSERT INTO daily_stats(day,displays,unique_words) '
                         f'SELECT day,COUNT(*),COUNT(DISTINCT {identity}) FROM events {where} GROUP BY day')
    return added


def clear_history(store):
    with store.db:
        count = store.db.execute('SELECT COUNT(*) FROM events').fetchone()[0]
        store.db.execute('DELETE FROM events')
        store.db.execute('DELETE FROM daily_stats')
    return count
