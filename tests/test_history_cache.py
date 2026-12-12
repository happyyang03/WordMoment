from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.repositories import ProgressRepository


class HistoryCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'state.sqlite3'
        self.store=ProgressRepository(self.path);self.addCleanup(lambda:self.store.close())
        self.store.sync_library('book',[('apple','n. 苹果'),('book','n. 书')])
        self.first,self.second=[row[0] for row in self.store.words('book')]

    def test_repeated_records_do_not_rescan_history(self):
        self.store.choose(library_id='book');self.store.stats()
        queries=[];self.store.db.set_trace_callback(queries.append)
        for _ in range(10):
            self.store.record(self.first)
            self.store.choose(library_id='book')
            self.assertEqual(self.store.stats()[0],_+1)
        self.assertEqual(self.store.stats(),(10,1,10,1))
        self.assertFalse(any('GROUP BY' in q.upper() for q in queries))

    def test_external_writer_and_same_connection_delete_invalidate(self):
        self.store.stats();self.store.choose(library_id='book')
        other=sqlite3.connect(self.path)
        try:
            with other:other.execute('INSERT INTO events(word_id,day,at) VALUES(?,?,?)',
                (self.second,time.strftime('%Y-%m-%d'),'now'))
        finally:other.close()
        self.assertEqual(self.store.stats(),(1,1,1,1))
        rng=Mock();rng.choices.side_effect=lambda rows,**kwargs:[rows[0]];self.store.rng=rng
        self.store.choose(library_id='book')
        self.assertEqual(rng.choices.call_args.kwargs['weights'],[1.0,0.5])
        with self.store.db:self.store.db.execute('DELETE FROM events')
        self.assertEqual(self.store.stats(),(0,0,0,0))
        self.store.choose(library_id='book')
        self.assertEqual(rng.choices.call_args.kwargs['weights'],[1.0,1.0])

    def test_midnight_changes_daily_counts(self):
        self.store.record(self.first);self.store.stats()
        with patch('wordmoment.repositories.time.strftime',return_value='2099-01-01'):
            self.assertEqual(self.store.stats(),(0,0,1,1))

    def test_settings_and_marks_do_not_rescan_events(self):
        self.store.record(self.first)
        self.store.stats();self.store.choose(library_id='book')
        queries=[];self.store.db.set_trace_callback(queries.append)
        self.store.set_many({'theme':'blue','mask_english':True})
        self.store.mark(self.first,'priority',True)
        self.store.record(self.second)
        self.store.choose(library_id='book')
        self.assertEqual(self.store.stats(),(2,2,2,2))
        self.assertFalse(any('GROUP BY' in q.upper() for q in queries))

    def test_newer_event_schema_preserves_identity_and_kind(self):
        with self.store.db:
            self.store.db.execute('ALTER TABLE events ADD COLUMN english TEXT')
            self.store.db.execute("ALTER TABLE events ADD COLUMN kind TEXT DEFAULT 'display'")
        self.store.close();self.store=ProgressRepository(self.path)
        self.store.stats();self.store.choose(library_id='book');self.store.record(self.first)
        self.store.sync_library('book',[('APPLE','n. 新释义')])
        apple=self.store.words('book')[0][0]
        self.store.stats();self.store.choose(library_id='book');self.store.record(apple)
        with self.store.db:
            self.store.db.execute("INSERT INTO events(word_id,day,english,kind) VALUES(?,?,?,?)",
                (apple,time.strftime('%Y-%m-%d'),'apple','browse'))
        self.assertEqual(self.store.stats(),(2,1,2,1))

    def test_null_identity_and_failed_write_leave_counts_correct(self):
        with self.store.db:
            self.store.db.execute('INSERT INTO events(word_id,day) VALUES(NULL,?)',
                (time.strftime('%Y-%m-%d'),))
        self.assertEqual(self.store.stats(),(1,0,1,0))
        self.store.db.execute('PRAGMA query_only=ON')
        with self.assertRaises(sqlite3.OperationalError):self.store.record(self.first)
        self.assertEqual(self.store.stats(),(1,0,1,0))
