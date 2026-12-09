from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.app import Store


class RotationTests(unittest.TestCase):
    def test_priority_and_less_seen_weights(self):
        with tempfile.TemporaryDirectory() as folder:
            store=Store(Path(folder)/'state.sqlite3')
            try:
                store.add([('first','n. 一'),('second','n. 二'),('third','n. 三')])
                words=store.words();a,b,c=(w[0] for w in words)
                store.mark(a,'priority',1);store.mark(c,'mastered',1)
                def capture(rows,weights,k):
                    self.assertEqual(k,1)
                    self.assertEqual({w[0]:weight for w,weight in zip(rows,weights)},expected)
                    return [rows[0]]
                with patch('wordmoment.app.random.choices',side_effect=capture):
                    expected={a:3,b:1};store.choose()
                    for _ in range(5):store.record(a)
                    expected={a:.5,b:1};store.choose()
                    expected={b:1};store.choose(last_id=a)
                store.mark(b,'mastered',1)
                self.assertEqual(store.choose(last_id=a)[0],a)
                store.mark(a,'mastered',1)
                self.assertIsNone(store.choose())
            finally:store.db.close()


if __name__=='__main__':unittest.main()
