"""Browsing history file dialogs and confirmation."""
import sqlite3
from tkinter import filedialog, messagebox
from ..history import export_history, read_history, import_history, clear_history


class HistoryActions:
    def export_history(self):
        path = filedialog.asksaveasfilename(parent=self.root, title='导出浏览数据',
            initialfile='词刻浏览记录.json', defaultextension='.json', filetypes=[('浏览记录', '*.json')])
        if not path:
            return
        try:
            count = export_history(self.store, path)
            self.notify(f'已导出 {count} 条浏览记录。')
        except (OSError, ValueError, sqlite3.Error) as exc:
            messagebox.showerror('导出失败', str(exc), parent=self.root)

    def import_history(self):
        path = filedialog.askopenfilename(parent=self.root, title='导入浏览数据',
                                         filetypes=[('浏览记录', '*.json')])
        if not path:
            return
        try:
            data = read_history(path)
            if not messagebox.askyesno('导入浏览数据',
                    f'文件包含 {len(data)} 条浏览记录。合并到现有记录并跳过重复记录？\n词库、标记和设置保持不变。', parent=self.root):
                return
            count = import_history(self.store, data)
            self.refresh()
            self.notify(f'已导入 {count} 条新浏览记录。')
        except (OSError, ValueError, sqlite3.Error) as exc:
            messagebox.showerror('导入失败', str(exc), parent=self.root)

    def clear_history(self):
        if not messagebox.askyesno('清除浏览记录',
                '确定清除全部浏览记录？展示次数和统计将归零。\n词库、标熟、重点和设置会保留。此操作无法撤销，建议先导出浏览数据。',
                parent=self.root):
            return
        try:
            count = clear_history(self.store)
            self.refresh()
            self.notify(f'已清除 {count} 条浏览记录。')
        except (OSError, sqlite3.Error) as exc:
            messagebox.showerror('清除失败', str(exc), parent=self.root)
