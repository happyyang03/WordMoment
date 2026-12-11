"""Original Tk components inspired by shadcn/ui's neutral visual language.

MIT licensed. No React runtime or copied upstream implementation is used.
"""
import sys
import re
import time
import tkinter as tk
from tkinter import font as tkfont, ttk

COLORS = {
    'background': '#ffffff', 'foreground': '#18181b', 'muted': '#71717a',
    'subtle': '#fafafa', 'secondary': '#f4f4f5', 'border': '#e4e4e7',
    'primary': '#18181b', 'primary_hover': '#303034', 'ring': '#a1a1aa',
    'primary_fg': '#ffffff', 'accent_text': '#18181b', 'selection': '#18181b', 'selection_fg': '#ffffff',
}
THEMES = {
    'black': ('经典黑', '#18181b'), 'gray': ('石墨灰', '#52525b'),
    'blue': ('深海蓝', '#005cb9'), 'indigo': ('英伦靛紫', '#23085a'),
    'purple': ('明亮紫', '#7716bd'), 'red': ('活力红', '#ea0034'),
}
BUILTIN_THEMES = dict(THEMES)
CURRENT_THEME = 'black'


def normalize_color(value):
    if not isinstance(value,str):raise ValueError('请输入有效颜色编码，例如 #005CB9。')
    value=value.strip()
    if value.startswith('#'):value=value[1:]
    if re.fullmatch(r'[0-9a-fA-F]{3}',value):value=''.join(c*2 for c in value)
    if not re.fullmatch(r'[0-9a-fA-F]{6}',value):
        raise ValueError('请输入有效颜色编码，例如 #005CB9。')
    return '#'+value.lower()


def luminance(color):
    rgb=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    return sum((v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)*w for v,w in zip(rgb,(.2126,.7152,.0722)))


def foreground_for(color):
    return '#ffffff' if luminance(color)<=.179 else '#000000'


def load_custom_themes(saved):
    THEMES.clear();THEMES.update(BUILTIN_THEMES)
    if not isinstance(saved,list):return
    for item in saved[:50]:
        try:
            key=item['id'];name=item['name'].strip();color=normalize_color(item['color'])
            if not isinstance(key,str) or not key.startswith('custom_') or not 1<=len(name)<=16:continue
            THEMES[key]=(name,color)
        except (KeyError,TypeError,AttributeError,ValueError):continue


def blend(color, amount, other='#ffffff'):
    a=[int(color[i:i+2],16) for i in (1,3,5)]
    b=[int(other[i:i+2],16) for i in (1,3,5)]
    return '#' + ''.join(f'{round(x*(1-amount)+y*amount):02x}' for x,y in zip(a,b))


def set_theme(name):
    global CURRENT_THEME
    CURRENT_THEME = name if isinstance(name,str) and name in THEMES else 'black'
    primary=THEMES[CURRENT_THEME][1]
    tint=primary if luminance(primary)<.8 else blend(primary,.6,'#18181b')
    selection=primary if luminance(primary)<.8 else blend(primary,.18,'#18181b')
    accent=primary if luminance(primary)<.3 else blend(primary,.6,'#000000')
    COLORS.update(workspace=blend(tint,.975),rail=blend(tint,.94),header=primary,header_fg=foreground_for(primary),
                  header_muted=blend(foreground_for(primary),.18,primary),selection=selection,selection_fg=foreground_for(selection),primary=primary,primary_hover=blend(primary,.16,'#000000' if foreground_for(primary)=='#ffffff' else '#ffffff'),
                  ring=accent,primary_fg=foreground_for(primary),accent_text=accent,
                  secondary=blend(tint,.90),subtle=blend(tint,.97),border=blend(tint,.72))
    return CURRENT_THEME


FONT = 'Microsoft YaHei UI' if sys.platform == 'win32' else ('PingFang SC' if sys.platform == 'darwin' else 'Noto Sans CJK SC')


def app_font(widget,size=10,weight='normal'):
    """Shared named fonts update existing and future UI widgets without rebuilding."""
    root=widget._root()
    if not hasattr(root,'ui_fonts'):root.ui_fonts={}
    key=(size,weight)
    if key not in root.ui_fonts:
        root.ui_fonts[key]=tkfont.Font(root=root,family=FONT,
            size=max(6,round(size*getattr(root,'ui_font_size',10)/10)),weight=weight)
    return root.ui_fonts[key]


def apply_ui_font_size(root,size):
    root.ui_font_size=size
    for (base,weight),font in getattr(root,'ui_fonts',{}).items():
        font.configure(size=max(6,round(base*size/10)))
    ttk.Style(root).configure('Treeview',rowheight=max(scale(root,42),app_font(root).metrics('linespace')+scale(root,18)))
    def visit(widget):
        if isinstance(widget,Button):widget._measure();widget.draw()
        for child in widget.winfo_children():visit(child)
    visit(root)


def scale(widget, value):
    return max(1, round(value * float(widget.tk.call('tk', 'scaling')) / (96 / 72)))


def rounded(canvas, x1, y1, x2, y2, radius=8, **kwargs):
    r = min(radius, max(0, (x2-x1)/2), max(0, (y2-y1)/2))
    return canvas.create_polygon(
        x1+r,y1, x2-r,y1, x2,y1, x2,y1+r,
        x2,y2-r, x2,y2, x2-r,y2, x1+r,y2,
        x1,y2, x1,y2-r, x1,y1+r, x1,y1,
        smooth=True, splinesteps=24, **kwargs)


def themed(widget,**roles):
    """Explicit semantic roles avoid ambiguous color matching for white custom themes."""
    widget.theme_roles=roles
    widget.configure(**{option:COLORS[token] for option,token in roles.items()})
    return widget


def label(parent, text='', size=10, weight='normal', muted=False, **kwargs):
    return tk.Label(parent, text=text, font=app_font(parent,size,weight),
                    bg=parent.cget('bg'), fg=COLORS['muted' if muted else 'foreground'],
                    anchor='w', justify='left', **kwargs)


def animate(widget, attribute, target, duration=140):
    """Interruptible scalar transition; one timer per attribute, cleaned on destroy."""
    if not hasattr(widget, '_animations'):
        widget._animations = {}
        def destroyed(event):
            if event.widget == widget:
                for timer, _ in widget._animations.values():
                    widget.after_cancel(timer)
                widget._animations.clear()
        widget.bind('<Destroy>', destroyed, add='+')
    previous = widget._animations.pop(attribute, None)
    if previous:
        widget.after_cancel(previous[0])
    start = getattr(widget, attribute, target)
    if getattr(widget._root(), 'reduce_motion', False) or start == target:
        setattr(widget, attribute, target)
        widget.draw()
        return
    began = time.monotonic()
    def step():
        progress = min(1, (time.monotonic() - began) * 1000 / duration)
        eased = 1 - (1 - progress) ** 3
        setattr(widget, attribute, start + (target - start) * eased)
        widget.draw()
        if progress < 1:
            widget._animations[attribute] = (widget.after(16, step), target)
        else:
            widget._animations.pop(attribute, None)
    widget._animations[attribute] = (widget.after(16, step), target)


def finish_animations(widget):
    for attribute, (timer, target) in list(getattr(widget, '_animations', {}).items()):
        widget.after_cancel(timer)
        setattr(widget, attribute, target)
    if getattr(widget, '_animations', None):
        widget._animations.clear()
        widget.draw()
    for child in widget.winfo_children():
        finish_animations(child)


class Button(tk.Canvas):
    """Rounded button with mouse, keyboard, focus and disabled states."""
    def __init__(self, parent, text='', command=None, variant='outline', compact=False,
                 takefocus=True, anchor='center', width=None, pixel=False, **kwargs):
        self.text, self.command, self.variant = text, command, variant
        self.hover = self.pressed = self.focused = self.disabled = False
        self._hover_amount = 0.0
        self.anchor, self.fixed_width, self.compact = anchor, width, compact
        self.pixel = pixel
        cursor = kwargs.pop('cursor', 'hand2')
        self._normal_cursor = cursor
        super().__init__(parent, bg=parent.cget('bg'), highlightthickness=0,
                         bd=0, takefocus=takefocus, cursor=cursor, **kwargs)
        self.font = tkfont.Font(root=self._root(),family=FONT,size=-12) if pixel else app_font(parent,9 if compact else 10)
        self._measure()
        self.bind('<Configure>', lambda e: self.draw())
        self.bind('<Enter>', lambda e: self._hover(True))
        self.bind('<Leave>', lambda e: self._hover(False))
        self.bind('<FocusIn>', lambda e: self._focus(True))
        self.bind('<FocusOut>', lambda e: self._focus(False))
        self.bind('<ButtonPress-1>', self._press)
        self.bind('<ButtonRelease-1>', self._release)
        self.bind('<Return>', lambda e: self.invoke())
        self.bind('<space>', lambda e: self.invoke())

    def _measure(self):
        pixels = (lambda value: value) if self.pixel else (lambda value: scale(self,value))
        self.configure(width=pixels(self.fixed_width) if self.fixed_width else self.font.measure(self.text)+pixels(16 if self.compact else 28),
                       height=max(pixels(30 if self.compact else 38),self.font.metrics('linespace')+pixels(10 if self.compact else 14)))

    def configure(self, cnf=None, **kwargs):
        if cnf:
            kwargs.update(cnf)
        changed = False
        for key in ('text', 'command', 'variant'):
            if key in kwargs:
                setattr(self,key,kwargs.pop(key))
                changed = True
        if 'state' in kwargs:
            self.disabled = kwargs.pop('state') == 'disabled'
            kwargs['cursor'] = 'arrow' if self.disabled else self._normal_cursor
            if self.disabled:
                self.hover = self.pressed = False
            changed = True
        result = super().configure(**kwargs)
        if changed and hasattr(self,'font'):
            self._measure()
            self.draw()
        return result

    config = configure

    def _hover(self, active):
        self.hover = active and not self.disabled
        if not active: self.pressed = False
        animate(self, '_hover_amount', float(self.hover))

    def _focus(self, active):
        self.focused = active
        self.draw()

    def _press(self, event):
        if not self.disabled:
            if str(self.cget('takefocus')) == '1': self.focus_set()
            self.pressed = True
            self.draw()
        return 'break'

    def _release(self, event):
        active = self.pressed
        self.pressed = False
        self.draw()
        if active and 0<=event.x<self.winfo_width() and 0<=event.y<self.winfo_height():
            self.invoke()
        return 'break'

    def invoke(self):
        if not self.disabled and self.command:
            self.command()
        return 'break'

    def draw(self):
        self.delete('all')
        w,h = self.winfo_width(), self.winfo_height()
        if w<2 or h<2: return
        amount = 1.0 if self.pressed else self._hover_amount
        primary = self.variant in ('primary','destructive')
        if primary:
            bg=blend(COLORS['primary'],amount,COLORS['primary_hover'])
            if self.variant == 'destructive':
                bg=blend('#dc2626',amount,'#b91c1c')
            fg='#ffffff' if self.variant=='destructive' else COLORS['primary_fg']
        elif self.variant=='header':
            bg=blend(COLORS['header'],.14*amount,COLORS['header_fg'])
            fg=COLORS['header_fg']
        elif self.variant=='selected':
            bg,fg=COLORS['selection'],COLORS['selection_fg']
        else:
            base='#'+''.join(f'{value//257:02x}' for value in self.winfo_rgb(self.cget('bg')))
            bg=COLORS['secondary'] if self.variant=='secondary' else blend(base,amount,COLORS['secondary'])
            fg=COLORS['accent_text'] if self.variant=='selected' else COLORS['foreground']
        if self.disabled:
            bg,fg=COLORS['secondary'],COLORS['muted']
        outline = COLORS['ring'] if self.variant=='selected' else (COLORS['border'] if self.variant=='outline' else bg)
        if self.variant=='header':outline=COLORS['header_muted']
        if primary and self.variant!='destructive' and luminance(bg)>.8:outline=COLORS['border']
        if self.focused and not self.disabled: outline=COLORS['header_fg'] if self.variant=='header' else COLORS['ring']
        rounded(self,1,1,w-1,h-1,scale(self,7),fill=bg,outline=outline,width=2 if self.focused else 1)
        self.create_text(scale(self,14) if self.anchor=='w' else w/2,h/2+(1 if self.pressed and not self.disabled else 0),
                         anchor='w' if self.anchor=='w' else 'center',text=self.text,fill=fg,font=self.font)


class Switch(Button):
    """Theme-aware pill switch; click, Space and Enter share one state change."""
    def __init__(self,parent,variable,command=None):
        self.variable,self.onchange=variable,command
        self._switch_position = float(bool(variable.get()))
        self._switch_target = self._switch_position
        super().__init__(parent,width=64)
        self._trace = self.variable.trace_add('write', self._changed)
        self.bind('<Destroy>', self._destroyed, add='+')

    def _destroyed(self, event):
        if event.widget == self:
            self.variable.trace_remove('write', self._trace)

    def _changed(self, *args):
        target = float(bool(self.variable.get()))
        if target != self._switch_target:
            self._switch_target = target
            animate(self, '_switch_position', target, duration=160)

    def invoke(self):
        if not self.disabled:
            self.variable.set(not self.variable.get())
            if self.onchange:self.onchange()
        return 'break'

    def draw(self):
        self.delete('all')
        w,h=self.winfo_width(),self.winfo_height()
        if w<2 or h<2:return
        pad=scale(self,5);diameter=h-2*pad
        color=blend(COLORS['border'],self._switch_position,COLORS['selection'])
        if self.disabled:color=COLORS['border']
        if self.hover and not self.disabled:color=blend(color,.08,'#000000')
        if self.focused:
            rounded(self,1,1,w-1,h-1,h/2,fill=self.cget('bg'),outline=COLORS['ring'],width=2)
        rounded(self,pad,pad,w-pad,h-pad,diameter/2,fill=color,outline=color,tags='track')
        x=pad+(w-2*pad-diameter)*self._switch_position
        inset=scale(self,2)
        self.create_oval(x+inset,pad+inset,x+diameter-inset,h-pad-inset,
                         fill='#ffffff',outline='#ffffff',tags='thumb')


class FeedbackBar(tk.Frame):
    """Shared, non-modal feedback; a newer action replaces the previous timeout."""
    def __init__(self, parent, variable, timeout=6000):
        super().__init__(parent, bg=COLORS['background'], padx=scale(parent, 28),
                         pady=scale(parent, 10))
        self.variable, self.timeout = variable, timeout
        self._timer = None
        self.badge = themed(label(self, '就绪', 9, 'bold'), foreground='accent_text')
        self.badge.pack(side='left', padx=(0, scale(self, 14)))
        self.close_button = Button(self, text='×', compact=True, width=28,
                                   variant='ghost', command=self.clear)
        self.message = label(self, textvariable=variable, size=9, muted=True)
        self.message.pack(side='left', fill='x', expand=True)
        self.bind('<Configure>', self._resize)
        self.bind('<Destroy>', self._destroyed, add='+')

    def _resize(self, event):
        available = event.width - 2*scale(self,28) - self.badge.winfo_reqwidth() - scale(self,70)
        self.message.configure(wraplength=max(scale(self,120), available))

    def _cancel(self):
        if self._timer is not None:
            self.after_cancel(self._timer)
            self._timer = None

    def _destroyed(self, event):
        if event.widget == self:
            self._cancel()

    def show(self, text):
        self._cancel()
        self.variable.set(text)
        self.badge.configure(text='操作反馈')
        self.close_button.pack(side='right', before=self.message, padx=(scale(self,8),0))
        self._timer = self.after(self.timeout, self.clear)

    def clear(self):
        self._cancel()
        self.variable.set('离线可用，记录保存在本机。')
        self.badge.configure(text='就绪')
        self.close_button.pack_forget()


class Card(tk.Canvas):
    def __init__(self,parent,padding=20,**kwargs):
        super().__init__(parent,bg=parent.cget('bg'),highlightthickness=0,bd=0,width=100,height=100,**kwargs)
        self.pad=scale(self,padding)
        self.body=tk.Frame(self,bg=COLORS['background'])
        self.window=self.create_window(self.pad,self.pad,anchor='nw',window=self.body)
        self.bind('<Configure>',self._resize)
        self.body.bind('<Configure>',self._content_size)

    def _content_size(self,event):
        height=self.body.winfo_reqheight()+2*self.pad
        if int(float(self.cget('height')))!=height:
            self.configure(height=height)

    def _resize(self,event):
        self.delete('surface')
        rounded(self,1,1,event.width-1,event.height-1,scale(self,10),fill=COLORS['background'],outline=COLORS['border'],tags='surface')
        self.tag_lower('surface')
        self.delete('accent')
        self.create_line(scale(self,20),2,event.width-scale(self,20),2,fill=COLORS['border'],width=2,tags='accent')
        self.tag_lower('accent')
        self.itemconfigure(self.window,width=max(1,event.width-2*self.pad),height=max(1,event.height-2*self.pad))


class Input(tk.Frame):
    def __init__(self,parent,textvariable=None,width=20):
        super().__init__(parent,bg=COLORS['background'],highlightbackground=COLORS['border'],highlightcolor=COLORS['ring'],highlightthickness=1,bd=0)
        self.entry=tk.Entry(self,textvariable=textvariable,width=width,font=app_font(parent,10),relief='flat',bd=0,
                            bg=COLORS['background'],fg=COLORS['foreground'],insertbackground=COLORS['foreground'],
                            selectbackground=COLORS['primary'],selectforeground=COLORS['primary_fg'])
        self.entry.pack(fill='both',expand=True,padx=scale(self,10),pady=scale(self,8))
        self.entry.bind('<FocusIn>',lambda e:self.configure(highlightbackground=COLORS['ring']))
        self.entry.bind('<FocusOut>',lambda e:self.configure(highlightbackground=COLORS['border']))

    def get(self): return self.entry.get()
    def insert(self,*args): return self.entry.insert(*args)
    def delete(self,*args): return self.entry.delete(*args)


class ScrollPage(tk.Frame):
    def __init__(self,parent):
        super().__init__(parent,bg=COLORS['workspace'])
        themed(self,background='workspace')
        self.canvas=themed(tk.Canvas(self,highlightthickness=0,bd=0),background='workspace')
        self.scroll=ttk.Scrollbar(self,orient='vertical',command=self.canvas.yview)
        self.scroll.pack(side='right',fill='y')
        self.canvas.pack(fill='both',expand=True)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.body=themed(tk.Frame(self.canvas,padx=scale(self,28),pady=scale(self,24)),background='workspace')
        self.window=self.canvas.create_window(0,0,anchor='nw',window=self.body)
        self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(self.window,width=e.width))
        self.body.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.bind_all('<MouseWheel>',self._wheel,add='+')
        self.bind_all('<Button-4>',self._wheel,add='+')
        self.bind_all('<Button-5>',self._wheel,add='+')

    def _wheel(self,event):
        if not self.winfo_viewable(): return
        widget=self.winfo_containing(event.x_root,event.y_root)
        while widget is not None:
            if isinstance(widget,(ttk.Treeview,tk.Text)): return
            if widget==self:
                if self.body.winfo_height()>self.canvas.winfo_height():
                    delta=(-1 if event.num==4 else 1) if getattr(event,'num',None) in (4,5) else (-1 if event.delta>0 else 1)
                    self.canvas.yview_scroll(delta*3,'units')
                return
            widget=widget.master


def install_theme(root):
    root.configure(bg=COLORS['background'])
    root.option_add('*Font',app_font(root,10))
    root.option_add('*TCombobox*Listbox.background',COLORS['background'])
    root.option_add('*TCombobox*Listbox.foreground',COLORS['foreground'])
    root.option_add('*TCombobox*Listbox.selectBackground',COLORS['secondary'])
    root.option_add('*TCombobox*Listbox.selectForeground',COLORS['foreground'])
    style=ttk.Style(root)
    style.theme_use('clam')
    style.configure('.',font=app_font(root,10),background=COLORS['background'],foreground=COLORS['foreground'])
    style.configure('TFrame',background=COLORS['background'])
    style.configure('TLabel',background=COLORS['background'],foreground=COLORS['foreground'])
    style.configure('Shell.TNotebook',background=COLORS['background'],borderwidth=0,tabmargins=0,lightcolor='white',darkcolor='white',bordercolor='white')
    style.layout('Shell.TNotebook.Tab',[])
    style.configure('Treeview',background='white',fieldbackground='white',foreground=COLORS['foreground'],
                    rowheight=max(scale(root,42),app_font(root).metrics('linespace')+scale(root,18)),borderwidth=0,lightcolor='white',darkcolor='white',font=app_font(root,10))
    style.map('Treeview',background=[('selected',COLORS['selection'])],foreground=[('selected',COLORS['selection_fg'])])
    style.configure('Treeview.Heading',background=COLORS['subtle'],foreground=COLORS['muted'],
                    font=app_font(root,9),padding=(12,12),relief='flat',borderwidth=0)
    style.map('Treeview.Heading',background=[('active',COLORS['secondary'])])
    style.configure('TCombobox',fieldbackground='white',background='white',bordercolor=COLORS['border'],
                    lightcolor=COLORS['border'],darkcolor=COLORS['border'],arrowsize=scale(root,12),padding=8)
    style.map('TCombobox',fieldbackground=[('readonly','white')],foreground=[('readonly',COLORS['foreground'])],
              selectbackground=[('readonly','white')],selectforeground=[('readonly',COLORS['foreground'])],
              bordercolor=[('focus',COLORS['foreground'])])
    style.configure('TCheckbutton',background='white',foreground=COLORS['foreground'],font=app_font(root,10),padding=4)
    style.map('TCheckbutton',background=[('active','white')],indicatorbackground=[('selected',COLORS['primary'])])
    style.configure('TSeparator',background=COLORS['border'])
    style.configure('Vertical.TScrollbar',background=COLORS['border'],troughcolor='white',
                    borderwidth=0,arrowsize=scale(root,8),width=scale(root,8))
    style.configure('Horizontal.TScrollbar',background=COLORS['border'],troughcolor='white',borderwidth=0,arrowsize=scale(root,8))

    style.layout('Vertical.TScrollbar', [('Vertical.Scrollbar.trough', {'sticky':'ns', 'children':[('Vertical.Scrollbar.thumb', {'expand':1,'sticky':'nswe'})]})])
    style.layout('Horizontal.TScrollbar', [('Horizontal.Scrollbar.trough', {'sticky':'we', 'children':[('Horizontal.Scrollbar.thumb', {'expand':1,'sticky':'nswe'})]})])


class ThemeSwatch(Button):
    def __init__(self,parent,name,command):
        self.theme_name=name
        super().__init__(parent,text=THEMES[name][0],command=command,width=150,anchor='w')

    def draw(self):
        if not hasattr(self,'font'):return
        self.delete('all')
        w,h=self.winfo_width(),self.winfo_height()
        if w<2 or h<2:return
        chosen=self.theme_name==CURRENT_THEME
        rounded(self,1,1,w-1,h-1,scale(self,7),fill=COLORS['secondary'] if chosen else blend('#ffffff',self._hover_amount,COLORS['subtle']),
                outline=COLORS['primary'] if chosen or self.focused else COLORS['border'],width=2 if chosen or self.focused else 1)
        x=scale(self,19);r=scale(self,7)
        self.create_oval(x-r,h/2-r,x+r,h/2+r,fill=THEMES[self.theme_name][1],outline='#c4c4ca')
        name=THEMES[self.theme_name][0];suffix=' ✓' if chosen else ''
        while len(name)>1 and self.font.measure(name+suffix)>w-scale(self,46):name=name[:-1]
        if name!=THEMES[self.theme_name][0]:name=name[:-1]+'…'
        self.create_text(scale(self,35),h/2,text=name+suffix,font=self.font,anchor='w',fill=COLORS['foreground'])


class Logo(tk.Canvas):
    """Fixed brand asset, independent of application theme tokens."""
    def __init__(self,parent,size=36):
        from pathlib import Path
        super().__init__(parent,width=scale(parent,size),height=scale(parent,size),
                         bg=parent.cget('bg'),highlightthickness=0,takefocus=False)
        import math
        source=tk.PhotoImage(file=str(Path(__file__).parent/'assets'/'icon.png'))
        pixels=scale(parent,size)
        factor=max(1,math.ceil(max(source.width(),source.height())/pixels))
        self.image=source.subsample(factor,factor)
        self.configure(width=pixels,height=pixels)
        self.bind('<Configure>',self.draw)

    def draw(self,event=None):
        self.delete('all')
        self.create_image(self.winfo_width()/2,self.winfo_height()/2,image=self.image)


def repaint_theme(root,old):
    from types import SimpleNamespace
    mapping={old[key].lower():COLORS[key] for key in ('subtle','secondary','border','primary','primary_hover','ring','workspace','rail','header','header_fg','header_muted')}
    install_theme(root)
    def visit(widget):
        if getattr(widget,'theme_static',False):return
        options=set(widget.keys())
        changes={}
        for option in ('background','highlightbackground','highlightcolor','selectbackground'):
            if option in options:
                value=str(widget.cget(option)).lower()
                if value in mapping and not (option=='background' and value==old['background']):changes[option]=mapping[value]
        if isinstance(widget,tk.Entry) and 'selectforeground' in options:changes['selectforeground']=COLORS['primary_fg']
        changes.update({option:COLORS[token] for option,token in getattr(widget,'theme_roles',{}).items()})
        if changes:widget.configure(**changes)
        if isinstance(widget,Card):widget._resize(SimpleNamespace(width=widget.winfo_width(),height=widget.winfo_height()))
        if isinstance(widget,Button):widget.draw()
        for child in widget.winfo_children():visit(child)
    visit(root)
