from pathlib import Path
import hashlib
import tempfile
import unittest
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from wordmoment.vocabulary import LibraryManager, inspect_file, tsv_bytes


class ExportTests(unittest.TestCase):
    def test_sync_skips_unchanged_files_but_detects_external_edits(self):
        from wordmoment.repositories import ProgressRepository
        store = ProgressRepository(self.root / 'progress.sqlite3')
        try:
            self.manager.synchronize(store)
            with patch.object(self.manager, 'read', wraps=self.manager.read) as read:
                self.manager.synchronize(store)
                read.assert_not_called()
            self.seed.write_bytes(tsv_bytes([('word', 'n. 字\nv. 措辞')]))
            with patch.object(self.manager, 'read', wraps=self.manager.read) as read:
                self.manager.synchronize(store)
                read.assert_called_once()
            self.assertEqual(store.words('default')[0][2], 'n. 字\nv. 措辞')
        finally:
            store.close()

    def test_malformed_metadata_is_reported_without_stopping_scan(self):
        import json
        bad = self.manager.root / '错误词库'
        bad.mkdir()
        for content in ([], None, 'invalid', {'schema_version': 2, 'id': []}):
            (bad / 'meta.json').write_text(json.dumps(content), encoding='utf-8')
            self.assertEqual([lib.id for lib in self.manager.libraries()], ['default'])
            self.assertEqual(len(self.manager.warnings), 1)

    def test_legacy_backup_entry_cannot_write_to_bundled_directory(self):
        with self.assertRaises(ValueError):
            self.manager.backup_library(self.manager.get('default'))
        self.assertFalse((self.seed.parent / 'backups').exists())

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.seed = self.root / 'seed.tsv'
        self.seed.write_bytes(tsv_bytes([('word', 'n. 词\nv. 措辞')]))
        self.manager = LibraryManager(self.root / 'libraries', self.seed)

    def test_csv_tsv_roundtrip_and_source_unchanged(self):
        original = self.seed.read_bytes()
        for suffix in ('.csv', '.tsv'):
            target = self.root / ('export' + suffix)
            self.assertEqual(self.manager.export('default', target), 1)
            self.assertEqual(inspect_file(target, '导出').rows, self.manager.read(self.manager.get('default')))
        self.assertEqual(self.seed.read_bytes(), original)

    def test_empty_personal_and_failed_export(self):
        library = self.manager.create_empty('个人')
        target = self.root / 'empty.tsv'
        self.assertEqual(self.manager.export(library.id, target), 0)
        self.assertEqual(target.read_bytes(), tsv_bytes([]))
        with patch('wordmoment.vocabulary.os.replace', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):self.manager.export(library.id, target)
        self.assertEqual(target.read_bytes(), tsv_bytes([]))

    def test_managed_files_cannot_be_export_targets(self):
        personal = self.manager.create_empty('个人')
        for target in (self.seed, personal.path, self.manager.root / 'other.csv'):
            with self.assertRaises(ValueError):self.manager.export('default', target)

    def test_commit_cannot_bypass_default_guard(self):
        personal = self.manager.create_empty('个人')
        source = self.root / 'input.tsv'
        source.write_bytes(tsv_bytes([('new', 'adj. 新的')]))
        report = self.manager.inspect(source, mode='existing', target_id=personal.id)
        report.target_id = 'default'
        report.target_sha256 = hashlib.sha256(self.seed.read_bytes()).hexdigest()
        with self.assertRaises(ValueError):self.manager.commit(report, confirmed=True)

    def test_legacy_editable_default_kept_as_personal_copy(self):
        import json
        old = self.manager.root / '默认词库'
        old.mkdir()
        (old / 'meta.json').write_text(json.dumps({'id': 'default', 'schema_version': 2}), encoding='utf-8')
        data = tsv_bytes([('saved', 'adj. 保存的')])
        (old / 'words.tsv').write_bytes(data)
        personal = self.manager.get('legacy_personal_default')
        self.assertFalse(personal.is_default)
        self.assertEqual(personal.path.read_bytes(), data)
        self.manager.add_word(personal.id, ('new', 'adj. 新的'))
        self.assertEqual(self.manager.read(self.manager.get('default')), [('word', 'n. 词\nv. 措辞')])


if __name__ == '__main__':unittest.main()
