"""Desktop views built from the shared neutral component set."""
import tkinter as tk
from tkinter import ttk
from .ui import Button, Card, Input, ScrollPage, COLORS, FONT, label, scale, install_theme, ThemeSwatch, THEMES, Logo, themed, Switch, app_font, FeedbackBar
from .selection import WordSelection
from .library_views import build_selector, build_library_page


def section(parent, title, description):
    label(parent,title,23,'bold').pack(anchor='w')
    label(parent,description,10,muted=True).pack(anchor='w',pady=(scale(parent,6),scale(parent,24)))


def card(parent,title,description=None,**pack):
    surface=Card(parent)
    surface.pack(**pack)
    label(surface.body,title,12,'bold').pack(anchor='w')
    if description:
        label(surface.body,description,9,muted=True,wraplength=scale(parent,600)).pack(anchor='w',pady=(6,16))
    return surface.body


def build_ui(app, data_path):
    root=app.root
    install_theme(root)
    app.notice=tk.StringVar(value='离线可用，记录只留在此设备。')
    shell=tk.Frame(root,bg=COLORS['background'])
    shell.pack(fill='both',expand=True)
    rail=app.sidebar=themed(tk.Frame(shell,width=scale(root,190)),background='rail')
    rail.pack(side='left',fill='y')
    rail.pack_propagate(False)
    brand=themed(tk.Frame(rail),background='rail')
    brand.pack(fill='x',padx=scale(root,18),pady=scale(root,24))
    app.logo=mark=themed(Logo(brand),background='rail')
    import sys
    from pathlib import Path
    if sys.platform=='win32':
        root.iconbitmap(default=str(Path(__file__).parent/'assets'/'icon.ico'))
    else:
        root.iconphoto(True,mark.image)
    mark.pack(side='left',padx=(0,scale(root,10)))
    titles=themed(tk.Frame(brand),background='rail')
    titles.pack(side='left')
    themed(label(titles,'词刻',13,'bold'),background='rail').pack(anchor='w')
    themed(label(titles,'WordMoment',8,muted=True),background='rail').pack(anchor='w')
    nav=themed(tk.Frame(rail),background='rail')
    nav.pack(fill='x',padx=scale(root,12),pady=(scale(root,12),0))
    foot=themed(tk.Frame(rail),background='rail')
    foot.pack(side='bottom',fill='x',padx=scale(root,20),pady=scale(root,22))
    themed(label(foot,'轻轻看一眼',9,weight='bold'),background='rail').pack(anchor='w')
    themed(label(foot,'让单词融入日常。',8,muted=True),background='rail').pack(anchor='w',pady=6)
    tk.Frame(shell,bg=COLORS['border'],width=1).pack(side='left',fill='y')
    main=tk.Frame(shell,bg=COLORS['background'])
    main.pack(side='left',fill='both',expand=True)
    header=app.theme_header=themed(tk.Frame(main,padx=scale(root,28),pady=scale(root,18)),background='header')
    header.pack(fill='x')
    app.breadcrumb=tk.StringVar(value='学习首页')
    app.header_title=themed(label(header,textvariable=app.breadcrumb,size=10,weight='bold'),background='header',foreground='header_fg')
    app.header_title.pack(side='left')
    app.header_toggle=themed(Button(header,text='显示卡片',command=app.toggle_card,variant='header',compact=True),background='header')
    app.header_toggle.pack(side='right')
    badge=themed(label(header,'●  本地模式',8),background='header',foreground='header_muted')
    badge.pack(side='right',padx=scale(root,18))
    tk.Frame(main,bg=COLORS['border'],height=1).pack(fill='x')
    footer=app.feedback=FeedbackBar(main, app.notice)
    footer.pack(side='bottom',fill='x')
    app.tabs=ttk.Notebook(main,style='Shell.TNotebook',takefocus=False)
    app.tabs.pack(fill='both',expand=True)
    app.pages={}
    app.nav_buttons={}
    for name in ('学习首页','卡片设置','词库导入','单词列表'):
        if app.nav_buttons:
            themed(tk.Frame(nav,height=1),background='border').pack(
                fill='x',padx=scale(root,10),pady=scale(root,8))
        page=ScrollPage(app.tabs)
        app.pages[name]=page
        app.tabs.add(page,text=name)
        button=Button(nav,text=name,anchor='w',variant='ghost',command=lambda n=name:app.tabs.select(app.pages[n]))
        themed(button,background='rail')
        button.pack(fill='x',pady=scale(root,6))
        app.nav_buttons[name]=button

    def selected(event=None):
        current=app.tabs.select()
        for name,page in app.pages.items():
            active=str(page)==current
            app.nav_buttons[name].configure(variant='selected' if active else 'ghost')
            if active:
                app.breadcrumb.set(name)
                root.title('词刻 · '+name)
    app.tabs.bind('<<NotebookTabChanged>>',selected)
    selected()
    dashboard=app.pages['学习首页'].body
    section(dashboard,'从一个单词开始','选择词库，开启桌面卡片，让单词融入日常。')
    build_selector(app, dashboard)
    metrics=themed(tk.Frame(dashboard),background='workspace')
    metrics.pack(fill='x')
    app.metrics=[]
    hints=('今天的展示次数','全部历史展示次数','已标记熟悉的单词','已加入重点的单词')
    for i,(title,hint) in enumerate(zip(('今日展示','累计展示','已标熟','重点关注'),hints)):
        surface=Card(metrics,padding=16)
        surface.grid(row=0,column=i,sticky='nsew',padx=(0,scale(root,10) if i<3 else 0))
        metrics.columnconfigure(i,weight=1,uniform='metric')
        label(surface.body,title,9,muted=True).pack(anchor='w')
        var=tk.StringVar(value='0')
        app.metrics.append(var)
        themed(label(surface.body,textvariable=var,size=27,weight='bold'),foreground='accent_text').pack(anchor='w',pady=scale(root,9))
        label(surface.body,hint,8,muted=True,wraplength=scale(root,150)).pack(anchor='w')
    state=card(dashboard,'桌面单词卡片',fill='x',pady=(0,scale(root,20)))
    state.master.pack_configure(before=metrics)
    app.status=tk.StringVar(value='正在准备你的单词卡片…')
    label(state,textvariable=app.status,size=10,wraplength=scale(root,680)).pack(anchor='w',pady=(scale(root,12),scale(root,18)))
    controls=tk.Frame(state,bg='white')
    controls.pack(fill='x')
    app.display_enabled=tk.BooleanVar(value=app.card_enabled)
    toggle_tile=themed(tk.Frame(controls,padx=scale(root,12),pady=scale(root,4)),background='secondary')
    toggle_tile.pack(side='left')
    toggle_label=themed(label(toggle_tile,'展示单词卡片',10,cursor='hand2'),background='secondary')
    toggle_label.pack(side='left',padx=(0,scale(root,18)))
    app.display_toggle=themed(Switch(toggle_tile,variable=app.display_enabled,
                                    command=lambda:app.set_card_enabled(app.display_enabled.get())),background='secondary')
    app.display_toggle.pack(side='left')
    toggle_label.bind('<Button-1>',lambda event:app.display_toggle.invoke())
    Button(controls,text='最小化',command=app.background,variant='ghost').pack(side='right')
    app.statistics=tk.StringVar()
    label(state,textvariable=app.statistics,size=9,muted=True,wraplength=scale(root,680)).pack(anchor='w',pady=(scale(root,18),0))
    lower=themed(tk.Frame(dashboard),background='workspace')
    lower.pack(fill='x',pady=scale(root,20))
    lower.columnconfigure(0,weight=1,uniform='lower')
    lower.columnconfigure(1,weight=1,uniform='lower')
    rhythm=Card(lower)
    rhythm.grid(row=0,column=0,sticky='nsew',padx=(0,scale(root,10)))
    label(rhythm.body,'换词节奏',12,'bold').pack(anchor='w')
    app.rhythm=tk.StringVar()
    label(rhythm.body,textvariable=app.rhythm,size=10,wraplength=scale(root,290)).pack(anchor='w',pady=scale(root,14))
    Button(rhythm.body,text='调整卡片设置  →',variant='ghost',command=lambda:app.tabs.select(app.pages['卡片设置']),compact=True).pack(anchor='w')
    note=Card(lower)
    note.grid(row=0,column=1,sticky='nsew',padx=(scale(root,10),0))
    label(note.body,'词库与单词',12,'bold').pack(anchor='w')
    label(note.body,'浏览词条、整理标记，或添加自己的单词。',9,muted=True,wraplength=scale(root,290)).pack(anchor='w',pady=scale(root,14))
    Button(note.body,text='浏览单词  →',variant='ghost',compact=True,
           command=lambda:app.tabs.select(app.pages['单词列表'])).pack(anchor='w')
    Button(note.body,text='添加与导入  →',variant='ghost',compact=True,
           command=lambda:app.tabs.select(app.pages['词库导入'])).pack(anchor='w',pady=(scale(root,6),0))
    label(dashboard,'展示开关会记住上次选择；关闭卡片后，可随时在这里重新打开。',8,muted=True,wraplength=scale(root,700)).pack(anchor='w')

    settings=app.pages['卡片设置'].body
    section(settings,'卡片设置','把出现的时间和卡片的样子，调成你喜欢的节奏。')
    appearance=card(settings,'全局主题','统一顶部主题栏、侧栏、导航、页面底色和卡片细节，内容区保持清晰。选择后立即生效并保存。',fill='x',pady=(0,scale(root,18)))
    theme_grid=tk.Frame(appearance,bg='white')
    theme_grid.pack(fill='x')
    app.theme_grid=theme_grid
    app.render_theme_choices()
    custom_tools=tk.Frame(appearance,bg='white')
    custom_tools.pack(fill='x',pady=(4,6))
    Button(custom_tools,text='＋ 自定义主题',command=app.customize_theme,compact=True).pack(side='left')
    app.edit_theme_button=Button(custom_tools,text='编辑当前主题',command=app.edit_custom_theme,compact=True,variant='ghost')
    app.edit_theme_button.pack(side='left',padx=8)
    app.edit_theme_button.configure(state='normal' if app.theme_id.startswith('custom_') else 'disabled')

    label(appearance,'挑选喜欢的颜色，也可以创建自己的主题。',8,muted=True).pack(anchor='w',pady=(4,0))
    app.reduce_motion=tk.BooleanVar(value=root.reduce_motion)
    ttk.Checkbutton(appearance,text='减少动态效果',variable=app.reduce_motion,
                    command=app.set_reduce_motion).pack(anchor='w',pady=(scale(root,12),0))
    app.fields={}
    masks=card(settings,'卡片遮盖','点击遮盖区域显示内容；切换单词后重新遮盖。选择后立即保存。',fill='x',pady=(0,scale(root,18)))
    ttk.Checkbutton(masks,text='遮盖英文',variable=app.mask_english,
                    command=app.save_card_masks).pack(anchor='w')
    ttk.Checkbutton(masks,text='遮盖释义',variable=app.mask_meaning,
                    command=app.save_card_masks).pack(anchor='w')
    groups=[('展示节奏','卡片开启后按此间隔换词；也可随时手动切换。',[
        ('interval','单词轮换','3–3600 秒，默认 120 秒')]),
        ('文字大小','界面与浮卡分别调整；保存后立即生效，并保留到下次打开。',[
        ('ui_font_size','软件界面字号','8–14 磅，默认 10 磅'),
        ('word_font_size','卡片英文字号','18–56 像素，默认 36 像素'),
        ('meaning_font_size','卡片释义字号','12–28 像素，默认 14 像素')]),
        ('外观与位置','拖动卡片上半部移动，拖动边缘或四角调整大小，松开自动保存。',[
        ('opacity','不透明度','30–100%，数值越小越透明'),('width','卡片宽度','360–10000 像素，受桌面范围限制'),
        ('height','卡片高度','240–10000 像素，受桌面范围限制'),('x','水平位置 X','相对主屏幕，左侧副屏可为负数'),('y','垂直位置 Y','相对主屏幕，上方副屏可为负数')])]
    for title,description,fields in groups:
        body=card(settings,title,description,fill='x',pady=(0,scale(root,18)))
        form=tk.Frame(body,bg='white')
        form.pack(fill='x')
        for col in range(2): form.columnconfigure(col,weight=1,uniform=title)
        for i,(key,title,hint) in enumerate(fields):
            field=tk.Frame(form,bg='white')
            field.grid(row=i//2,column=i%2,sticky='ew',padx=(0,scale(root,24) if i%2==0 else 0),pady=(0,scale(root,14)))
            label(field,title,10).pack(anchor='w',pady=(0,scale(root,6)))
            var=tk.StringVar(value=str(app.config[key]))
            app.fields[key]=var
            Input(field,textvariable=var,width=12).pack(fill='x')
            label(field,hint,8,muted=True,wraplength=scale(root,270)).pack(anchor='w',pady=(scale(root,5),0))
    app.card_geometry_reset_button=Button(settings,text='一键复位',command=app.reset_card_geometry)
    app.card_geometry_reset_button.pack(anchor='w',pady=(0,scale(root,18)))
    app.interval=app.fields['interval']
    settings_page=app.pages['卡片设置']
    actions=tk.Frame(settings_page,bg='white',padx=scale(root,28),pady=scale(root,14))
    actions.pack(side='bottom',fill='x',before=settings_page.canvas)
    Button(actions,text='保存设置',command=app.save,variant='primary').pack(side='left',padx=(0,scale(root,8)))
    app.settings_toggle=Button(actions,text='显示卡片',command=app.toggle_card)
    app.settings_toggle.pack(side='left')
    app.reset_settings_button=Button(actions,text='恢复默认设置',command=app.reset_settings)
    app.reset_settings_button.pack(side='right')
    label(settings,'恢复默认只调整主题和显示参数，词库、学习记录与已存自定义主题保留。',8,muted=True).pack(anchor='w',pady=(0,scale(root,18)))

    build_library_page(app, app.pages['词库导入'].body)

    listing=app.pages['单词列表'].body
    section(listing,'你的单词，慢慢熟悉。','查看、搜索和整理词汇；标熟与重点关注都可以随时调整。')
    surface=Card(listing,padding=16)
    surface.pack(fill='both',expand=True)
    library_row=tk.Frame(surface.body,bg='white')
    library_row.pack(fill='x',pady=(0,scale(root,14)))
    label(library_row,'查看词库',9,muted=True).pack(side='left',padx=(0,12))
    app.list_library_choice=tk.StringVar(value=app.current_library_name())
    app.list_library_menu=ttk.Combobox(library_row,textvariable=app.list_library_choice,
        values=['全部词库', *[lib.name for lib in app.available_libraries]],state='readonly',width=24)
    app.list_library_menu.pack(side='left')
    app.list_library_menu.bind('<<ComboboxSelected>>',app.select_list_library)
    label(library_row,'可搜索全部词库；不改变当前展示词库。',8,muted=True).pack(side='left',padx=12)
    toolbar=tk.Frame(surface.body,bg='white')
    toolbar.pack(fill='x',pady=(0,scale(root,16)))
    app.filter=tk.StringVar(value='全部')
    menu=ttk.Combobox(toolbar,textvariable=app.filter,values=['全部','待展示','已标熟','重点关注'],state='readonly',width=10,takefocus=True)
    menu.pack(side='left')
    menu.bind('<<ComboboxSelected>>',lambda e:app.refresh_list())
    app.search=tk.StringVar()
    search=Input(toolbar,textvariable=app.search,width=15)
    search.pack(side='left',fill='x',expand=True,padx=scale(root,8))
    search.entry.bind('<Return>',lambda e:app.refresh_list())
    Button(toolbar,text='搜索',command=app.refresh_list).pack(side='left')
    tools=tk.Frame(surface.body,bg='white')
    tools.pack(fill='x',pady=(0,scale(root,12)))
    app.multi_select=tk.BooleanVar(value=False)
    ttk.Checkbutton(tools,text='多选模式',variable=app.multi_select).pack(side='left')
    app.select_all_button=Button(tools,text='全选当前结果',compact=True,command=app.select_all_visible,state='disabled')
    app.select_all_button.pack(side='left',padx=8)
    Button(tools,text='清空选择',compact=True,variant='ghost',command=app.clear_selection).pack(side='left')
    app.selection_count=tk.StringVar(value='未选择')
    app.selection_count_label=label(tools,textvariable=app.selection_count,size=10,weight='bold')
    app.selection_count_label.pack(side='right')
    table=tk.Frame(surface.body,bg='white',highlightbackground=COLORS['border'],highlightthickness=1)
    table.pack(fill='both',expand=True)
    app.tree=ttk.Treeview(table,columns=('select','word','meaning','source','state'),show='headings',selectmode='browse',displaycolumns=('word','meaning','source','state'),height=5)
    for key,title,width in [('select','选择',48),('word','英文',140),('meaning','释义预览',230),('source','来源词库',180),('state','状态',115)]:
        app.tree.heading(key,text=title,anchor='w')
        app.tree.column(key,width=scale(root,width),minwidth=scale(root,40 if key=='select' else 55),anchor='center' if key=='select' else 'w',stretch=key in ('word','meaning'))
    scroll=ttk.Scrollbar(table,orient='vertical',command=app.tree.yview)
    scroll.pack(side='right',fill='y')
    horizontal=ttk.Scrollbar(table,orient='horizontal',command=app.tree.xview)
    horizontal.pack(side='bottom',fill='x')
    app.tree.configure(yscrollcommand=scroll.set,xscrollcommand=horizontal.set)
    app.tree.tag_configure('alternate',background=COLORS['subtle'])
    app.tree.tag_configure('hover',background=COLORS['secondary'])
    app.tree.pack(fill='both',expand=True)
    app.detail_frame=tk.Frame(surface.body,bg='white',highlightthickness=2,highlightbackground=COLORS['border'])
    app.detail_frame.pack(fill='x',pady=(12,0))
    app.selection_title=tk.StringVar(value='词条详情')
    app.selection_title_label=label(app.detail_frame,textvariable=app.selection_title,size=11,weight='bold')
    app.selection_title_label.pack(anchor='w',padx=10,pady=(8,0))
    app.selection_source=tk.StringVar(value='')
    label(app.detail_frame,textvariable=app.selection_source,size=9,muted=True,
          wraplength=scale(root,640)).pack(anchor='w',padx=10,pady=(4,0))
    app.list_meaning=tk.Text(app.detail_frame,height=3,wrap='word',font=app_font(app.root,10),bg=COLORS['subtle'],fg=COLORS['foreground'],relief='flat',padx=10,pady=8)
    app.list_meaning.pack(fill='x',pady=(12,0))
    app.list_summary=tk.StringVar()
    label(surface.body,textvariable=app.list_summary,size=8,muted=True).pack(anchor='w',pady=scale(root,12))
    pagination=tk.Frame(surface.body,bg='white')
    pagination.pack(fill='x',pady=(0,scale(root,10)))
    app.previous_page=Button(pagination,text='上一页',compact=True,command=lambda:app.turn_list_page(-1))
    app.previous_page.pack(side='left')
    app.page_label=tk.StringVar()
    label(pagination,textvariable=app.page_label,size=9,muted=True).pack(side='left',padx=12)
    app.next_page=Button(pagination,text='下一页',compact=True,command=lambda:app.turn_list_page(1))
    app.next_page.pack(side='left')
    actions=tk.Frame(surface.body,bg='white')
    actions.pack(fill='x')
    app.list_buttons=[]
    for i,(title,field,value) in enumerate([('标熟','mastered',1),('撤销标熟','mastered',0),('重点关注','priority',1),('取消关注','priority',0)]):
        button=Button(actions,text=title,command=lambda f=field,v=value:app.mark_selected(f,v),variant='primary' if i==0 else 'outline',compact=True)
        button.pack(side='left',padx=(0,scale(root,6)))
        app.list_buttons.append(button)
    selection_row=tk.Frame(surface.body,bg='white')
    selection_row.pack(fill='x',pady=(scale(root,12),0))
    label(selection_row,'多选后可批量删除；单选时可调整标熟和重点。',8,muted=True).pack(side='left')
    app.delete_button=Button(tools,text='删除选中',compact=True,variant='destructive',command=app.delete_selected)
    app.delete_button.pack(side='right',padx=(8,12))
    label(surface.body,'开启多选模式后，可点选或 Shift 连选；空格勾选，Esc 清空。',8,muted=True).pack(anchor='w',pady=(8,0))
    app.word_selection=WordSelection(app.tree,app.multi_select,app.selection_changed)
    app.tree.bind('<<TreeviewSelect>>',app.selection_changed)
    app.tree.bind('<Control-a>',app.select_all_visible)
    app.tree.bind('<Delete>',app.delete_selected)


def build_floating(app):
    panel=tk.Frame(app.card,bg='white',highlightbackground=COLORS['border'],highlightthickness=1,padx=14,pady=12)
    panel.pack(fill='both',expand=True)
    header=tk.Frame(panel,bg='white')
    header.pack(fill='x',pady=(0,6))
    Button(header,text='×',command=app.close_card,variant='ghost',compact=True,takefocus=False,pixel=True,width=24).pack(side='right')
    title=app.card_title=themed(label(header,'词刻',8,cursor='fleur'),foreground='accent_text')
    title.configure(font=(FONT,-11))
    title.pack(side='left',fill='x',expand=True)
    app.drag_surfaces=[panel,header,title]
    footer=tk.Frame(panel,bg='white')
    footer.pack(side='bottom',fill='x',pady=(8,0))
    tk.Frame(footer,bg=COLORS['border'],height=1).pack(fill='x',pady=(0,8))
    app.priority_button=Button(footer,text='重点关注',command=lambda:app.mark_current('priority'),compact=True,takefocus=False,pixel=True)
    app.priority_button.pack(side='left')
    Button(footer,text='标熟',command=lambda:app.mark_current('mastered'),variant='primary',compact=True,takefocus=False,pixel=True).pack(side='left',padx=5)
    app.card_next_button=Button(footer,text='下一词',command=app.next_word,variant='ghost',compact=True,takefocus=False,pixel=True)
    app.card_next_button.pack(side='right')
    Button(footer,text='隐藏',command=app.close_card,variant='ghost',compact=True,takefocus=False,pixel=True).pack(side='right')
    app.word_label=label(panel,size=23,weight='bold',wraplength=330)
    app.word_label.configure(font=(FONT,-app.config['word_font_size'],'bold'))
    app.word_label.pack(anchor='w',fill='x')
    app.drag_surfaces.append(app.word_label)
    for target in app.drag_surfaces:
        target.configure(cursor='fleur')
        target.bind('<ButtonPress-1>',app.drag_start)
        target.bind('<B1-Motion>',app.drag_move)
        target.bind('<ButtonRelease-1>',app.drag_end)
    app.meaning_label=tk.Text(panel,height=2,wrap='word',font=(FONT,-app.config['meaning_font_size']),relief='flat',bd=0,
                              bg='white',fg=COLORS['foreground'],selectbackground=COLORS['secondary'],
                              selectforeground=COLORS['foreground'],takefocus=False,highlightthickness=0)
    app.meaning_label.pack(fill='both',expand=True)
    app.word_mask=themed(tk.Label(app.word_label,text='点击显示英文',font=(FONT,-14),
        cursor='hand2',anchor='center',takefocus=False),background='subtle',foreground='accent_text')
    app.meaning_mask=themed(tk.Label(app.meaning_label,text='点击显示释义',font=(FONT,-14),
        cursor='hand2',anchor='center',takefocus=False),background='subtle',foreground='accent_text')
    app.word_mask.bind('<Button-1>',lambda event:app.reveal_card_part('english'))
    app.meaning_mask.bind('<Button-1>',lambda event:app.reveal_card_part('meaning'))
    app.resize_grips={}
    for direction, placement, cursor in [
        ('n',dict(relx=0,rely=0,relwidth=1,height=6),'sb_v_double_arrow'),
        ('s',dict(relx=0,rely=1,relwidth=1,height=6,anchor='sw'),'sb_v_double_arrow'),
        ('w',dict(relx=0,rely=0,width=6,relheight=1),'sb_h_double_arrow'),
        ('e',dict(relx=1,rely=0,width=6,relheight=1,anchor='ne'),'sb_h_double_arrow'),
        ('nw',dict(relx=0,rely=0,width=10,height=10),'top_left_corner'),
        ('ne',dict(relx=1,rely=0,width=10,height=10,anchor='ne'),'top_right_corner'),
        ('sw',dict(relx=0,rely=1,width=10,height=10,anchor='sw'),'top_right_corner'),
        ('se',dict(relx=1,rely=1,width=10,height=10,anchor='se'),'top_left_corner')]:
        grip=themed(tk.Frame(app.card,cursor=cursor),background='border')
        grip.place(**placement)
        grip.bind('<ButtonPress-1>',lambda event,d=direction:app.resize_start(event,d))
        grip.bind('<B1-Motion>',app.resize_move)
        grip.bind('<ButtonRelease-1>',app.resize_end)
        app.resize_grips[direction]=grip
