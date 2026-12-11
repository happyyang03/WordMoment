"""Vocabulary selection, explicit import inspection and confirmation."""
import tkinter as tk
from tkinter import ttk
from .ui import Button, Input, label, scale


def build_selector(app, parent):
    row = tk.Frame(parent, bg='white')
    row.pack(fill='x', pady=(0, scale(parent, 20)))
    label(row, '展示词库', size=9, muted=True).pack(side='left', padx=(0, 12))
    app.library_choice = tk.StringVar(value=app.current_library_name())
    app.library_menu = ttk.Combobox(row, textvariable=app.library_choice,
        values=[lib.name for lib in app.available_libraries], state='readonly', width=24)
    app.library_menu.pack(side='left')
    app.library_menu.bind('<<ComboboxSelected>>', app.select_library)
    Button(row, text='重新读取', compact=True, variant='ghost', command=app.reload_libraries).pack(side='left', padx=8)


def build_library_page(app, parent):
    from .views import card, section
    root = app.root
    personal = [lib.name for lib in app.available_libraries if not lib.is_default]
    section(parent, '管理你的词库', '导入、补充或新建，让词汇按你的需要积累。')
    create_row=tk.Frame(parent,bg='white')
    create_row.pack(fill='x',pady=(0,scale(root,18)))
    app.new_library_button=Button(create_row,text='+ 新建词库',command=app.new_library)
    app.new_library_button.pack(side='left')
    label(create_row,'先创建空白词库，再逐个或批量添加单词。',9,muted=True).pack(side='left',padx=12)
    body = card(parent, '单个添加', '选择目标词库，检查通过后直接添加。', fill='x', pady=(0,scale(root,18)))
    target = tk.Frame(body, bg='white')
    target.pack(fill='x', pady=(0,scale(root,14)))
    label(target,'添加到',9,muted=True).pack(side='left',padx=(0,12))
    app.add_library_choice=tk.StringVar(value=personal[0] if personal else '')
    app.add_library_menu=ttk.Combobox(target,textvariable=app.add_library_choice,
        values=personal,state='readonly',width=24)
    app.add_library_menu.pack(side='left')
    form=tk.Frame(body,bg='white')
    form.pack(fill='x')
    app.entries=[]
    for i,(title,example) in enumerate([('英文','例如 journey'),('释义','例如 n. 旅程；v. 旅行')]):
        field=tk.Frame(form,bg='white')
        field.grid(row=0,column=i,sticky='ew',padx=(0,scale(root,14) if i<1 else 0))
        form.columnconfigure(i,weight=2 if i==1 else 1,uniform='import')
        label(field,title).pack(anchor='w',pady=(0,6))
        entry=Input(field,width=12)
        entry.pack(fill='x')
        app.entries.append(entry)
        label(field,example,8,muted=True).pack(anchor='w',pady=(5,0))
    app.add_priority=tk.BooleanVar()
    ttk.Checkbutton(body,text='新增后加入重点关注',variable=app.add_priority).pack(anchor='w',pady=(scale(root,14),4))
    label(body,'释义中的词性会自动分行，重复英文以新内容更新。',8,muted=True,wraplength=scale(root,650)).pack(anchor='w')
    app.add_word_button=Button(body,text='保存单词',command=app.add_one,variant='primary')
    app.add_word_button.pack(anchor='w',pady=(scale(root,14),0))
    if not personal:
        app.add_word_button.configure(state='disabled')

    batch=card(parent,'批量导入','为已有词库补充内容，重复英文以新提交的内容为准。',fill='x',pady=(0,scale(root,18)))
    row=tk.Frame(batch,bg='white')
    row.pack(fill='x')
    app.bulk_library_choice=tk.StringVar(value=personal[0] if personal else '')
    app.bulk_library_menu=ttk.Combobox(row,textvariable=app.bulk_library_choice,
        values=personal,state='readonly',width=22)
    app.bulk_library_menu.pack(side='left',padx=(0,12))
    app.import_button=Button(row,text='选择文件',command=app.choose_import_file,variant='primary')
    app.import_button.pack(side='left',padx=(0,8))
    if not personal:app.import_button.configure(state='disabled')
    label(batch,'选择个人词库后导入，检查通过并确认后保存。',9,muted=True).pack(anchor='w',pady=(14,6))
    label(batch,'CSV / TSV 文件，按英文、释义填写。',8,muted=True,wraplength=scale(root,650)).pack(anchor='w')
    export=card(parent,'导出词库','默认词库只读，可浏览和导出；个人词库可添加、导入和删除。',fill='x',pady=(0,scale(root,18)))
    app.export_library_choice=tk.StringVar(value=app.current_library_name())
    app.export_library_menu=ttk.Combobox(export,textvariable=app.export_library_choice,
        values=[lib.name for lib in app.available_libraries],state='readonly',width=24)
    app.export_library_menu.pack(anchor='w',pady=(0,12))
    Button(export,text='导出 CSV / TSV',command=app.export_library).pack(anchor='w')
    app.count=tk.StringVar()
    label(parent,textvariable=app.count,size=9,muted=True,wraplength=scale(root,680)).pack(anchor='w')
