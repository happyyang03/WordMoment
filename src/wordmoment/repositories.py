"""SQLite 词条索引、展示记录、标记与设置。"""
import json
from pathlib import Path
import random
import sqlite3
import time

from . import domain, maintenance, migrations


def _casefold(text):
    return str(text).strip().casefold() if text is not None else None


class ProgressRepository:
    def __init__(self, path, rng=None):
        self.path = Path(path)
        self.db = sqlite3.connect(str(self.path))
        try:
            self.db.create_function('casefold', 1, _casefold, deterministic=True)
            self.rng = rng or random
            self.previous_schema = migrations.migrate(self.db)
            maintenance.ensure_daily_rollup(self.db)
            self.event_columns = {
                row[1] for row in self.db.execute('PRAGMA table_info(events)')}
        except BaseException:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def add(self, rows):
        before = self.db.total_changes
        with self.db:
            self.db.executemany(
                'INSERT OR IGNORE INTO words(english,meaning,key) VALUES(?,?,?)',
                [(*r, json.dumps([s.casefold() for s in r], ensure_ascii=False))
                 for r in rows])
        return self.db.total_changes - before

    def words(self, library_id=None):
        if library_id is None:
            return self.db.execute('SELECT id,english,meaning FROM words').fetchall()
        return self.db.execute(
            'SELECT w.id,w.english,w.meaning FROM words w '
            'JOIN library_members m ON m.word_id=w.id WHERE m.library_id=?',
            (library_id,)).fetchall()

    def sync_library(self, library_id, rows):
        prepared = [(*r, json.dumps([v.casefold() for v in r], ensure_ascii=False))
                    for r in rows]
        with self.db:
            self.db.executemany(
                'INSERT OR IGNORE INTO words(english,meaning,key) VALUES(?,?,?)',
                prepared)
            self.db.execute('DELETE FROM library_members WHERE library_id=?',
                            (library_id,))
            self.db.executemany(
                'INSERT OR IGNORE INTO library_members(library_id,word_id) '
                'SELECT ?,id FROM words WHERE key=?',
                [(library_id, r[2]) for r in prepared])

    def retain_libraries(self, identifiers):
        with self.db:
            if identifiers:
                placeholders = ','.join('?' for _ in identifiers)
                self.db.execute(
                    f'DELETE FROM library_members WHERE library_id NOT IN ({placeholders})',
                    identifiers)
            else:
                self.db.execute('DELETE FROM library_members')

    def state(self, english):
        row = self.db.execute(
            'SELECT mastered,priority FROM word_state WHERE english=?',
            (english.casefold(),)).fetchone()
        return row or (0, 0)

    def mark(self, word_id, field, value):
        if field not in ('mastered', 'priority'):
            raise ValueError('无效状态')
        before = self._history_stamp()
        english = self.db.execute(
            'SELECT english FROM words WHERE id=?', (word_id,)).fetchone()[0].casefold()
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO word_state(english) VALUES(?)',
                            (english,))
            self.db.execute(f'UPDATE word_state SET {field}=? WHERE english=?',
                            (int(bool(value)), english))
        self._advance_history_caches(before)

    def annotated(self, library_id=None, listed_only=False):
        query = """SELECT w.id,w.english,w.meaning,
            COALESCE(s.mastered,0),COALESCE(s.priority,0) FROM words w
            LEFT JOIN word_state s ON s.english=casefold(w.english)"""
        if library_id is not None:
            return self.db.execute(
                query + ' WHERE w.id IN '
                '(SELECT word_id FROM library_members WHERE library_id=?)',
                (library_id,)).fetchall()
        if listed_only:
            query += ' WHERE EXISTS (SELECT 1 FROM library_members m WHERE m.word_id=w.id)'
        return self.db.execute(query).fetchall()

    def word_sources(self):
        result = {}
        for word_id, library_id in self.db.execute(
                'SELECT word_id,library_id FROM library_members ORDER BY library_id'):
            result.setdefault(word_id, []).append(library_id)
        return result

    def candidates(self, last_id=None, library_id=None):
        return domain.active_candidates(self.annotated(library_id), last_id)

    def _history_stamp(self):
        return self.db.total_changes, self.db.execute('PRAGMA data_version').fetchone()[0]

    def _advance_history_caches(self, before):
        """Known settings/mark writes do not change event counts or word identities."""
        after = self._history_stamp()
        if before[1] != after[1]:
            return
        for attribute in ('_shown_cache', '_stats_cache'):
            cached = getattr(self, attribute, None)
            if cached is not None and cached[0] == before:
                setattr(self, attribute, (after, *cached[1:]))

    def choose(self, last_id=None, library_id=None):
        words = self.candidates(last_id, library_id)
        if not words:
            return None
        stamp = self._history_stamp()
        cached = getattr(self, '_shown_cache', None)
        where = "e.kind='display'" if 'kind' in self.event_columns else '1'
        if cached is not None and cached[0] == stamp:
            shown = cached[1]
        elif 'english' in self.event_columns:
            shown = dict(self.db.execute(
                f'SELECT COALESCE(e.english,casefold(w.english)),COUNT(*) '
                f'FROM events e LEFT JOIN words w ON w.id=e.word_id '
                f'WHERE {where} GROUP BY 1'))
        else:
            shown = dict(self.db.execute(
                f'SELECT e.word_id,COUNT(*) FROM events e WHERE {where} '
                'GROUP BY e.word_id'))
        self._shown_cache = (stamp, shown)
        counts = ([shown.get(w[1].casefold(), shown.get(w[0], 0)) for w in words]
                  if 'english' in self.event_columns else [shown.get(w[0], 0) for w in words])
        return self.rng.choices(
            words, weights=domain.priority_weights(words, counts), k=1)[0]

    def record(self, word_id):
        before = self._history_stamp()
        fields = ['word_id', 'day', 'at']
        values = [word_id, time.strftime('%Y-%m-%d'),
                  time.strftime('%Y-%m-%d %H:%M:%S')]
        if 'english' in self.event_columns:
            row = self.db.execute('SELECT english FROM words WHERE id=?',
                                  (word_id,)).fetchone()
            if row is None:
                return
            fields.append('english')
            values.append(row[0].strip().casefold())
        if 'kind' in self.event_columns:
            fields.append('kind')
            values.append('display')
        identity = values[fields.index('english')] if 'english' in fields else word_id
        with self.db:
            self.db.execute(
                'INSERT INTO events(' + ','.join(fields) + ') VALUES('
                + ','.join('?' for _ in fields) + ')', values)
        after = self._history_stamp()
        if after[1] != before[1] or after[0] != before[0] + 1:
            return  # Other connections changed history; rebuild caches on next read.
        shown = getattr(self, '_shown_cache', None)
        if shown is not None and shown[0] == before:
            shown[1][identity] = shown[1].get(identity, 0) + 1
            self._shown_cache = (after, shown[1])
        cached = getattr(self, '_stats_cache', None)
        if cached is not None and cached[0] == before and cached[1] == values[1]:
            _, day, counts, all_ids, today_ids = cached
            today, _, total, _ = counts
            if identity is not None:
                all_ids.add(identity)
                today_ids.add(identity)
            self._stats_cache = (after, day, (today+1,len(today_ids),total+1,len(all_ids)),
                                 all_ids, today_ids)

    def stats(self):
        stamp, day = self._history_stamp(), time.strftime('%Y-%m-%d')
        cached = getattr(self, '_stats_cache', None)
        if cached is not None and cached[:2] == (stamp, day):
            return cached[2]
        where = "kind='display'" if 'kind' in self.event_columns else '1'
        identity = (
            "COALESCE(english,(SELECT casefold(w.english) FROM words w "
            "WHERE w.id=events.word_id),'legacy:' || word_id)"
            if 'english' in self.event_columns else 'word_id')
        all_ids, today_ids = set(), set()
        today = total = 0
        for ident, is_today, count in self.db.execute(
                f'SELECT {identity},day=?,COUNT(*) FROM events WHERE {where} GROUP BY 1,2',
                (day,)):
            total += count
            if ident is not None:
                all_ids.add(ident)
            if is_today:
                today += count
                if ident is not None:
                    today_ids.add(ident)
        counts = today, len(today_ids), total, len(all_ids)
        self._stats_cache = (stamp, day, counts, all_ids, today_ids)
        return counts

    def get(self, key, default):
        row = self.db.execute('SELECT value FROM settings WHERE key=?',
                              (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        self.set_many({key: value})

    def set_many(self, values):
        before = self._history_stamp()
        with self.db:
            self.db.executemany(
                'INSERT OR REPLACE INTO settings VALUES(?,?)',
                [(key, json.dumps(value)) for key, value in values.items()])
        self._advance_history_caches(before)
