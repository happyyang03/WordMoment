"""词刻 (WordMoment) — MIT licensed, Python standard library only."""
import csv
import ctypes
import io
import logging
import os
from pathlib import Path
import random
import sqlite3
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from . import config
from .views import build_ui
from .ui import load_custom_themes, set_theme
from .vocabulary import LibraryManager
from .repositories import ProgressRepository as _ProgressRepository
from .services import MaintenanceService
from .logging_setup import configure_logging
from .concurrency import SingleInstance
from .controllers.cards import CardActions
from .controllers.word_list import WordListActions
from .controllers.libraries import LibraryActions
from .controllers.settings import SettingsActions
from .controllers.history import HistoryActions

APP_NAME, APP_ID = config.APP_NAME, config.APP_ID
ROOT = Path(__file__).resolve().parent


def default_card_config(root):
    return config.default_card_config(root)

def enable_dpi_awareness():
    if sys.platform == 'win32':
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def data_dir():
    return config.resolve_data_dir(sys.platform, lambda: Path.home(), os.environ)


def library_dir():
    return config.resolve_library_dir(ROOT.parents[1], os.environ, data_dir())


def parse_words(text, delimiter=None):
    from .vocabulary import ImportReport, clean_rows
    if not text.strip():raise ValueError('词库为空。')
    report=ImportReport('','上传词库')
    reader=csv.reader(io.StringIO(text.lstrip('\ufeff')),delimiter=delimiter or ('\t' if '\t' in text.splitlines()[0] else ','),strict=True)
    try:clean_rows(((reader.line_num,row) for row in reader),report,latest=True)
    except csv.Error as exc:raise ValueError(str(exc)) from exc
    if not report.ok:raise ValueError(report.text())
    return report.rows


class Store(_ProgressRepository):
    """应用使用的记录仓储。"""

    def __init__(self, path):
        super().__init__(path, rng=random)


class App(CardActions, WordListActions, LibraryActions, SettingsActions, HistoryActions):
    def __init__(self, root, store, libraries=None):
        self.root, self.store = root, store
        self.libraries = libraries or LibraryManager(library_dir(), ROOT / 'data' / 'v2')
        self.maintenance = MaintenanceService(store)
        self.next_maintenance = time.monotonic() + config.MAINTENANCE_INTERVAL
        self._run_maintenance('启动维护')
        library_warnings = self.libraries.synchronize(store)
        self.available_libraries = self.libraries.libraries()
        if not self.available_libraries:
            raise ValueError('没有可识别的词库。请检查词库目录及 meta.json，原文件不会被改写。')
        self.active_library = store.get('active_library', self.libraries.default_id)
        if self.active_library not in {lib.id for lib in self.available_libraries}:
            self.active_library = self.available_libraries[0].id
        self.list_library = self.active_library
        self.pending_import = None
        self.dialogs = []
        self.card_enabled = bool(store.get('card_enabled',False))
        self.card = None
        self.mask_english = tk.BooleanVar(master=root, value=bool(store.get('mask_english', False)))
        self.mask_meaning = tk.BooleanVar(master=root, value=bool(store.get('mask_meaning', False)))
        self._card_revealed = set()
        self.last_id = None
        self.next_at = 0
        root.title(f'{APP_NAME} · 学习首页')
        scale = max(1, float(root.tk.call('tk', 'scaling')) / (96/72))
        root.geometry(f'{min(int(1120*scale),root.winfo_screenwidth()-60)}x{min(int(780*scale),root.winfo_screenheight()-100)}')
        root.minsize(min(int(980*scale),root.winfo_screenwidth()-60), min(int(640*scale),root.winfo_screenheight()-100))
        root.protocol('WM_DELETE_WINDOW', self.close_window)
        defaults = default_card_config(root)
        self.config = {key: int(store.get(key, value)) for key, value in defaults.items()}
        root.ui_font_size=max(8,min(14,self.config['ui_font_size']))
        root.reduce_motion=bool(store.get('reduce_motion',False))
        self.config['ui_font_size']=root.ui_font_size
        self.period = self.config['interval']
        load_custom_themes(store.get('custom_themes',[]))
        self.theme_id=set_theme(store.get('theme','black'))
        self.list_rows={}
        self.painted_selection=set()
        build_ui(self, data_dir())
        self.refresh()
        if library_warnings:
            self.notify('部分词库未加载：' + '；'.join(library_warnings)[:180])
        self.timer_id = root.after(config.CARD_TICK_MS, self.tick)
        self.tray = None
        self._quitting = False
        if sys.platform == 'win32':
            try:
                from .tray import WindowsTray
                self.tray = WindowsTray(root, ROOT / 'assets/icon-tray.ico', self.restore_window, self.quit)
            except OSError:
                logging.getLogger(__name__).exception('托盘初始化失败，将保留任务栏入口')
        root.bind('<Destroy>', self._destroy_tray, add='+')

    def _run_maintenance(self, label):
        try:
            self.maintenance.run_periodic()
        except (OSError, ValueError, sqlite3.Error) as exc:
            logging.getLogger(__name__).warning('%s失败：%s', label, exc)


    def refresh(self, update_list=True):
        a, b, c, d = self.store.stats()
        rows = self.store.annotated(self.active_library)
        self.library_size=len(rows)
        self.can_display=any(not word[3] for word in rows)
        mastered = len({w[1].casefold() for w in rows if w[3]})
        priority = len({w[1].casefold() for w in rows if w[4]})
        for var, value in zip(self.metrics, (a, c, mastered, priority)):
            var.set(str(value))
        self.statistics.set(f'今日接触 {b} 个不同词条  ·  累计接触 {d} 个  ·  当前词库 {len(rows)} 条')
        self.count.set(f'当前展示：{self.current_library_name()} · {len(rows)} 条词汇')
        self.rhythm.set(f'每 {self.period} 秒自动换词\n也可以随时点击“下一词”')
        if update_list:
            self.refresh_list()
        self.update_display_controls()


    def notify(self, text):
        self.feedback.show(text)


    def close_window(self):
        if sys.platform != 'win32':
            self.quit()
        elif self.tray is not None and not self.tray.closed:
            self.root.withdraw()
        else:
            self.root.iconify()

    def restore_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _destroy_tray(self, event):
        if event.widget is self.root and self.tray is not None:
            self.tray.close()

    def quit(self):
        if self._quitting:
            return
        self._quitting = True
        if self.tray is not None:
            self.tray.close()
        self.root.after_cancel(self.timer_id)
        self.store.db.close()
        self.root.destroy()


def main():
    instance = store = root = None
    try:
        folder = data_dir()
        folder.mkdir(parents=True, exist_ok=True)
        configure_logging(folder)
        instance = SingleInstance(folder)
        if not instance.acquire():
            messagebox.showerror(APP_NAME, '词刻已在运行，请勿重复启动。')
            return
        store = Store(folder / 'words.sqlite3')
        enable_dpi_awareness()
        root = tk.Tk()
        App(root, store)
        root.mainloop()
    except (OSError, ValueError, sqlite3.Error, tk.TclError) as exc:
        logging.getLogger(__name__).exception('启动或运行失败')
        try:
            messagebox.showerror('词库启动失败', str(exc))
        except tk.TclError:
            logging.getLogger(__name__).error('无法显示错误窗口')
    finally:
        try:
            try:
                if store is not None:
                    store.close()
            finally:
                if root is not None:
                    try:
                        root.destroy()
                    except tk.TclError:
                        pass  # 正常退出时窗口可能已经被 App.quit 销毁。
        finally:
            if instance is not None:
                instance.release()


if __name__ == '__main__':
    main()
