"""Predictable row, checkbox, range and keyboard selection for a vocabulary tree."""
class WordSelection:
    def __init__(self,tree,multi,changed):
        self.tree,self.multi,self.changed=tree,multi,changed
        multi.trace_add("write",self.mode_changed)
        self.anchor=None
        self.hover=None
        tree.bind('<Button-1>',self.click)
        tree.bind('<space>',self.space)
        tree.bind('<Escape>',lambda event:self.clear())
        for name in ('Up','Down','Home','End'):
            tree.bind('<'+name+'>',lambda event,key=name:self.move(event,key))
        tree.bind('<Motion>',self.motion)
        tree.bind('<Leave>',lambda event:self.clear_hover())

    def mode_changed(self,*args):
        enabled=self.multi.get()
        self.tree.configure(selectmode='extended' if enabled else 'browse',
                            displaycolumns=('select','word','meaning','source','state') if enabled else ('word','meaning','source','state'))
        selected=self.tree.selection()
        if not enabled and selected:
            focus=self.tree.focus()
            self.tree.selection_set(focus if focus in selected else selected[0])
        self.anchor=self.tree.focus() or None
        self.changed()

    def range_to(self,item,union=False):
        children=list(self.tree.get_children())
        anchor=self.anchor if self.anchor in children else item
        a,b=children.index(anchor),children.index(item)
        selected=children[min(a,b):max(a,b)+1]
        if union:self.tree.selection_add(selected)
        else:self.tree.selection_set(selected)
        self.anchor=anchor

    def toggle(self,item):
        if item in self.tree.selection():self.tree.selection_remove(item)
        else:self.tree.selection_add(item)

    def click(self,event):
        if self.tree.identify_region(event.x,event.y) not in ('cell','tree','nothing'):return
        item=self.tree.identify_row(event.y)
        control=bool(event.state & 0x0004)
        shift=bool(event.state & 0x0001)
        if not item:
            if not control and not shift:self.clear()
            return 'break'
        self.tree.focus_set();self.tree.focus(item)
        if self.multi.get() and shift:self.range_to(item,control)
        elif self.multi.get():
            self.toggle(item);self.anchor=item
        else:
            self.tree.selection_set(item);self.anchor=item
        self.changed()
        return 'break'

    def space(self,event=None):
        item=self.tree.focus()
        if item and self.tree.exists(item):
            if self.multi.get():self.toggle(item)
            else:self.tree.selection_set(item)
            self.anchor=item;self.changed()
        return 'break'

    def move(self,event,key):
        children=list(self.tree.get_children())
        if not children:return 'break'
        focus=self.tree.focus()
        index=children.index(focus) if focus in children else 0
        index=0 if key=='Home' else len(children)-1 if key=='End' else max(0,min(len(children)-1,index+(1 if key=='Down' else -1)))
        item=children[index]
        if self.multi.get() and event.state & 1:self.range_to(item,bool(event.state & 4))
        elif not self.multi.get() or not event.state & 4:self.tree.selection_set(item);self.anchor=item
        self.tree.focus(item);self.tree.see(item);self.changed()
        return 'break'

    def clear(self):
        self.tree.selection_remove(self.tree.selection());self.anchor=None;self.changed()
        return 'break'

    def clear_hover(self):
        if self.hover and self.tree.exists(self.hover):
            self.tree.item(self.hover,tags=tuple(tag for tag in self.tree.item(self.hover,'tags') if tag!='hover'))
        self.hover=None

    def motion(self,event):
        item=self.tree.identify_row(event.y)
        if item!=self.hover:
            self.clear_hover()
            if item:
                self.hover=item
                self.tree.item(item,tags=(*self.tree.item(item,'tags'),'hover'))
