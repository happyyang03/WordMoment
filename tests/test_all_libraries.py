from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.repositories import ProgressRepository


class AllLibraryTests(unittest.TestCase):
    def test_sources_and_membership_exclude_historical_words(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ProgressRepository(Path(folder) / 'state.sqlite3')
            try:
                store.sync_library('a', [('apple', 'n. 苹果'), ('old', 'adj. 旧的')])
                old = next(w[0] for w in store.words('a') if w[1] == 'old')
                store.record(old)
                store.sync_library('a', [('apple', 'n. 苹果')])
                store.sync_library('b', [('apple', 'n. 苹果'), ('apple', 'n. 苹果树')])
                rows = store.annotated(listed_only=True)
                self.assertEqual(len(rows), 2)
                same = next(w for w in rows if w[2] == 'n. 苹果')
                self.assertEqual(store.word_sources()[same[0]], ['a', 'b'])
                store.mark(same[0], 'priority', True)
                self.assertTrue(all(w[4] for w in store.annotated(listed_only=True)))
                store.retain_libraries(['a'])
                self.assertEqual(len(store.annotated(listed_only=True)), 1)
                self.assertEqual(store.word_sources()[same[0]], ['a'])
                self.assertEqual(store.stats()[2], 1)
            finally:
                store.close()


if __name__ == '__main__':unittest.main()
