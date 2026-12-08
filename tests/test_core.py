import sys
from pathlib import Path
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.app import Store, parse_words, idle_seconds


class CoreTests(unittest.TestCase):
    def test_import_formats(self):
        self.assertEqual(parse_words('\ufeffenglish,pos,meaning\nWord,n.,"含,逗号"\nword,N.,"含,逗号"'), [('Word', 'n.', '含,逗号')])
        self.assertEqual(parse_words('英文\t词性\t中文释义\nhello\tint.\t你好', '\t'), [('hello', 'int.', '你好')])

    def test_invalid(self):
        for text in ['', 'a,b', 'a,,中', 'a,b,c,d', 'a,b,"unterminated', 'a,b,"换\n行"', 'a,b,' + '中' * 301]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_words(text)

    def test_storage_and_atomic_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.sqlite3'
            s = Store(path)
            self.assertEqual(s.add([('Hello', 'n.', '你好')]), 1)
            self.assertEqual(s.add([('hello', 'N.', '你好')]), 0)
            self.assertEqual(s.add([('hello', 'v.', '招呼')]), 1)
            with self.assertRaises(ValueError):
                s.add(parse_words('new,n.,新\nbroken'))
            self.assertEqual(len(s.words()), 2)
            s.record(s.words()[0][0])
            s.record(s.words()[0][0])
            self.assertEqual(s.stats(), (2, 1, 2, 1))
            s.db.execute("UPDATE events SET day='2000-01-01'")
            s.db.commit()
            self.assertEqual(s.stats(), (0, 0, 2, 1))
            s.set('interval', 12)
            s.db.close()
            s = Store(path)
            self.assertEqual(s.get('interval', 20), 12)
            self.assertEqual(len(s.words()), 2)
            s.db.close()

    def test_idle(self):
        result = idle_seconds()
        if sys.platform == 'win32':
            self.assertIsInstance(result, float)
            self.assertGreaterEqual(result, 0)
        else:
            self.assertIsNone(result)


if __name__ == '__main__':
    unittest.main()
