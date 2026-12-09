from pathlib import Path
import sys,tempfile,unittest,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.app import Store


class RollbackCompatibilityTests(unittest.TestCase):
    def test_newer_history_survives_rollback_and_keeps_display_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'history.sqlite3';store=Store(path)
            store.sync_library('default',[('word','n. 词')]);word=store.words('default')[0][0]
            store.record(word)
            with store.db:
                store.db.execute('ALTER TABLE events ADD COLUMN english TEXT')
                store.db.execute("ALTER TABLE events ADD COLUMN kind TEXT DEFAULT 'display'")
                store.db.execute("UPDATE events SET english='word'")
                store.db.execute("INSERT INTO events(word_id,day,at,english,kind) VALUES(?,?,?,?,?)",(word,time.strftime('%Y-%m-%d'),'now','word','browse'))
            store.db.close();store=Store(path)
            try:
                self.assertEqual(store.stats()[2:],(1,1))
                store.sync_library('default',[('WORD','n. 新义')]);updated=store.words('default')[0][0]
                store.record(updated)
                self.assertEqual(store.stats()[2:],(2,1))
                self.assertEqual(store.db.execute('SELECT COUNT(*) FROM events').fetchone()[0],3)
                self.assertEqual(store.db.execute('SELECT english,kind FROM events ORDER BY id DESC LIMIT 1').fetchone(),('word','display'))
            finally:store.db.close()


    def test_orphaned_null_history_does_not_block_card_word_selection(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'history.sqlite3';store=Store(path)
            store.sync_library('default',[('word','n. 词')])
            with store.db:
                store.db.execute('ALTER TABLE events ADD COLUMN english TEXT')
                store.db.execute("ALTER TABLE events ADD COLUMN kind TEXT DEFAULT 'display'")
                store.db.execute("INSERT INTO events(word_id,day,at,english,kind) VALUES(-77,?,?,NULL,'display')",(time.strftime('%Y-%m-%d'),'old'))
                store.db.execute("INSERT INTO events(word_id,day,at,english,kind) VALUES(-88,?,?,NULL,'browse')",(time.strftime('%Y-%m-%d'),'old'))
            store.db.close();store=Store(path)
            try:
                self.assertIsNone(store.db.execute('SELECT casefold(NULL)').fetchone()[0])
                self.assertEqual(store.choose(library_id='default')[1],'word')
                self.assertEqual(store.stats()[2:],(1,1))
                store.record(store.choose(library_id='default')[0])
                self.assertEqual(store.stats()[2:],(2,2))
                self.assertEqual(store.db.execute('SELECT COUNT(*) FROM events').fetchone()[0],3)
            finally:store.db.close()


if __name__=='__main__':unittest.main()

