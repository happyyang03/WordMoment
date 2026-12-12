import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment import app


class BrandingTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(app.APP_NAME, '词刻')
        self.assertEqual(app.APP_ID, 'WordMoment')

    def test_fixed_data_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            for platform in ('win32', 'darwin', 'linux'):
                with self.subTest(platform=platform), patch('wordmoment.app.sys.platform', platform), patch('wordmoment.app.Path.home', return_value=base), patch.dict(os.environ, {'LOCALAPPDATA':folder,'XDG_DATA_HOME':folder}, clear=True):
                    location=base/'Library'/'Application Support' if platform=='darwin' else base
                    current=location/('wordmoment' if platform=='linux' else 'WordMoment')
                    legacy=location/('desktop-words' if platform=='linux' else 'DesktopWords')
                    self.assertEqual(app.data_dir(),current)
                    legacy.mkdir(parents=True,exist_ok=True)
                    (legacy/'words.sqlite3').touch()
                    self.assertEqual(app.data_dir(),current)
                    current.mkdir(parents=True,exist_ok=True)
                    (current/'words.sqlite3').touch()
                    self.assertEqual(app.data_dir(),current)
                    (current/'words.sqlite3').unlink()
                    (legacy/'words.sqlite3').unlink()

    def test_environment_override(self):
        with patch.dict(os.environ, {'WORDMOMENT_DATA':'new','DESKTOP_WORDS_DATA':'old'}, clear=True):
            self.assertEqual(app.data_dir(),Path('new'))
        with patch('wordmoment.app.Path.home', return_value=Path('home')), patch.dict(os.environ, {'DESKTOP_WORDS_DATA':'old'}, clear=True):
            self.assertNotEqual(app.data_dir(),Path('old'))
