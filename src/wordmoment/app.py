"""词刻 (WordMoment) — MIT licensed, Python standard library only."""
import csv
import hashlib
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
from tkinter import filedialog, messagebox, ttk
from . import config
from .views import build_ui, build_floating
from .ui import FONT, apply_ui_font_size, COLORS, THEMES, ThemeSwatch, set_theme, repaint_theme, load_custom_themes, normalize_color, finish_animations
from .vocabulary import LibraryManager
from .repositories import ProgressRepository as _ProgressRepository
from .services import MaintenanceService
from .logging_setup import configure_logging
from .concurrency import SingleInstance
from .geometry import desktop_bounds, fit_card
from .import_dialogs import NewLibraryDialog, ImportDialog, DeleteDialog

APP_NAME, APP_ID = config.APP_NAME, config.APP_ID
ROOT = Path(__file__).resolve().parent


def default_card_config(root):
    return {'ui_font_size':10,'word_font_size':36,'meaning_font_size':14,
            'interval':120,'opacity':92,'width':420,'height':300,
            'x':max(0,root.winfo_screenwidth()-450),'y':max(0,root.winfo_screenheight()-380)}


def enable_dpi_awareness():
    if sys.platform == 'win32':
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def data_dir():
    # 兼容包装：显式传入 app 模块的 sys/Path，保证既有 patch 路径有效。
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
    """兼容层：保持 wordmoment.app.Store 的既有导入路径与随机源。"""

    def __init__(self, path):
        super().__init__(path, rng=random)


class App:
    def __init__(self, root, store, libraries=None):
        self.root, self.store = root, store
        self.libraries = libraries or LibraryManager(library_dir(), ROOT / 'data' / 'v2')
        self.maintenance = MaintenanceService(store, self.libraries)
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
        root.protocol('WM_DELETE_WINDOW', self.quit)
        # Preserve saved values and the existing one-time rotation upgrade.
        if not store.get('rotation_v2', False):
            store.set('interval', 120)
            store.set('rotation_v2', True)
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

    def _run_maintenance(self, label):
        try:
            self.maintenance.run_periodic()
        except (OSError, ValueError, sqlite3.Error) as exc:
            logging.getLogger(__name__).warning('%s失败：%s', label, exc)

    def refresh_list(self):
        query = self.search.get().strip().casefold()
        mode = self.filter.get()
        rows = [w for w in self.store.annotated(self.list_library, listed_only=True)
                if (not query or query in (w[1] + ' ' + w[2]).casefold())
                and (mode != '已标熟' or w[3])
                and (mode != '重点关注' or w[4])
                and (mode != '待展示' or not w[3])]
        query_context = (self.list_library, query, mode)
        if query_context != getattr(self, '_list_query_context', None):
            self.list_page = 0
        self._list_query_context = query_context
        total = len(rows)
        paged = self.list_library is None
        pages = max(1, (total + 249) // 250) if paged else 1
        self.list_page = max(0, min(getattr(self, 'list_page', 0), pages - 1))
        if paged:
            rows = rows[self.list_page*250:(self.list_page+1)*250]
        self.page_label.set(f'第 {self.list_page+1} / {pages} 页' if paged else '')
        self.previous_page.configure(state='normal' if paged and self.list_page else 'disabled')
        self.next_page.configure(state='normal' if paged and self.list_page+1 < pages else 'disabled')
        self.select_all_button.configure(text='全选当前页' if paged else '全选当前结果')
        sources = self.store.word_sources()
        self.list_sources = {str(w[0]): '、'.join(
            lib.name for lib in self.available_libraries if lib.id in sources.get(w[0], []))
            for w in rows}
        context = (*query_context, self.list_page)
        signature = (context, rows, [self.list_sources.get(str(w[0]), '') for w in rows])
        if signature == getattr(self, '_list_signature', None):
            return
        same_context = context == getattr(self, '_list_context', None)
        scroll = self.tree.yview()
        focused = self.tree.focus()
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        visible = 0
        self.list_rows={}
        self.painted_selection=set()
        if hasattr(self,'word_selection'):self.word_selection.clear_hover()
        for w in rows:
            state = ('已标熟' if w[3] else '待展示') + (' · 重点' if w[4] else '')
            index = visible
            visible += 1
            self.tree.insert('', 'end', iid=str(w[0]), values=('☐',w[1],w[2].splitlines()[0]+(' …' if '\n' in w[2] else ''),self.list_sources.get(str(w[0]), ''),state), tags=('alternate',) if index % 2 else ())
            self.list_rows[str(w[0])]=w
        retained = [item for item in selected if self.tree.exists(item)]
        if retained:
            self.tree.selection_set(retained)
        if same_context:
            if focused and self.tree.exists(focused):
                self.tree.focus(focused)
            if scroll:
                self.tree.yview_moveto(scroll[0])
        else:
            self.tree.yview_moveto(0)
        self._list_signature, self._list_context = signature, context
        self.list_summary.set((f'共 {total} 条 · 当前页 {visible} 条 · 搜索范围为全部词库' if paged else f'当前结果 {visible} 条 · 点击单词查看详情；开启多选模式可批量选择') if visible else '没有找到单词，可以调整搜索条件或添加词汇。')
        self.selection_changed()

    def turn_list_page(self, step):
        self.list_page = getattr(self, 'list_page', 0) + step
        self.tree.selection_remove(self.tree.selection())
        self.refresh_list()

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

    def change_theme(self, name):
        previous=dict(COLORS)
        self.theme_id=set_theme(name)
        self.store.set('theme',self.theme_id)
        repaint_theme(self.root,previous)
        self.tree.tag_configure('alternate',background=COLORS['subtle'])
        self.tree.tag_configure('hover',background=COLORS['secondary'])
        self.selection_changed()
        if hasattr(self,'edit_theme_button'):
            self.edit_theme_button.configure(state='normal' if self.theme_id.startswith('custom_') else 'disabled')
        self.notify('主题已应用并保存。')

    def render_theme_choices(self):
        for child in self.theme_grid.winfo_children():child.destroy()
        self.theme_buttons={}
        for index,name in enumerate(THEMES):
            swatch=ThemeSwatch(self.theme_grid,name,lambda key=name:self.change_theme(key))
            swatch.grid(row=index//3,column=index%3,sticky='ew',padx=(0,8),pady=(0,8))
            self.theme_grid.columnconfigure(index%3,weight=1,uniform='themes')
            self.theme_buttons[name]=swatch

    def customize_theme(self,theme_id=None):
        from .theme_dialog import ThemeDialog
        self.theme_dialog=ThemeDialog(self,theme_id)

    def edit_custom_theme(self):
        if self.theme_id.startswith('custom_'):self.customize_theme(self.theme_id)

    def save_custom_theme(self,name,color,theme_id=None):
        import uuid
        name=name.strip();color=normalize_color(color)
        if not 1<=len(name)<=16:raise ValueError('主题名称请输入 1–16 个字。')
        if any(key!=theme_id and value[0].casefold()==name.casefold() for key,value in THEMES.items()):
            raise ValueError('这个主题名称已存在，请换一个名称。')
        if theme_id is not None and theme_id not in THEMES:raise ValueError('主题已不存在，请重新打开。')
        if theme_id is not None and not theme_id.startswith('custom_'):raise ValueError('内置主题不能修改。')
        if theme_id is None and len(THEMES)>=56:raise ValueError('最多可保存 50 个自定义主题。')
        theme_id=theme_id or 'custom_'+uuid.uuid4().hex
        THEMES[theme_id]=(name,color)
        self.store.set('custom_themes',[{'id':key,'name':value[0],'color':value[1]} for key,value in THEMES.items() if key.startswith('custom_')])
        self.render_theme_choices()
        self.change_theme(theme_id)
        return theme_id

    def clear_selection(self):
        self.word_selection.clear()

    def notify(self, text):
        self.feedback.show(text)

    def set_reduce_motion(self):
        self.root.reduce_motion=bool(self.reduce_motion.get())
        self.store.set('reduce_motion',self.root.reduce_motion)
        if self.root.reduce_motion:
            finish_animations(self.root)
        self.notify('已减少动态效果。' if self.root.reduce_motion else '已开启轻量动态效果。')

    def save_card_masks(self):
        self.store.set_many({'mask_english':self.mask_english.get(),
                             'mask_meaning':self.mask_meaning.get()})
        self._card_revealed.clear()
        self.update_card_masks()
        self.notify('卡片遮盖设置已保存，点击遮盖区域可显示内容。')

    def update_card_masks(self):
        if self.card is None:
            return
        for part, variable, widget in (
                ('english',self.mask_english,self.word_mask),
                ('meaning',self.mask_meaning,self.meaning_mask)):
            if variable.get() and part not in self._card_revealed:
                widget.place(x=0,y=0,relwidth=1,relheight=1,bordermode='outside')
                widget.lift()
            else:
                widget.place_forget()

    def reveal_card_part(self, part):
        self._card_revealed.add(part)
        self.update_card_masks()
        return 'break'

    def save(self):
        try:
            values = {k: int(v.get()) for k,v in self.fields.items()}
            bounds = {'ui_font_size':(8,14),'word_font_size':(18,56),'meaning_font_size':(12,28),'interval': (3,3600), 'opacity': (30,100),
                      'width': (360,10000), 'height': (240,10000), 'x': (-100000,100000), 'y': (-100000,100000)}
            if any(not bounds[k][0] <= v <= bounds[k][1] for k,v in values.items()):
                raise ValueError()
        except ValueError:
            messagebox.showerror('设置无效', '请输入范围内的整数，副屏位置可使用负坐标。')
            return
        self.config = values
        self.clamp_geometry()
        for k,v in self.config.items():
            self.store.set(k,v)
            self.fields[k].set(str(v))
        apply_ui_font_size(self.root,values['ui_font_size'])
        self.period = values['interval']
        self.next_at = time.monotonic() + self.period
        self.apply_geometry()
        self.rhythm.set(f'每 {self.period} 秒自动换词\n也可以随时点击“下一词”')
        self.notify('设置已保存。')

    def reset_settings(self):
        self.config=default_card_config(self.root)
        self.clamp_geometry()
        self.store.set_many({**self.config,'theme':'black','reduce_motion':False,
                             'mask_english':False,'mask_meaning':False})
        self.mask_english.set(False)
        self.mask_meaning.set(False)
        self._card_revealed.clear()
        self.update_card_masks()
        self.root.reduce_motion=False
        self.reduce_motion.set(False)
        for key,value in self.config.items():self.fields[key].set(str(value))
        apply_ui_font_size(self.root,self.config['ui_font_size'])
        self.period=self.config['interval']
        self.next_at=time.monotonic()+self.period
        self.change_theme('black')
        self.apply_geometry()
        self.rhythm.set(f'每 {self.period} 秒自动换词\n也可以随时点击“下一词”')
        self.notify('已恢复默认主题和参数，词库与学习记录保留。')

    def clamp_geometry(self):
        fit_card(self.config, desktop_bounds(self.root))

    def apply_geometry(self):
        self.clamp_geometry()
        if self.card:
            c = self.config
            self.card.geometry(f"{c['width']}x{c['height']}+{c['x']}+{c['y']}")
            self.card.attributes('-alpha', c['opacity']/100)
            self.word_label.configure(wraplength=c['width']-40,font=(FONT,-c['word_font_size'],'bold'))
            self.meaning_label.configure(font=(FONT,-c['meaning_font_size']))

    def drag_start(self, event):
        self.drag = (event.x_root, event.y_root, self.config['x'], self.config['y'])

    def drag_move(self, event):
        x,y,cx,cy = self.drag
        self.config['x'], self.config['y'] = cx+event.x_root-x, cy+event.y_root-y
        self.apply_geometry()

    def drag_end(self, event):
        self.save_card_geometry()

    def save_card_geometry(self):
        values = {key: self.config[key] for key in ('x','y','width','height')}
        self.store.set_many(values)
        for key, value in values.items():
            self.fields[key].set(str(value))

    def reset_card_geometry(self):
        defaults = default_card_config(self.root)
        self.config.update({key: defaults[key] for key in ('x','y','width','height')})
        self.apply_geometry()
        self.save_card_geometry()
        self.notify('卡片位置与大小已复位。')

    def resize_start(self, event, direction):
        self._resize = (direction, event.x_root, event.y_root, dict(self.config))
        self._resize_grip = event.widget
        event.widget.grab_set()
        return 'break'

    def resize_move(self, event):
        direction, x, y, original = self._resize
        dx, dy = event.x_root-x, event.y_root-y
        if 'e' in direction or 'w' in direction:
            width = max(360, min(10000, original['width'] + (dx if 'e' in direction else -dx)))
            self.config['width'] = width
            self.config['x'] = original['x'] + original['width'] - width if 'w' in direction else original['x']
        if 's' in direction or 'n' in direction:
            height = max(240, min(10000, original['height'] + (dy if 's' in direction else -dy)))
            self.config['height'] = height
            self.config['y'] = original['y'] + original['height'] - height if 'n' in direction else original['y']
        self.apply_geometry()
        return 'break'

    def resize_end(self, event):
        self._resize_grip.grab_release()
        self.save_card_geometry()
        return 'break'

    def mark_selected(self, field, value):
        selected = self.tree.selection()
        if selected:
            self.mark_word(int(selected[0]), field, value)

    def mark_word(self, word_id, field, value):
        self.store.mark(word_id, field, value)
        if self.last_id and self.store.state(self.store.db.execute('SELECT english FROM words WHERE id=?', (self.last_id,)).fetchone()[0])[0]:
            self.show_word()
        elif self.card and word_id == self.last_id:
            self.priority_button.configure(text='取消重点' if value else '重点关注')
        self.refresh()
        self.notify(('已标熟。' if value else '已撤销标熟。') if field=='mastered'
                    else ('已加入重点关注。' if value else '已取消重点关注。'))

    def mark_current(self, field):
        if self.last_id:
            english = self.store.db.execute('SELECT english FROM words WHERE id=?', (self.last_id,)).fetchone()[0]
            value = 1 if field == 'mastered' else not self.store.state(english)[1]
            self.mark_word(self.last_id, field, value)

    def update_display_controls(self):
        self.display_enabled.set(self.card_enabled)
        for toggle in (self.header_toggle,self.settings_toggle):
            toggle.configure(text='隐藏卡片' if self.card_enabled else '显示卡片')
        if not self.card_enabled:
            self.status.set('卡片已关闭，打开“展示单词卡片”即可开始。')
        elif not self.can_display:
            self.status.set('词库为空，请先添加单词。' if not self.library_size else '当前词库已全部标熟，可换一本词库或撤销标熟。')
        elif self.card and self.card.winfo_viewable():
            self.status.set('卡片展示中 · 自动轮换，也可手动切换下一词。')
        else:
            self.status.set('卡片已开启，正在准备展示…')

    def set_card_enabled(self,enabled):
        self.card_enabled=bool(enabled)
        self.store.set('card_enabled',self.card_enabled)
        self.update_display_controls()
        if self.card_enabled:
            self.show_word()
        else:
            self.hide()
        self.notify('已开启单词卡片。' if self.card_enabled else '已关闭单词卡片。')

    def toggle_card(self):
        self.set_card_enabled(not self.card_enabled)

    def next_word(self):
        if self.card_enabled:self.show_word()

    def background(self):
        self.root.iconify()

    def hide(self):
        if self.card:
            self.card.withdraw()

    def close_card(self):
        self.set_card_enabled(False)

    def show_word(self):
        if not self.card_enabled or self.dialogs:
            return
        word = self.store.choose(self.last_id, self.active_library)
        if word is None:
            self.hide()
            self.status.set('没有待展示单词，可在列表撤销标熟或导入新词。')
            self.next_at = time.monotonic() + self.period
            return
        if self.card is None:
            self.card = tk.Toplevel(self.root, takefocus=False)
            self.card.withdraw()
            self.card.overrideredirect(True)
            self.card.attributes('-topmost', True)
            if sys.platform == 'win32':
                self.card.attributes('-toolwindow', True)
            build_floating(self)
        self.word_label.configure(text=word[1])
        self.meaning_label.configure(state='normal')
        self.meaning_label.delete('1.0', 'end')
        self.meaning_label.insert('1.0', word[2])
        self.meaning_label.configure(state='disabled')
        self._card_revealed.clear()
        self.update_card_masks()
        self.priority_button.configure(text='取消重点' if word[4] else '重点关注')
        self.apply_geometry()
        if sys.platform == 'win32':
            # Tk can recreate its Windows wrapper after alpha/geometry changes.
            self.card.update_idletasks()
            user32 = ctypes.windll.user32
            user32.GetParent.argtypes = [ctypes.c_void_p]
            user32.GetParent.restype = ctypes.c_void_p
            self.hwnd = user32.GetParent(ctypes.c_void_p(self.card.winfo_id()))
            handle = ctypes.c_void_p(self.hwnd)
            user32.SetWindowLongW(handle, -20, user32.GetWindowLongW(handle, -20) | 0x08000000)
        self.card.deiconify()
        if sys.platform == 'win32':
            ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(self.hwnd), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0013)
        self.last_id = word[0]
        self.store.record(word[0])
        self.next_at = time.monotonic() + self.period
        self.refresh(update_list=False)

    def tick(self):
        delay = config.CARD_TICK_MS
        try:
            now = time.monotonic()
            if now >= self.next_maintenance:
                self.next_maintenance = now + config.MAINTENANCE_INTERVAL
                self._run_maintenance('周期维护')
            if not self.dialogs:
                self.update_display_controls()
                if not self.card_enabled or not self.can_display:
                    self.hide()
                elif now >= self.next_at or not self.card or not self.card.winfo_viewable():
                    self.show_word()
            self._tick_error = False
        except (OSError, ValueError, sqlite3.Error) as exc:
            delay = 5000
            if not getattr(self, '_tick_error', False):
                logging.getLogger(__name__).exception('卡片刷新失败')
                self.notify('卡片暂时无法更新，稍后自动重试；可查看日志。')
            self._tick_error = True
        finally:
            self.timer_id = self.root.after(delay, self.tick)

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

    def selection_changed(self, event=None):
        selected=set(self.tree.selection())
        if not self.multi_select.get() and len(selected)>1:
            focused=self.tree.focus()
            self.tree.selection_set(focused if focused in selected else next(iter(self.tree.selection())))
            selected=set(self.tree.selection())
        self.select_all_button.configure(state='normal' if self.multi_select.get() else 'disabled')
        count=len(selected)
        for item in selected ^ self.painted_selection:
            if self.tree.exists(item):self.tree.set(item,'select','☑' if item in selected else '☐')
        self.painted_selection=selected
        focused=self.tree.focus()
        item=focused if focused in selected else next(iter(self.tree.selection()),None)
        row=self.list_rows.get(item)
        self.selection_count.set(f'已选 {count} / {len(self.list_rows)}' if count else f'未选择 · 共 {len(self.list_rows)} 条')
        self.selection_count_label.configure(fg=COLORS['accent_text'] if count else COLORS['muted'])
        self.selection_title.set(f'查看：{row[1]}' if row else '词条详情')
        self.selection_source.set('来源词库：' + self.list_sources.get(str(row[0]), '') if row else '')
        self.selection_title_label.configure(fg=COLORS['accent_text'] if row else COLORS['foreground'])
        self.detail_frame.configure(highlightbackground=COLORS['primary'] if count else COLORS['border'])
        self.list_meaning.configure(state='normal')
        self.list_meaning.delete('1.0','end')
        self.list_meaning.insert('1.0',row[2] if row else '点击一个单词查看完整释义；开启多选模式可批量选择。')
        self.list_meaning.configure(state='disabled')
        for button in self.list_buttons:
            button.configure(state='normal' if count==1 else 'disabled')
        readonly = self.list_library is None or self.list_library in self.libraries.builtins
        self.delete_button.configure(state='normal' if count and not readonly else 'disabled',text='选择个人词库后删除' if self.list_library is None else ('默认词库只读' if readonly else (f'删除选中（{count}）' if count else '删除选中')))

    def select_all_visible(self, event=None):
        if not self.multi_select.get():
            self.notify('请先开启多选模式，再全选当前结果。')
            return 'break'
        self.tree.selection_set(self.tree.get_children())
        self.selection_changed()
        return 'break'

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
            from .vocabulary import key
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

    def quit(self):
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
