"""Release cleanup must preserve unrelated files and the current version."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    'release_windows', Path(__file__).resolve().parents[1] / 'tools/release_windows.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseCleanupTests(unittest.TestCase):
    def test_removes_only_recognized_old_outputs(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            keep = {'WordMoment.exe', 'WordMoment-1.0.0-windows-x64.zip',
                    'WordMoment-1.0.0-windows-x64.sha256', 'notes.txt', 'other.zip'}
            old = {'WordMoment-0.3.2-windows-x64.zip', 'WordMoment-0.3.2-windows-x64.sha256',
                   'wordmoment-0.3.2-py3-none-any.whl'}
            for name in keep | old:
                (folder / name).write_text('keep or remove', encoding='utf-8')
            directory = folder / 'WordMoment-0.3.0-windows-x64.zip'
            directory.mkdir()
            self.assertEqual(set(release.clean_old_releases(folder, '1.0.0')), old)
            self.assertEqual({p.name for p in folder.iterdir()}, keep | {directory.name})

    def test_unrelated_checksum_list_is_not_deleted(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            sums = folder / 'SHA256SUMS.txt'
            sums.write_text('user-owned checksum list', encoding='utf-8')
            release.clean_old_releases(folder, '1.0.0')
            self.assertTrue(sums.exists())
            sums.write_text('a' * 64 + '  WordMoment.exe\n', encoding='utf-8')
            self.assertEqual(release.clean_old_releases(folder, '1.0.0'), ['SHA256SUMS.txt'])
