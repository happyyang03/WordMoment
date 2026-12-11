"""Full two-column desktop workflow with temporary library files and database."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.app import App,Store,enable_dpi_awareness
from wordmoment.vocabulary import LibraryManager
ROOT=Path(__file__).resolve().parents[1]

def run():
    enable_dpi_awareness()
    with tempfile.TemporaryDirectory() as folder:
        folder=Path(folder);manager=LibraryManager(folder/'词库',ROOT/'src/wordmoment/data/v2')
        store=Store(folder/'progress.sqlite3');root=tk.Tk();app=App(root,store,manager)
        root.after_cancel(app.timer_id)
        try:
            root.update()
            assert len(app.available_libraries)==4
            assert all(lib.is_default for lib in app.available_libraries)
            assert app.add_word_button.disabled and app.import_button.disabled
            assert not app.add_library_menu['values'] and not app.bulk_library_menu['values']
            assert len(app.entries)==2
            assert app.tree['columns']==('select','word','meaning','source','state')
            assert not hasattr(app,'pos_label')
            app.set_card_enabled(True);root.update()
            assert app.card.winfo_viewable()
            assert app.meaning_label.get('1.0','end').strip()
            app.set_card_enabled(False);root.update();assert not app.card.winfo_viewable()
            app.set_card_enabled(True)
            app.new_library_button.invoke();root.update()
            app.new_library_dialog.name.set('两列自定义')
            app.new_library_dialog.create_button.invoke()
            lib=next(lib for lib in app.available_libraries if lib.name=='两列自定义')
            assert manager.read(lib)==[]
            for entry,value in zip(app.entries,('sample','n. 示例vt. 示范adj. 示例的')):entry.insert(0,value)
            app.add_one();root.update()
            assert manager.read(lib)==[('sample','n. 示例\nvt. 示范\nadj. 示例的')]
            assert not (lib.directory/'backups').exists()
            app.multi_select.set(True)
            app.search.set('sample');app.refresh_list();app.select_all_visible();root.update()
            assert '\nvt. 示范' in app.list_meaning.get('1.0','end')
            app.library_choice.set(lib.name);app.select_library();app.set_card_enabled(True);root.update()
            assert app.word_label.cget('text')=='sample'
            assert app.meaning_label.get('1.0','end').strip()=='n. 示例\nvt. 示范\nadj. 示例的'
            app.mark_current('priority');assert store.state('sample')[1]
            upload=folder/'words.csv';upload.write_text('english,meaning\nsample,adv. 最新\nother,n. 其他',encoding='utf-8')
            with patch('wordmoment.app.filedialog.askopenfilename',return_value=str(upload)):app.choose_import_file()
            root.update();assert app.report_dialog.report.updated==1
            before=lib.path.read_bytes();app.report_dialog.cancel_button.invoke();assert lib.path.read_bytes()==before
            with patch('wordmoment.app.filedialog.askopenfilename',return_value=str(upload)):app.choose_import_file()
            app.report_dialog.confirm_button.invoke();assert len(manager.read(lib))==2
            upload.write_text('sample,adv.,旧三列',encoding='utf-8')
            with patch('wordmoment.app.filedialog.askopenfilename',return_value=str(upload)):app.choose_import_file()
            root.update();assert app.report_dialog.confirm_button.disabled;app.report_dialog.cancel()
            app.search.set('');app.refresh_list();app.select_all_visible();app.delete_selected();root.update()
            assert app.delete_dialog.confirm_button.variant=='destructive';app.delete_dialog.cancel_button.invoke()
            assert len(manager.read(lib))==2
            app.delete_selected();app.delete_dialog.confirm_button.invoke();assert manager.read(lib)==[]
            system=manager.get('ielts');before=system.path.read_bytes()
            app.list_library_choice.set(system.name);app.select_list_library();root.update()
            app.tree.selection_set(app.tree.get_children()[0]);app.selection_changed()
            assert app.delete_button.disabled
            app.export_library_choice.set(system.name)
            destination=folder/'export.tsv'
            with patch('wordmoment.app.filedialog.asksaveasfilename',return_value=str(destination)):
                app.export_library()
            assert destination.exists() and system.path.read_bytes()==before
            assert Path(str(destination)+'.LICENSE.txt').exists()
            with patch('wordmoment.app.filedialog.asksaveasfilename',return_value=''), patch.object(manager,'export') as export:
                app.export_library()
                export.assert_not_called()
            for name in app.pages:
                app.nav_buttons[name].invoke();root.update();assert app.pages[name].winfo_viewable()
            print('V2 GUI passed: four default libraries, two-field entry, POS lines, preview/pause, upload review/cancel/reject, marking, multi-delete, readonly defaults/export and navigation')
        finally:app.quit()

if __name__=='__main__':run()
