import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.app import Store, parse_words


class LearningTests(unittest.TestCase):
    def test_upgrade_existing_database(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'old.sqlite3'
            db = sqlite3.connect(path)
            db.execute('CREATE TABLE words(id INTEGER PRIMARY KEY,english TEXT,pos TEXT,meaning TEXT,key TEXT UNIQUE)')
            db.execute("INSERT INTO words VALUES(17,'hello','int.','你好','legacy')")
            db.commit()
            db.close()
            store = Store(path)
            self.assertEqual(store.words()[0][0], 17)
            store.mark(17, 'mastered', 1)
            self.assertIsNone(store.choose())
            store.db.close()

    def test_mastered_priority_and_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'words.sqlite3'
            s=Store(path)
            s.add([('word','n.','词'), ('WORD','v.','措辞'), ('calm','adj.','平静'), ('quiet','adj.','安静')])
            s.mark(1,'mastered',1)
            self.assertEqual({w[1] for w in s.candidates()}, {'calm','quiet'})
            s.mark(3,'priority',1)
            with patch('wordmoment.app.random.choices', return_value=[s.candidates()[0]]) as choose:
                s.choose()
                self.assertEqual(choose.call_args.kwargs['weights'], [3,1])
            self.assertEqual(s.choose(3)[0],4)
            s.db.close()
            s=Store(path)
            self.assertEqual(s.state('WORD'),(1,0))
            self.assertEqual(s.state('calm'),(0,1))
            s.mark(1,'mastered',0)
            self.assertEqual(len(s.candidates()),4)
            for w in s.words(): s.mark(w[0],'mastered',1)
            self.assertIsNone(s.choose())
            s.db.close()

    def test_bundled_data(self):
        root=Path(__file__).resolve().parents[1] / 'src' / 'wordmoment'
        words=parse_words((root/'data/default.tsv').read_text(encoding='utf-8'),'\t')
        report=json.loads((root/'data/coverage.json').read_text(encoding='utf-8'))
        self.assertEqual(len(words),report['default_entries'])
        counts=report['counts']
        self.assertEqual(counts['ielts_rows'],counts['selected_ielts_rows'])
        self.assertGreater(counts['selected_ielts_rows'],5000)
        self.assertEqual(counts['missing_translation'],0)
        self.assertEqual(counts['unknown_pos'],0)


if __name__=='__main__': unittest.main()
