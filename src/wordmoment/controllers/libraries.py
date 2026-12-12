"""LibraryActions：应用对应操作，由 App 提供共享状态。"""
import hashlib
import sqlite3
from tkinter import filedialog, messagebox
from ..import_dialogs import NewLibraryDialog, ImportDialog, DeleteDialog


class LibraryActions:
    def current_library_name(self):
        return next((lib.name for lib in self.available_libraries if lib.id == self.active_library), '')

    def update_library_options(self):
        self.available_libraries = self.libraries.libraries()
        names = [lib.name for lib in self.available_libraries]
        personal = [lib.name for lib in self.available_libraries if not lib.is_default]
        self.library_menu.configure(values=names)
        self.add_library_menu.configure(values=personal)
        self.bulk_library_menu.configure(values=personal)
        self.list_library_menu.configure(values=['全部词库', *names])
        self.export_library_menu.configure(values=names)
        if self.export_library_choice.get() not in names:
            self.export_library_choice.set(self.current_library_name())
        self.add_word_button.configure(state='normal' if personal else 'disabled')
        self.import_button.configure(state='normal' if personal else 'disabled')
        self.library_choice.set(self.current_library_name())
        for variable in (self.add_library_choice,self.bulk_library_choice):
            if variable.get() not in personal:
                variable.set(personal[0] if personal else '')
        if self.list_library is not None and self.list_library not in {lib.id for lib in self.available_libraries}:
            self.list_library = self.active_library
        self.list_library_choice.set('全部词库' if self.list_library is None else next((lib.name for lib in self.available_libraries if lib.id==self.list_library),''))

    def create_empty_library(self, name):
        try:
            library = self.libraries.create_empty(name)
            self.store.sync_library(library.id,[])
            self.list_library = library.id
            self.update_library_options()
            self.add_library_choice.set(library.name)
            self.bulk_library_choice.set(library.name)
            self.search.set('')
            self.filter.set('全部')
            self.refresh()
            self.notify(f'已创建空白词库“{library.name}”，可单个添加或批量导入。')
            return True
        except (OSError,ValueError,sqlite3.Error) as exc:
            messagebox.showerror('无法新建',str(exc))
            return False

    def select_list_library(self, event=None):
        if self.list_library_choice.get() == '全部词库':
            try:
                issues = self.libraries.synchronize(self.store)
                self.list_library = None
                self.update_library_options()
                self.tree.selection_remove(self.tree.selection())
                self.refresh_list()
                if issues:
                    self.notify('部分词库未加载：' + '；'.join(issues)[:180])
            except (OSError, ValueError, sqlite3.Error) as exc:
                messagebox.showerror('无法读取词库', str(exc))
            return
        library = next((lib for lib in self.available_libraries if lib.name==self.list_library_choice.get()),None)
        if library is None:
            return
        try:
            self.store.sync_library(library.id,self.libraries.read(library))
            self.list_library = library.id
            self.tree.selection_remove(self.tree.selection())
            self.refresh_list()
        except (OSError,ValueError,sqlite3.Error) as exc:
            messagebox.showerror('无法读取词库',str(exc))

    def delete_selected(self, event=None):
        if self.list_library is None:
            self.notify('请先选择具体的个人词库，再删除词条。')
            return 'break'
        selected=set(self.tree.selection())
        if not selected:
            return
        try:
            library=self.libraries.editable(self.list_library)
            rows=[tuple(word[1:3]) for word in self.store.words(library.id) if str(word[0]) in selected]
            if not rows:
                return
            fingerprint=hashlib.sha256(library.path.read_bytes()).hexdigest()
            current=self.libraries.read(library)
            from ..vocabulary import key
            if not {key(row) for row in rows} <= {key(row) for row in current}:
                raise ValueError('选中的单词已变化，请重新读取词库。')
            self.delete_dialog=DeleteDialog(self,library,rows,fingerprint)
        except (OSError,ValueError) as exc:
            messagebox.showerror('无法删除',str(exc))
        return 'break'

    def delete_confirmed(self, library, rows, fingerprint):
        try:
            count,_=self.libraries.delete_words(library.id,rows,fingerprint)
            self.store.sync_library(library.id,self.libraries.read(library))
            if library.id==self.active_library:
                self.hide()
                self.last_id,self.next_at=None,0
            self.refresh()
            self.notify(f'已从“{library.name}”删除 {count} 个词条，其他词库和使用记录保留。')
        except (OSError,ValueError,sqlite3.Error) as exc:
            messagebox.showerror('删除未完成',str(exc))

    def select_library(self, event=None):
        name = self.library_choice.get()
        lib = next((lib for lib in self.available_libraries if lib.name == name), None)
        if lib is None:
            return
        try:
            self.store.sync_library(lib.id, self.libraries.read(lib))
            self.active_library = lib.id
            self.store.set('active_library', lib.id)
            if not lib.is_default:
                self.add_library_choice.set(lib.name)
                self.bulk_library_choice.set(lib.name)
            self.list_library = lib.id
            self.list_library_choice.set(lib.name)
            self.last_id = None
            self.hide()
            self.next_at = 0
            self.refresh()
            self.notify(f'已切换至“{lib.name}”，之后只展示此词库中的单词。')
        except (OSError, ValueError) as exc:
            self.library_choice.set(self.current_library_name())
            messagebox.showerror('词库读取失败', str(exc))

    def reload_libraries(self):
        try:
            issues = self.libraries.synchronize(self.store)
            self.update_library_options()
            if not self.available_libraries:
                raise ValueError('词库目录中没有可识别的词库，请恢复词库目录或默认词库。')
            if self.active_library not in {lib.id for lib in self.available_libraries}:
                self.active_library = self.available_libraries[0].id
                self.store.set('active_library', self.active_library)
                self.update_library_options()
            self.hide()
            self.last_id, self.next_at = None, 0
            self.refresh()
            if issues:
                messagebox.showwarning('部分词库未加载', '\n'.join(issues))
            else:
                self.notify('词库已重新读取，原文件未被改写。')
        except (OSError, ValueError) as exc:
            messagebox.showerror('读取失败', str(exc))

    def add_one(self):
        try:
            name = self.add_library_choice.get()
            lib = next((lib for lib in self.available_libraries if lib.name == name), None)
            if lib is None:
                raise ValueError('请先选择添加到哪个词库。')
            values = [entry.get() for entry in self.entries]
            count, backup = self.libraries.add_word(lib.id, values)
            self.store.sync_library(lib.id, self.libraries.read(lib))
            if self.add_priority.get():
                for word in self.store.words(lib.id):
                    if word[1].casefold() == values[0].strip().casefold():
                        self.store.mark(word[0], 'priority', 1)
            if lib.id == self.active_library:
                self.hide()
                self.last_id,self.next_at = None,0
            self.refresh()
            message = f'已保存到“{name}”。' if count else '内容一致，无需修改。'
            if backup:
                message += ' 修改前的版本已自动备份。'
            self.notify(message)
        except (OSError, ValueError, sqlite3.Error) as exc:
            messagebox.showerror('添加失败', str(exc))

    def new_library(self):
        self.new_library_dialog = NewLibraryDialog(self)

    def choose_import_file(self):
        target = next((lib for lib in self.available_libraries if lib.name == self.bulk_library_choice.get()),None)
        if target is None:
            messagebox.showerror('请选择词库','先选择要补充的词库。')
            return
        path=filedialog.askopenfilename(parent=self.root,filetypes=[('两列词库','*.csv *.tsv')])
        if not path:
            return
        try:
            report=self.libraries.inspect(path,mode='existing',target_id=target.id)
            self.pending_import=report
            self.report_dialog=ImportDialog(self,report)
        except (OSError,ValueError) as exc:
            messagebox.showerror('无法导入',str(exc))

    def commit_import_report(self, report):
        try:
            lib = self.libraries.commit(report,confirmed=True)
            self.store.sync_library(lib.id,self.libraries.read(lib))
            self.update_library_options()
            self.pending_import = None
            self.hide()
            self.last_id,self.next_at = None,0
            self.refresh()
            self.notify(f'已导入“{lib.name}”：新增 {report.added} 个，更新 {report.updated} 个。')
            return True
        except (OSError,ValueError,sqlite3.Error) as exc:
            self.pending_import = None
            messagebox.showerror('未完成导入',str(exc)+'\n如文件已保存，可点击“重新读取”恢复显示。')
            return False

    def export_library(self):
        try:
            library = next((lib for lib in self.available_libraries
                            if lib.name == self.export_library_choice.get()), None)
            if library is None:
                raise ValueError('请选择要导出的词库。')
            destination = filedialog.asksaveasfilename(parent=self.root,
                title='导出词库',initialfile=library.name+'.tsv',defaultextension='.tsv',
                filetypes=[('TSV 词库','*.tsv'),('CSV 词库','*.csv')])
            if not destination:
                return
            count = self.libraries.export(library.id, destination)
            self.notify(f'已导出“{library.name}”：{count} 个词条。')
        except (OSError, ValueError) as exc:
            messagebox.showerror('导出失败', str(exc))
