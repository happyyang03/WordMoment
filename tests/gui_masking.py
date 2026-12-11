"""Independent click-to-reveal masks, word changes and saved preferences."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.app import App,Store
from wordmoment.vocabulary import LibraryManager,tsv_bytes
from wordmoment.ui import COLORS


def run():
    with tempfile.TemporaryDirectory() as folder:
        folder=Path(folder)
        seed=folder/'seed.tsv'
        seed.write_bytes(tsv_bytes([('remember','v. 记住\nn. 记忆'),('learn','v. 学习')]))
        manager=LibraryManager(folder/'libraries',seed)
        path=folder/'state.sqlite3'
        root=tk.Tk();root.withdraw();errors=[]
        root.report_callback_exception=lambda *args:errors.append(args)
        app=App(root,Store(path),manager);root.after_cancel(app.timer_id)
        try:
            # Preferences are valid before the floating card has been created.
            app.mask_meaning.set(True);app.save_card_masks()
            app.set_card_enabled(True);root.update()
            assert not app.word_mask.winfo_ismapped() and app.meaning_mask.winfo_ismapped()
            before=app.store.stats();word=app.last_id;geometry=dict(app.config)
            app.meaning_mask.event_generate('<Button-1>',x=5,y=5);root.update()
            assert not app.meaning_mask.winfo_ismapped()
            assert app.store.stats()==before and app.last_id==word and app.config==geometry
            app.next_word();root.update();assert app.meaning_mask.winfo_ismapped()
            app.mask_english.set(True);app.save_card_masks();root.update()
            assert app.word_mask.winfo_ismapped() and app.meaning_mask.winfo_ismapped()
            app.word_mask.event_generate('<Button-1>',x=5,y=5);root.update()
            assert not app.word_mask.winfo_ismapped() and app.meaning_mask.winfo_ismapped()
            app.change_theme('blue');root.update()
            assert app.meaning_mask.cget('fg')==COLORS['accent_text']
            assert not app.word_mask.winfo_ismapped()
            for _ in range(20):
                app.reveal_card_part('english');app.reveal_card_part('meaning')
                app.next_word();root.update()
                assert app.word_mask.winfo_ismapped() and app.meaning_mask.winfo_ismapped()
            app.fields['width'].set('360');app.fields['height'].set('240')
            app.fields['word_font_size'].set('56');app.save();root.update()
            assert app.word_mask.winfo_width()==app.word_label.winfo_width()
            assert app.meaning_mask.winfo_height()==app.meaning_label.winfo_height()
            app.reset_card_geometry();root.update()
            assert app.mask_english.get() and app.mask_meaning.get()
            assert not errors,errors
        finally:app.quit()
        root=tk.Tk();root.withdraw()
        app=App(root,Store(path),manager);root.after_cancel(app.timer_id)
        try:
            assert app.mask_english.get() and app.mask_meaning.get()
            app.set_card_enabled(True);root.update()
            assert app.word_mask.winfo_ismapped() and app.meaning_mask.winfo_ismapped()
            app.mask_meaning.set(False);app.save_card_masks();root.update()
            assert app.word_mask.winfo_ismapped() and not app.meaning_mask.winfo_ismapped()
            app.reset_settings();root.update()
            assert not app.mask_english.get() and not app.mask_meaning.get()
            assert not app.word_mask.winfo_ismapped() and not app.meaning_mask.winfo_ismapped()
        finally:app.quit()
    print('Masking GUI passed: independent reveal, no display-count change, remask on rotation, '
          'theme/resize, repeated clicks, restart and settings reset')


if __name__=='__main__':run()
