"""Empty-library, import and scoped deletion UI checks with temporary data."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from wordmoment.app import App,Store,enable_dpi_awareness
from wordmoment.vocabulary import LibraryManager,tsv_bytes
enable_dpi_awareness()

with tempfile.TemporaryDirectory() as folder:
    folder=Path(folder)
    seed=folder/'seed.tsv'
    seed.write_bytes(tsv_bytes([('hello','int.','你好'),('quiet','adj.','安静')]))
    manager=LibraryManager(folder/'词库',seed)
    store=Store(folder/'progress.sqlite3')
    root=tk.Tk()
    app=App(root,store,manager)
    root.after_cancel(app.timer_id)
    try:
        root.update()
        assert app.list_library==app.active_library=='default'
        default_before=manager.get('default').path.read_bytes()
        app.new_library_button.invoke()
        wizard=app.new_library_dialog
        root.update()
        wizard.create_button.invoke()
        assert wizard.error.get()
        wizard.name.set('我的空白词库')
        with patch('wordmoment.app.filedialog.askopenfilename') as chooser:
            wizard.create_button.invoke()
            chooser.assert_not_called()
        assert not app.dialogs
        lib=next(lib for lib in manager.libraries() if lib.name=='我的空白词库')
        assert manager.read(lib)==[]
        assert app.active_library=='default'
        assert app.list_library==lib.id
        assert app.bulk_library_choice.get()==lib.name
        assert not app.tree.get_children()
        for entry,value in zip(app.entries,('journey','n.','旅程')):entry.insert(0,value)
        app.add_one()
        assert len(manager.read(lib))==1
        source=folder/'words.csv'
        source.write_text('journey,v.,旅行\nhello,int.,你好\ncalm,adj.,平静',encoding='utf-8')
        with patch('wordmoment.app.filedialog.askopenfilename',return_value=str(source)):
            app.import_button.invoke()
        root.update()
        assert app.report_dialog.report.updated==1
        app.report_dialog.confirm_button.invoke()
        assert len(manager.read(lib))==3
        assert not (lib.directory/'backups').exists()
        assert manager.get('default').path.read_bytes()==default_before
        app.tabs.select(app.pages['单词列表'])
        app.search.set('journey')
        app.refresh_list()
        app.select_all_visible()
        root.update()
        assert len(app.tree.selection())==1
        assert app.delete_button.variant=='destructive'
        before=lib.path.read_bytes()
        app.delete_button.invoke()
        root.update()
        assert app.delete_dialog.confirm_button.variant=='destructive'
        assert lib.path.read_bytes()==before
        app.delete_dialog.cancel_button.invoke()
        assert lib.path.read_bytes()==before
        app.delete_button.invoke()
        app.delete_dialog.confirm_button.invoke()
        assert [row[0] for row in manager.read(lib)]==['hello','calm']
        app.search.set('')
        app.refresh_list()
        app.select_all_visible()
        root.update()
        assert len(app.tree.selection())==2
        app.delete_button.invoke()
        app.delete_dialog.confirm_button.invoke()
        assert manager.read(lib)==[]
        assert not app.tree.get_children()
        assert app.delete_button.disabled
        # Browsing another library must not change the playback choice.
        app.list_library_choice.set('默认词库')
        app.select_list_library()
        assert app.list_library=='default'
        assert len(app.tree.get_children())==2
        app.library_choice.set(lib.name)
        app.select_library()
        assert app.active_library==app.list_library==lib.id
        app.list_library_choice.set('默认词库')
        app.select_list_library()
        assert app.active_library==lib.id
        assert app.list_library=='default'
        app.select_all_visible()
        app.delete_selected()
        app.delete_dialog.confirm_button.invoke()
        assert manager.read(manager.get('default'))==[]
        assert (manager.default/'backups/original.tsv').read_bytes()==default_before
        with patch('wordmoment.app.messagebox.askyesno',return_value=True):app.reset_default_library()
        assert manager.get('default').path.read_bytes()==default_before
        assert manager.read(lib)==[]
        assert not hasattr(app,'restore_menu')
        print('Library UI passed: empty creation, single/bulk order, auto review, independent list, cancel, red single/multi-delete, default-only backup and restore')
    finally:app.quit()
