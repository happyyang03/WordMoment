import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.repositories import ProgressRepository
from wordmoment.history import export_history, read_history, import_history, clear_history


class HistoryTransferTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.source = self.store('source')
        self.source.sync_library('book', [('apple', '苹果')])
        self.word = self.source.words('book')[0][0]
        self.source.record(self.word)
        self.source.record(self.word)
        self.path = self.folder / 'history.json'

    def store(self, name):
        store = ProgressRepository(self.folder / (name + '.sqlite3'))
        self.addCleanup(store.close)
        return store

    def test_roundtrip_merge_keeps_multiplicity_and_word_identity(self):
        self.assertEqual(export_history(self.source, self.path), 2)
        target = self.store('target')
        target.sync_library('book', [('other', '其他'), ('apple', '苹果')])
        target.stats(); target.choose(library_id='book')
        data = read_history(self.path)
        self.assertEqual(import_history(target, data), 2)
        self.assertEqual(target.stats(), self.source.stats())
        self.assertEqual(import_history(target, data), 0)
        self.assertEqual(target.db.execute('SELECT displays FROM daily_stats').fetchone()[0], 2)
        self.assertEqual(target.db.execute('SELECT DISTINCT w.english FROM events e JOIN words w ON w.id=e.word_id').fetchone()[0], 'apple')

    def test_clear_invalidates_cache_but_preserves_marks_settings_words(self):
        self.source.mark(self.word, 'priority', True)
        self.source.set('theme', 'blue')
        self.source.stats(); self.source.choose(library_id='book')
        self.assertEqual(clear_history(self.source), 2)
        self.assertEqual(self.source.stats(), (0, 0, 0, 0))
        self.assertEqual(self.source.state('apple'), (0, 1))
        self.assertEqual(self.source.get('theme', ''), 'blue')
        self.assertEqual(len(self.source.words('book')), 1)
        self.assertEqual(self.source.db.execute('SELECT COUNT(*) FROM daily_stats').fetchone()[0], 0)

    def test_invalid_file_and_database_overwrite_rejected(self):
        export_history(self.source, self.path)
        data = json.loads(self.path.read_text(encoding='utf-8'))
        data['records'][1]['day'] = 'invalid'
        self.path.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaises(ValueError): read_history(self.path)
        with self.assertRaises(ValueError): export_history(self.source, self.source.path)
        self.assertEqual(self.source.stats()[2], 2)

    def test_import_failure_rolls_back(self):
        export_history(self.source, self.path)
        target = self.store('target')
        target.db.execute("CREATE TRIGGER fail_import BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'failure'); END")
        with self.assertRaises(sqlite3.Error): import_history(target, read_history(self.path))
        self.assertEqual(target.words(), [])
        self.assertEqual(target.stats()[2], 0)

    def test_orphan_history_survives_roundtrip(self):
        with self.source.db:
            self.source.db.execute('UPDATE events SET word_id=-123')
        export_history(self.source, self.path)
        target = self.store('target')
        data = read_history(self.path)
        self.assertEqual(import_history(target, data), 2)
        self.assertEqual(import_history(target, data), 0)
        self.assertEqual(target.stats()[2:], (2, 1))
