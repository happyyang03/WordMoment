"""词刻 (WordMoment) — MIT licensed, Python standard library only."""
import csv
import hashlib
import ctypes
import io
import json
import os
from pathlib import Path
import random
import sqlite3
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from .views import build_ui, build_floating
from .ui import FONT, apply_ui_font_size, COLORS, THEMES, ThemeSwatch, set_theme, repaint_theme, load_custom_themes, normalize_color
from .vocabulary import LibraryManager
from .import_dialogs import NewLibraryDialog, ImportDialog, DeleteDialog

APP_NAME = '词刻'
APP_ID = 'WordMoment'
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
    # Preserve explicit overrides and existing databases from the previous name.
    override = os.environ.get('WORDMOMENT_DATA') or os.environ.get('DESKTOP_WORDS_DATA')
    if override:
        return Path(override).expanduser()
    if sys.platform == 'win32':
        base = Path(os.environ.get('LOCALAPPDATA', str(Path.home())))
        current, legacy = base / APP_ID, base / 'DesktopWords'
    elif sys.platform == 'darwin':
        base = Path.home() / 'Library' / 'Application Support'
        current, legacy = base / APP_ID, base / 'DesktopWords'
    else:
        base = Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share')))
        current, legacy = base / 'wordmoment', base / 'desktop-words'
    if (current / 'words.sqlite3').is_file():
        return current
    if (legacy / 'words.sqlite3').is_file():
        return legacy
    return current


def library_dir():
    override = os.environ.get('WORDMOMENT_LIBRARIES')
    if override:
        return Path(override).expanduser()
    project = ROOT.parents[1]
    return project / '词库' if (project / 'pyproject.toml').is_file() else data_dir() / '词库'


def parse_words(text, delimiter=None):
    from .vocabulary import ImportReport, clean_rows
    if not text.strip():raise ValueError('词库为空。')
    report=ImportReport('','上传词库')
    reader=csv.reader(io.StringIO(text.lstrip('\ufeff')),delimiter=delimiter or ('\t' if '\t' in text.splitlines()[0] else ','),strict=True)
    try:clean_rows(((reader.line_num,row) for row in reader),report,latest=True)
    except csv.Error as exc:raise ValueError(str(exc)) from exc
    if not report.ok:raise ValueError(report.text())
    return report.rows


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.db = sqlite3.connect(path)
        self.db.create_function('casefold', 1, lambda text: str(text).strip().casefold() if text is not None else None, deterministic=True)
        # One-time deletion of the old three-column index; keep historical exposure counts.
        columns={row[1] for row in self.db.execute('PRAGMA table_info(words)')}
        if 'pos' in columns:
            with self.db:
                self.db.execute('DROP TABLE words')
                tables={r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if 'library_members' in tables:self.db.execute('DELETE FROM library_members')
                if 'events' in tables:self.db.execute('UPDATE events SET word_id=-abs(word_id) WHERE word_id>0')

        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS words (
                id INTEGER PRIMARY KEY, english TEXT, meaning TEXT,
                key TEXT UNIQUE);
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY, word_id INTEGER, day TEXT, at TEXT);
            CREATE INDEX IF NOT EXISTS events_word_id ON events(word_id);
            CREATE TABLE IF NOT EXISTS word_state (
                english TEXT PRIMARY KEY, mastered INTEGER DEFAULT 0, priority INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS library_members (
                library_id TEXT, word_id INTEGER, PRIMARY KEY(library_id,word_id));
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
        ''')
        self.event_columns={row[1] for row in self.db.execute('PRAGMA table_info(events)')}

    def add(self, rows):
        before = self.db.total_changes
        with self.db:
            self.db.executemany('INSERT OR IGNORE INTO words(english,meaning,key) VALUES(?,?,?)',
                                [(*r, json.dumps([s.casefold() for s in r], ensure_ascii=False)) for r in rows])
        return self.db.total_changes - before

    def words(self, library_id=None):
        if library_id is None:
            return self.db.execute('SELECT id,english,meaning FROM words').fetchall()
        return self.db.execute('SELECT w.id,w.english,w.meaning FROM words w JOIN library_members m ON m.word_id=w.id WHERE m.library_id=?', (library_id,)).fetchall()

    def sync_library(self, library_id, rows):
        prepared = [(*r, json.dumps([v.casefold() for v in r], ensure_ascii=False)) for r in rows]
        with self.db:
            self.db.executemany('INSERT OR IGNORE INTO words(english,meaning,key) VALUES(?,?,?)', prepared)
            self.db.execute('DELETE FROM library_members WHERE library_id=?', (library_id,))
            self.db.executemany('INSERT OR IGNORE INTO library_members(library_id,word_id) SELECT ?,id FROM words WHERE key=?', [(library_id,r[2]) for r in prepared])

    def retain_libraries(self, identifiers):
        with self.db:
            if identifiers:
                placeholders = ','.join('?' for _ in identifiers)
                self.db.execute(f'DELETE FROM library_members WHERE library_id NOT IN ({placeholders})', identifiers)
            else:
                self.db.execute('DELETE FROM library_members')

    def state(self, english):
        row = self.db.execute('SELECT mastered,priority FROM word_state WHERE english=?',
                              (english.casefold(),)).fetchone()
        return row or (0, 0)

    def mark(self, word_id, field, value):
        if field not in ('mastered', 'priority'):
            raise ValueError('无效状态')
        english = self.db.execute('SELECT english FROM words WHERE id=?', (word_id,)).fetchone()[0].casefold()
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO word_state(english) VALUES(?)', (english,))
            self.db.execute(f'UPDATE word_state SET {field}=? WHERE english=?', (int(bool(value)), english))

    def annotated(self, library_id=None):
        query = """SELECT w.id,w.english,w.meaning,
            COALESCE(s.mastered,0),COALESCE(s.priority,0) FROM words w
            LEFT JOIN word_state s ON s.english=casefold(w.english)"""
        if library_id is not None:
            return self.db.execute(query + ' WHERE w.id IN (SELECT word_id FROM library_members WHERE library_id=?)', (library_id,)).fetchall()
        return self.db.execute(query).fetchall()

    def candidates(self, last_id=None, library_id=None):
        words = [w for w in self.annotated(library_id) if not w[3]]
        return [w for w in words if w[0] != last_id] or words

    def choose(self, last_id=None, library_id=None):
        words = self.candidates(last_id, library_id)
        if not words:return None
        where="e.kind='display'" if 'kind' in self.event_columns else '1'
        if 'english' in self.event_columns:
            shown=dict(self.db.execute(f'SELECT COALESCE(e.english,casefold(w.english)),COUNT(*) FROM events e LEFT JOIN words w ON w.id=e.word_id WHERE {where} GROUP BY 1'))
            counts=[shown.get(w[1].casefold(),0) for w in words]
        else:
            shown=dict(self.db.execute(f'SELECT e.word_id,COUNT(*) FROM events e WHERE {where} GROUP BY e.word_id'))
            counts=[shown.get(w[0],0) for w in words]
        weights=[(3 if w[4] else 1)/(1+count) for w,count in zip(words,counts)]
        return random.choices(words,weights=weights,k=1)[0]

    def record(self, word_id):
        fields=['word_id','day','at']
        values=[word_id,time.strftime('%Y-%m-%d'),time.strftime('%Y-%m-%d %H:%M:%S')]
        if 'english' in self.event_columns:
            row=self.db.execute('SELECT english FROM words WHERE id=?',(word_id,)).fetchone()
            if row is None:return
            fields.append('english');values.append(row[0].strip().casefold())
        if 'kind' in self.event_columns:fields.append('kind');values.append('display')
        with self.db:
            self.db.execute('INSERT INTO events('+','.join(fields)+') VALUES('+','.join('?' for _ in fields)+')',values)

    def stats(self):
        where="kind='display'" if 'kind' in self.event_columns else '1'
        identity="COALESCE(english,(SELECT casefold(w.english) FROM words w WHERE w.id=events.word_id),'legacy:' || word_id)" if 'english' in self.event_columns else 'word_id'
        total,unique=self.db.execute(f'SELECT COUNT(*),COUNT(DISTINCT {identity}) FROM events WHERE {where}').fetchone()
        today,today_unique=self.db.execute(f'SELECT COUNT(*),COUNT(DISTINCT {identity}) FROM events WHERE {where} AND day=?',(time.strftime('%Y-%m-%d'),)).fetchone()
        return today,today_unique,total,unique

    def get(self, key, default):
        row = self.db.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        self.set_many({key:value})

    def set_many(self,values):
        with self.db:
            self.db.executemany('INSERT OR REPLACE INTO settings VALUES(?,?)',
                                [(key,json.dumps(value)) for key,value in values.items()])


class App:
    def __init__(self, root, store, libraries=None):
        self.root, self.store = root, store
        self.libraries = libraries or LibraryManager(library_dir(), ROOT / 'data' / 'v2')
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
        self.last_id = None
        self.next_at = 0
        root.title(f'{APP_NAME} · 仪表盘')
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
        self.timer_id = root.after(500, self.tick)

    def refresh_list(self):
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        query = self.search.get().strip().casefold()
        visible = 0
        self.list_rows={}
        self.painted_selection=set()
        if hasattr(self,'word_selection'):self.word_selection.clear_hover()
        for w in self.store.annotated(self.list_library):
            if query and query not in (w[1] + ' ' + w[2]).casefold():
                continue
            if self.filter.get() == '已标熟' and not w[3]: continue
            if self.filter.get() == '重点关注' and not w[4]: continue
            if self.filter.get() == '待展示' and w[3]: continue
            state = ('已标熟' if w[3] else '待展示') + (' · 重点' if w[4] else '')
            index = visible
            visible += 1
            self.tree.insert('', 'end', iid=str(w[0]), values=('☐',w[1],w[2].splitlines()[0]+(' …' if '\n' in w[2] else ''),state), tags=('alternate',) if index % 2 else ())
            self.list_rows[str(w[0])]=w
        retained = [item for item in selected if self.tree.exists(item)]
        if retained:
            self.tree.selection_set(retained)
        self.list_summary.set(f'当前结果 {visible} 条 · 点击单词查看详情；开启多选模式可批量选择' if visible else '没有找到单词，可以调整搜索条件或添加词汇。')
        self.selection_changed()

    def refresh(self):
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
        self.notice.set(text)

    def save(self):
        try:
            values = {k: int(v.get()) for k,v in self.fields.items()}
            bounds = {'ui_font_size':(8,14),'word_font_size':(18,56),'meaning_font_size':(12,28),'interval': (3,3600), 'opacity': (30,100),
                      'width': (360,1000), 'height': (240,800), 'x': (0,100000), 'y': (0,100000)}
            if any(not bounds[k][0] <= v <= bounds[k][1] for k,v in values.items()):
                raise ValueError()
        except ValueError:
            messagebox.showerror('设置无效', '请输入范围内的整数，坐标不能为负。')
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
        self.store.set_many({**self.config,'theme':'black'})
        for key,value in self.config.items():self.fields[key].set(str(value))
        apply_ui_font_size(self.root,self.config['ui_font_size'])
        self.period=self.config['interval']
        self.next_at=time.monotonic()+self.period
        self.change_theme('black')
        self.apply_geometry()
        self.rhythm.set(f'每 {self.period} 秒自动换词\n也可以随时点击“下一词”')
        self.notify('已恢复默认主题和参数，词库与学习记录保留。')

    def clamp_geometry(self):
        c = self.config
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        if sys.platform == 'win32':
            class RECT(ctypes.Structure):
                _fields_ = [(name, ctypes.c_long) for name in ('left', 'top', 'right', 'bottom')]
            rect = RECT()
            if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0):
                sw, sh = rect.right, rect.bottom
        c['width'], c['height'] = min(c['width'],sw), min(c['height'],sh)
        c['x'] = max(0,min(c['x'],sw-c['width']))
        c['y'] = max(0,min(c['y'],sh-c['height']))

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
        for key in ('x', 'y'):
            self.store.set(key, self.config[key])
            self.fields[key].set(str(self.config[key]))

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
        self.refresh()

    def tick(self):
        if not self.dialogs:
            self.update_display_controls()
            if not self.card_enabled or not self.can_display:
                self.hide()
            elif time.monotonic() >= self.next_at or not self.card or not self.card.winfo_viewable():
                self.show_word()
        self.timer_id = self.root.after(500, self.tick)

    def current_library_name(self):
        return next((lib.name for lib in self.available_libraries if lib.id == self.active_library), '')

    def update_library_options(self):
        self.available_libraries = self.libraries.libraries()
        names = [lib.name for lib in self.available_libraries]
        self.library_menu.configure(values=names)
        self.add_library_menu.configure(values=names)
        self.bulk_library_menu.configure(values=names)
        self.list_library_menu.configure(values=names)
        self.system_library_menu.configure(values=[lib.name for lib in self.available_libraries if lib.is_default])
        self.library_choice.set(self.current_library_name())
        for variable in (self.add_library_choice,self.bulk_library_choice):
            if variable.get() not in names:
                variable.set(self.current_library_name())
        if self.list_library not in {lib.id for lib in self.available_libraries}:
            self.list_library = self.active_library
        self.list_library_choice.set(next((lib.name for lib in self.available_libraries if lib.id==self.list_library),''))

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
        self.selection_title_label.configure(fg=COLORS['accent_text'] if row else COLORS['foreground'])
        self.detail_frame.configure(highlightbackground=COLORS['primary'] if count else COLORS['border'])
        self.list_meaning.configure(state='normal')
        self.list_meaning.delete('1.0','end')
        self.list_meaning.insert('1.0',row[2] if row else '点击一个单词查看完整释义；开启多选模式可批量选择。')
        self.list_meaning.configure(state='disabled')
        for button in self.list_buttons:
            button.configure(state='normal' if count==1 else 'disabled')
        self.delete_button.configure(state='normal' if count else 'disabled',text=f'删除选中（{count}）' if count else '删除选中')

    def select_all_visible(self, event=None):
        if not self.multi_select.get():
            self.notify('请先开启多选模式，再全选当前结果。')
            return 'break'
        self.tree.selection_set(self.tree.get_children())
        self.selection_changed()
        return 'break'

    def delete_selected(self, event=None):
        selected=set(self.tree.selection())
        if not selected:
            return
        try:
            library=self.libraries.get(self.list_library)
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

    def reset_default_library(self):
        if not messagebox.askyesno('恢复默认词库',f'恢复“{self.system_library_choice.get()}”到首次修改前？\n当前内容会先备份，自定义词库和学习记录保留。'):
            return
        try:
            lib=next(lib for lib in self.available_libraries if lib.name==self.system_library_choice.get() and lib.is_default)
            self.libraries.reset_default(lib.id)
            self.store.sync_library(lib.id,self.libraries.read(lib))
            if self.active_library==lib.id:
                self.hide()
                self.last_id,self.next_at=None,0
            self.refresh()
            self.notify('系统默认词库已恢复。')
        except (OSError,ValueError,sqlite3.Error) as exc:
            messagebox.showerror('未能恢复',str(exc))

    def quit(self):
        self.root.after_cancel(self.timer_id)
        self.store.db.close()
        self.root.destroy()


def main():
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    store = Store(folder / 'words.sqlite3')
    enable_dpi_awareness()
    root = tk.Tk()
    try:
        App(root, store)
    except (OSError, ValueError, sqlite3.Error) as exc:
        messagebox.showerror('词库启动失败', str(exc))
        store.db.close()
        root.destroy()
        return
    root.mainloop()


if __name__ == '__main__':
    main()
