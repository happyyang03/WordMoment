"""词刻 (WordMoment) — MIT licensed, Python standard library only."""
import csv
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

APP_NAME = '词刻'
APP_ID = 'WordMoment'
ROOT = Path(__file__).resolve().parent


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


def parse_words(text, delimiter=None):
    """All-or-nothing validation; first row may be a recognized header."""
    text = text.lstrip('\ufeff')
    if not text.strip():
        raise ValueError('词库为空。')
    if delimiter is None:
        delimiter = '\t' if '\t' in text.splitlines()[0] else ','
    rows, seen = [], set()
    try:
        reader = csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
        for row in reader:
            if not row or all(not x.strip() for x in row):
                continue
            row = [x.strip() for x in row]
            if not rows and tuple(x.casefold() for x in row) in {
                ('english', 'pos', 'meaning'), ('英文', '词性', '中文释义')
            }:
                continue
            if len(row) != 3 or any(not x for x in row):
                raise ValueError(f'第 {reader.line_num} 行必须恰好有三列且均非空。')
            if any(len(x) > 300 or '\n' in x or '\r' in x for x in row):
                raise ValueError(f'第 {reader.line_num} 行内容过长或包含换行。')
            key = tuple(x.casefold() for x in row)
            if key not in seen:
                seen.add(key)
                rows.append(tuple(row))
    except csv.Error as exc:
        raise ValueError(f'CSV/TSV 格式错误：{exc}') from exc
    if not rows:
        raise ValueError('没有有效单词。')
    return rows


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS words (
                id INTEGER PRIMARY KEY, english TEXT, pos TEXT, meaning TEXT,
                key TEXT UNIQUE);
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY, word_id INTEGER, day TEXT, at TEXT);
            CREATE TABLE IF NOT EXISTS word_state (
                english TEXT PRIMARY KEY, mastered INTEGER DEFAULT 0, priority INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
        ''')

    def add(self, rows):
        before = self.db.total_changes
        with self.db:
            self.db.executemany('INSERT OR IGNORE INTO words(english,pos,meaning,key) VALUES(?,?,?,?)',
                                [(*r, json.dumps([s.casefold() for s in r], ensure_ascii=False)) for r in rows])
        return self.db.total_changes - before

    def words(self):
        return self.db.execute('SELECT id,english,pos,meaning FROM words').fetchall()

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

    def annotated(self):
        return self.db.execute("""SELECT w.id,w.english,w.pos,w.meaning,
            COALESCE(s.mastered,0),COALESCE(s.priority,0) FROM words w
            LEFT JOIN word_state s ON s.english=lower(w.english)""").fetchall()

    def candidates(self, last_id=None):
        words = [w for w in self.annotated() if not w[4]]
        return [w for w in words if w[0] != last_id] or words

    def choose(self, last_id=None):
        words = self.candidates(last_id)
        return random.choices(words, weights=[3 if w[5] else 1 for w in words], k=1)[0] if words else None

    def record(self, word_id):
        with self.db:
            self.db.execute('INSERT INTO events(word_id,day,at) VALUES(?,?,?)',
                            (word_id, time.strftime('%Y-%m-%d'), time.strftime('%Y-%m-%d %H:%M:%S')))

    def stats(self):
        total, unique = self.db.execute('SELECT COUNT(*),COUNT(DISTINCT word_id) FROM events').fetchone()
        today, today_unique = self.db.execute('SELECT COUNT(*),COUNT(DISTINCT word_id) FROM events WHERE day=?',
                                             (time.strftime('%Y-%m-%d'),)).fetchone()
        return today, today_unique, total, unique

    def get(self, key, default):
        row = self.db.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)', (key, json.dumps(value)))


def idle_seconds():
    if sys.platform != 'win32':
        return None
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [('cbSize', ctypes.c_uint), ('dwTime', ctypes.c_uint32)]
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return None
    # Both values are unsigned 32-bit ticks, including the wrap at ~49.7 days.
    tick = ctypes.windll.kernel32.GetTickCount() & 0xffffffff
    return ((tick - info.dwTime) & 0xffffffff) / 1000


class App:
    def __init__(self, root, store):
        self.root, self.store = root, store
        self.paused = False
        self.closed = False
        self.manual = False
        self.card = None
        self.last_id = None
        self.next_at = 0
        root.title(f'{APP_NAME} · 仪表盘')
        scale = max(1, float(root.tk.call('tk', 'scaling')) / (96/72))
        root.geometry(f'{min(int(980*scale),root.winfo_screenwidth()-60)}x{min(int(720*scale),root.winfo_screenheight()-100)}')
        root.minsize(min(int(860*scale),root.winfo_screenwidth()-60), min(int(640*scale),root.winfo_screenheight()-100))
        root.protocol('WM_DELETE_WINDOW', self.quit)
        style = ttk.Style(root)
        style.theme_use('clam')
        style.configure('TFrame', background='#f3f6fb')
        style.configure('TLabel', background='#f3f6fb', foreground='#23334d', font=('Microsoft YaHei UI', 10))
        style.configure('TButton', padding=(10, 7), font=('Microsoft YaHei UI', 10))
        style.configure('Title.TLabel', font=('Microsoft YaHei UI', 23, 'bold'))
        style.configure('Metric.TLabel', font=('Microsoft YaHei UI', 20, 'bold'), foreground='#245bc1')
        style.configure('Treeview', rowheight=30, font=('Microsoft YaHei UI', 10))
        box = ttk.Frame(root, padding=24)
        box.pack(fill='both', expand=True)
        ttk.Label(box, text=f'{APP_NAME}  /  轻轻看一眼', style='Title.TLabel').pack(anchor='w')
        ttk.Label(box, text='低打扰曝光 · 关注陌生词 · 按自己的节奏积累').pack(anchor='w', pady=(4, 18))
        self.tabs = ttk.Notebook(box)
        self.tabs.pack(fill='both', expand=True)
        self.pages = {}
        for name in ('仪表盘', '卡片设置', '词库导入', '单词列表'):
            page = ttk.Frame(self.tabs, padding=20)
            self.tabs.add(page, text='  ' + name + '  ')
            self.pages[name] = page
        dashboard = self.pages['仪表盘']
        metrics = ttk.Frame(dashboard)
        metrics.pack(fill='x', pady=12)
        self.metrics = []
        for label in ('今日展示', '累计展示', '已标熟', '重点关注'):
            tile = ttk.LabelFrame(metrics, text=label, padding=18)
            tile.pack(side='left', fill='x', expand=True, padx=5)
            var = tk.StringVar(value='0')
            self.metrics.append(var)
            ttk.Label(tile, textvariable=var, style='Metric.TLabel').pack()
        self.status = tk.StringVar()
        ttk.Label(dashboard, textvariable=self.status, font=('', 13)).pack(anchor='w', pady=18)
        controls = ttk.Frame(dashboard)
        controls.pack(fill='x', pady=8)
        self.pause_button = ttk.Button(controls, text='暂停', command=self.pause)
        self.pause_button.pack(side='left')
        for label, command in [('恢复 / 退出预览', self.restore), ('手动预览', self.preview), ('最小化到后台', self.background)]:
            ttk.Button(controls, text=label, command=command).pack(side='left', padx=5)
        self.statistics = tk.StringVar()
        ttk.Label(dashboard, textvariable=self.statistics).pack(anchor='w', pady=16)
        ttk.Label(dashboard, text='展示 ≠ 记忆；标熟是你的主动判断，可在列表撤销。\nWindows 支持全局空闲检测；macOS / Linux 仅支持手动预览。\n浮卡关闭可恢复，主窗口关闭将退出。无托盘。', wraplength=790).pack(anchor='w', pady=10)
        ttk.Label(dashboard, text=f'本地存储：{data_dir()}\n数据仅保存在本机，不采集按键内容。', wraplength=790).pack(anchor='w')
        settings = self.pages['卡片设置']
        # One-time upgrade of the requested rotation default; later user edits persist.
        if not store.get('rotation_v2', False):
            store.set('interval', 120)
            store.set('rotation_v2', True)
        defaults = {'threshold': 60, 'interval': 120, 'opacity': 92, 'width': 420, 'height': 300,
                    'x': max(0, root.winfo_screenwidth()-450), 'y': max(0, root.winfo_screenheight()-380)}
        self.config = {key: int(store.get(key, value)) for key, value in defaults.items()}
        self.fields = {}
        labels = [('threshold', '空闲阈值 / 秒（1–3600）'), ('interval', '轮换频率 / 秒（3–3600，默认 120）'),
                  ('opacity', '不透明度 / %（30–100）'), ('width', '卡片宽度 / 像素（360–1000）'),
                  ('height', '卡片高度 / 像素（240–800）'), ('x', '位置 X / 主屏左边起'), ('y', '位置 Y / 主屏顶边起')]
        for i, (key, label) in enumerate(labels):
            ttk.Label(settings, text=label).grid(row=i, column=0, sticky='w', pady=7)
            var = tk.StringVar(value=str(self.config[key]))
            self.fields[key] = var
            ttk.Entry(settings, textvariable=var, width=14).grid(row=i, column=1, padx=20)
        self.threshold, self.interval = self.fields['threshold'], self.fields['interval']
        self.idle_limit, self.period = self.config['threshold'], self.config['interval']
        ttk.Button(settings, text='保存并应用外观', command=self.save).grid(row=7, column=0, pady=16, sticky='w')
        ttk.Button(settings, text='预览卡片', command=self.preview).grid(row=7, column=1)
        ttk.Label(settings, text='可拖动浮卡标题调整位置，松开后自动保存。坐标与大小会限制在主屏内。', wraplength=760).grid(row=8, column=0, columnspan=2, sticky='w')
        library = self.pages['词库导入']
        ttk.Label(library, text='添加自己的词汇', font=('', 16, 'bold')).pack(anchor='w', pady=10)
        form = ttk.Frame(library)
        form.pack(fill='x', pady=12)
        self.entries = []
        for i, label in enumerate(('英文', '词性', '中文释义')):
            ttk.Label(form, text=label).grid(row=0, column=i, sticky='w')
            entry = ttk.Entry(form, width=(20 if i<2 else 36))
            entry.grid(row=1, column=i, padx=(0, 10), pady=8)
            self.entries.append(entry)
        self.add_priority = tk.BooleanVar()
        ttk.Checkbutton(library, text='新增后加入重点关注（同条件下抽取权重为普通词的 3 倍）', variable=self.add_priority).pack(anchor='w')
        ttk.Button(library, text='添加单词', command=self.add_one).pack(anchor='w', pady=12)
        ttk.Separator(library).pack(fill='x', pady=12)
        ttk.Button(library, text='导入 UTF-8 TSV / CSV', command=self.import_file).pack(anchor='w')
        ttk.Label(library, text='三列：英文、词性、中文释义；整批校验后追加，重复项跳过。\n可选表头：english / pos / meaning。CSV 含逗号的字段需用双引号。', wraplength=780).pack(anchor='w', pady=12)
        self.count = tk.StringVar()
        ttk.Label(library, textvariable=self.count).pack(anchor='w')
        ttk.Label(library, text='默认词库：ECDICT 雅思标签 + 基础核心词。\n这是备考辅助词库，不是官方完整考纲；来源、许可和覆盖报告见 data 目录。', wraplength=780).pack(anchor='w', pady=16)
        listing = self.pages['单词列表']
        toolbar = ttk.Frame(listing)
        toolbar.pack(fill='x')
        self.filter = tk.StringVar(value='全部')
        menu = ttk.Combobox(toolbar, textvariable=self.filter, values=['全部', '待展示', '已标熟', '重点关注'], state='readonly', width=12)
        menu.pack(side='left')
        menu.bind('<<ComboboxSelected>>', lambda e: self.refresh_list())
        self.search = tk.StringVar()
        ttk.Entry(toolbar, textvariable=self.search, width=24).pack(side='left', padx=8)
        ttk.Button(toolbar, text='搜索英文 / 释义', command=self.refresh_list).pack(side='left')
        self.tree = ttk.Treeview(listing, columns=('word', 'pos', 'meaning', 'state'), show='headings', selectmode='browse')
        for key, label, width in [('word','英文',150),('pos','词性',70),('meaning','中文释义',420),('state','状态',100)]:
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, minwidth=50)
        scroll = ttk.Scrollbar(listing, orient='vertical', command=self.tree.yview)
        scroll.pack(side='right', fill='y', pady=12)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(fill='both', expand=True, pady=12)
        actions = ttk.Frame(listing)
        actions.pack(fill='x')
        for label, field, value in [('标熟', 'mastered', 1), ('撤销标熟', 'mastered', 0), ('重点关注', 'priority', 1), ('取消关注', 'priority', 0)]:
            ttk.Button(actions, text=label, command=lambda f=field,v=value: self.mark_selected(f,v)).pack(side='left', padx=4)
        self.refresh()
        root.after(500, self.tick)

    def refresh_list(self):
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        query = self.search.get().strip().casefold()
        for w in self.store.annotated():
            if query and query not in (w[1] + ' ' + w[3]).casefold():
                continue
            if self.filter.get() == '已标熟' and not w[4]: continue
            if self.filter.get() == '重点关注' and not w[5]: continue
            if self.filter.get() == '待展示' and w[4]: continue
            state = ('已标熟' if w[4] else '待展示') + (' · 重点' if w[5] else '')
            self.tree.insert('', 'end', iid=str(w[0]), values=(*w[1:4], state))
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])

    def refresh(self):
        a, b, c, d = self.store.stats()
        rows = self.store.annotated()
        mastered = len({w[1].casefold() for w in rows if w[4]})
        priority = len({w[1].casefold() for w in rows if w[5]})
        for var, value in zip(self.metrics, (a, c, mastered, priority)):
            var.set(str(value))
        self.statistics.set(f'今日看见 {b} 个不同词条  /  累计看见 {d} 个不同词条\n词库 {len(rows)} 条 · 标熟和重点按英文统一管理，包含该词全部释义。')
        self.count.set(f'当前词库：{len(rows)} 条；按三列内容忽略大小写去重。')
        self.refresh_list()

    def save(self):
        try:
            values = {k: int(v.get()) for k,v in self.fields.items()}
            bounds = {'threshold': (1,3600), 'interval': (3,3600), 'opacity': (30,100),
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
        self.idle_limit, self.period = values['threshold'], values['interval']
        self.next_at = time.monotonic() + self.period
        self.apply_geometry()
        messagebox.showinfo('已保存', '设置已保存并生效，可点击预览查看。')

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
            self.word_label.configure(wraplength=c['width']-40)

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

    def pause(self):
        self.paused = not self.paused
        self.pause_button.configure(text='继续' if self.paused else '暂停')
        if self.paused:
            self.hide()
        self.next_at = 0

    def restore(self):
        self.closed = self.manual = self.paused = False
        self.pause_button.configure(text='暂停')
        self.hide()
        self.next_at = 0

    def preview(self):
        self.restore()
        self.manual = True
        self.show_word()

    def background(self):
        self.root.iconify()

    def hide(self):
        if self.card:
            self.card.withdraw()

    def close_card(self):
        self.closed = True
        self.hide()

    def show_word(self):
        if self.paused or self.closed:
            return
        word = self.store.choose(self.last_id)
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
            panel = ttk.Frame(self.card, padding=18, relief='solid', borderwidth=1)
            panel.pack(fill='both', expand=True)
            title = ttk.Label(panel, text=f'{APP_NAME} · 拖动此处移动', cursor='fleur')
            title.pack(anchor='w', pady=(0, 8))
            title.bind('<ButtonPress-1>', self.drag_start)
            title.bind('<B1-Motion>', self.drag_move)
            title.bind('<ButtonRelease-1>', self.drag_end)
            self.word_label = ttk.Label(panel, font=('', 23, 'bold'), wraplength=330)
            self.word_label.pack(anchor='w')
            self.meaning_label = tk.Text(panel, height=3, wrap='word', font=('Microsoft YaHei UI', 12), relief='flat', background='#f3f6fb', foreground='#23334d', takefocus=False)
            self.meaning_label.pack(fill='both', expand=True, pady=8)
            actions = ttk.Frame(panel)
            actions.pack(anchor='e')
            self.priority_button = ttk.Button(actions, text='重点关注', command=lambda: self.mark_current('priority'), takefocus=False)
            self.priority_button.pack(side='left', padx=2)
            ttk.Button(actions, text='标熟', command=lambda: self.mark_current('mastered'), takefocus=False, width=5).pack(side='left', padx=2)
            for label, command in [('暂停', self.pause), ('跳过', self.show_word), ('×', self.close_card)]:
                ttk.Button(actions, text=label, command=command, takefocus=False, width=4).pack(side='left', padx=2)
            self.card.update_idletasks()
            if sys.platform == 'win32':
                user32 = ctypes.windll.user32
                user32.GetParent.restype = ctypes.c_void_p
                hwnd = user32.GetParent(self.card.winfo_id())
                get_style = user32.GetWindowLongW
                set_style = user32.SetWindowLongW
                # WS_EX_NOACTIVATE prevents mouse clicks and showing from taking focus.
                set_style(ctypes.c_void_p(hwnd), -20, get_style(ctypes.c_void_p(hwnd), -20) | 0x08000000)
                self.hwnd = hwnd
        self.word_label.configure(text=word[1])
        self.meaning_label.configure(state='normal')
        self.meaning_label.delete('1.0', 'end')
        self.meaning_label.insert('1.0', f'{word[2]}  {word[3]}')
        self.meaning_label.configure(state='disabled')
        self.priority_button.configure(text='取消重点' if word[5] else '重点关注')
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
        idle = idle_seconds()
        hovering = False
        if self.card and self.card.winfo_viewable():
            px, py = self.root.winfo_pointerxy()
            hovering = (self.card.winfo_rootx() <= px < self.card.winfo_rootx()+self.card.winfo_width()
                        and self.card.winfo_rooty() <= py < self.card.winfo_rooty()+self.card.winfo_height())
        if self.paused or self.closed:
            self.status.set('已暂停' if self.paused else '浮卡已关闭，可点击恢复。')
        elif self.manual:
            self.status.set('手动预览中：持续展示；可暂停或退出预览。')
            if time.monotonic() >= self.next_at:
                self.show_word()
        elif idle is None:
            self.hide()
            self.status.set('全局空闲检测不可用：请使用手动预览。')
        elif idle < self.idle_limit and not hovering:
            self.hide()
            self.next_at = 0
            self.status.set(f'等待空闲：{int(idle)} / {self.idle_limit} 秒')
        else:
            self.status.set('空闲展示中，键鼠活动后自动隐藏。')
            if time.monotonic() >= self.next_at:
                self.show_word()
        self.root.after(500, self.tick)

    def add_one(self):
        try:
            values = [e.get().strip() for e in self.entries]
            buffer = io.StringIO()
            csv.writer(buffer, delimiter='\t').writerow(values)
            n = self.store.add(parse_words(buffer.getvalue(), '\t'))
            if self.add_priority.get():
                for word in self.store.words():
                    if word[1].casefold() == values[0].casefold():
                        self.store.mark(word[0], 'priority', 1)
            self.refresh()
            messagebox.showinfo('添加完成', f'新增 {n} 条。')
        except ValueError as exc:
            messagebox.showerror('添加失败', str(exc))

    def import_file(self):
        path = filedialog.askopenfilename(filetypes=[('词库', '*.tsv *.csv'), ('全部文件', '*.*')])
        if not path:
            return
        try:
            if Path(path).stat().st_size > 5 * 1024 * 1024:
                raise ValueError('文件超过 5 MB，请拆分后导入。')
            rows = parse_words(Path(path).read_text(encoding='utf-8-sig'), '\t' if Path(path).suffix.lower() == '.tsv' else ',')
            n = self.store.add(rows)
            self.refresh()
            messagebox.showinfo('导入完成', f'新增 {n} 条；有效且文件内去重后 {len(rows)} 条。已有重复项已跳过。')
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror('导入失败（未写入）', str(exc))

    def quit(self):
        self.store.db.close()
        self.root.destroy()


def main():
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    store = Store(folder / 'words.sqlite3')
    if not store.get('seeded_ielts_v1', False):
        store.add(parse_words((ROOT / 'data' / 'default.tsv').read_text(encoding='utf-8'), '\t'))
        store.set('seeded_ielts_v1', True)
    enable_dpi_awareness()
    root = tk.Tk()
    App(root, store)
    root.mainloop()


if __name__ == '__main__':
    main()
