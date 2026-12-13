"""Native Tk drawing and image components for the ParkFlow console."""
from pathlib import Path
from functools import lru_cache
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageDraw, ImageOps, ImageTk

BG="#F5F3EB"
SIDEBAR="#E6EEE6"
PANEL="#FFFEFA"
ALT="#DEE9DF"
FG="#193D37"
MUTED="#4D655E"
TEAL="#087966"
LINE="#D0DAD0"
GOLD="#89531A"
BLUE="#326688"
ASSETS=Path(__file__).with_name("assets")
FACE="Segoe UI"

def rounded_skin(parent,fill,radius,outline=None,button=False,hover=None):
    """A nine-slice image keeps corners circular when ttk stretches a surface."""
    root=parent._root()
    cache=root.__dict__.setdefault("_parkflow_skins",{})
    outer=parent.cget("bg")
    key=(outer,fill,radius,outline,button,hover)
    if key in cache:return cache[key][0]
    style=ttk.Style(parent)
    element="ParkRound"+str(len(cache))
    # ttk lát (tile) phần giữa và các cạnh của ảnh, không co giãn. Phần giữa 3 px khiến một khung lớn cần
    # hàng chục nghìn lần vẽ mỗi lần vẽ lại (Tổng quan ~4,4 s, kiosk ~6,2 s, cửa sổ bị Windows coi là treo).
    # Phần giữa 128 px là màu đặc nên hình dạng không đổi, số lần lát giảm khoảng 1.800 lần.
    # width/height giữ kích thước tối thiểu cũ (2*radius+5) để bố cục không phình theo ảnh lớn hơn.
    natural=2*radius+5
    size=natural+128
    def surface(color,edge):
        scale=3
        image=Image.new("RGB",(size*scale,size*scale),outer)
        ImageDraw.Draw(image).rounded_rectangle((0,0,size*scale-1,size*scale-1),
            radius*scale,fill=color,outline=edge,width=scale)
        return ImageTk.PhotoImage(image.resize((size,size),Image.Resampling.LANCZOS),master=parent)
    normal=surface(fill,outline)
    images=[normal]
    states=[]
    if button:
        active=surface(hover or ALT,None);focused=surface(fill,TEAL)
        images.extend((active,focused))
        states=[("disabled",normal),("pressed",active),("focus",focused),("active",active)]
    style.element_create(element,"image",normal,*states,border=radius+1,sticky="nsew",width=natural,height=natural)
    name=element+(".TButton" if button else ".TFrame")
    children=[("Button.padding",{"sticky":"nsew","children":[("Button.label",{"sticky":"nsew"})]})] if button else []
    layout={"sticky":"nsew"}
    if children:layout["children"]=children
    style.layout(name,[(element,layout)])
    cache[key]=(name,images)
    return name

class RoundedFrame(ttk.Frame):
    def __init__(self,parent,fill,radius,outline,padding):
        self.fill=fill
        super().__init__(parent,style=rounded_skin(parent,fill,radius,outline),padding=padding)

    def cget(self,key):
        return self.fill if key in ("bg","background") else super().cget(key)

def button_style(parent,fill,fg,hover,bold=False,left=False):
    base=rounded_skin(parent,fill,12,button=True,hover=hover)
    name=("Left" if left else "Center")+("Bold" if bold else "Regular")+fg.lstrip("#")+"."+base
    ready=parent._root().__dict__.setdefault("_parkflow_button_styles",set())
    if name in ready:return name
    style=ttk.Style(parent)
    style.configure(name,font=(FACE,10,"bold" if bold else "normal"),foreground=fg,
                    anchor="w" if left else "center",padding=(6,1),width=0)
    style.map(name,foreground=[("disabled",fg),("!disabled",fg)])
    ready.add(name)
    return name

def rounded_button(parent,label,command,fill=ALT,fg=FG,hover="#C7DCD1",bold=False,left=False,disabled=False):
    name=button_style(parent,fill,fg,hover,bold,left)
    result=ttk.Button(parent,text=label,command=command,style=name,cursor="arrow" if disabled else "hand2")
    if disabled:result.state(["disabled"])
    return result

def rounded_shape(canvas,x,y,w,h,r,fill):
    r=min(r,w/2,h/2)
    return canvas.create_polygon(x+r,y,x+w-r,y,x+w,y,x+w,y+r,x+w,y+h-r,
        x+w,y+h,x+w-r,y+h,x+r,y+h,x,y+h,x,y+h-r,x,y+r,x,y,
        smooth=True,splinesteps=18,fill=fill,outline="")

def brand(parent):
    row=tk.Frame(parent,bg=parent.cget("bg"))
    mark=tk.Canvas(row,width=35,height=35,highlightthickness=0,bg=row.cget("bg"))
    mark.pack(side="left")
    rounded_shape(mark,0,0,35,35,10,TEAL)
    mark.create_text(17,17,text="P",font=(FACE,17,"bold"),fill="#FFFFFF")
    tk.Label(row,text="ParkFlow",font=(FACE,19,"bold"),fg=FG,bg=row.cget("bg")).pack(side="left",padx=7)
    return row

def card(parent,fill=PANEL,radius=18,padding=(7,5),outline=LINE):
    return RoundedFrame(parent,fill,radius,outline,padding)

@lru_cache(maxsize=2)
def lane_source(path):
    with Image.open(path) as source:return source.convert("RGB")

def lane_image(parent,entry):
    path=ASSETS/("entry.jpg" if entry else "exit.jpg")
    c=tk.Canvas(parent,width=100,height=90,highlightthickness=0,bg=ALT)
    original=lane_source(path) if path.is_file() else None
    def paint(e):
        w,h=e.width,e.height
        if w<3 or h<3:return
        c.delete("all")
        if original:
            picture=ImageOps.fit(original,(w,h),method=Image.Resampling.LANCZOS)
            mask=Image.new("L",(w,h),0)
            ImageDraw.Draw(mask).rounded_rectangle((0,0,w-1,h-1),radius=12,fill=255)
            c.photo=ImageTk.PhotoImage(Image.composite(picture,Image.new("RGB",(w,h),ALT),mask))
            c.create_image(0,0,anchor="nw",image=c.photo)
        else:
            c.create_polygon(w*.29,0,w*.73,0,w,h,0,h,fill="#435663")
            c.create_line(w*.5,0,w*.5,h,fill="#d2dbce",dash=(8,12),width=2)
            c.create_line(w*.12,h*.53,w*.79,h*(.53 if entry else .2),fill=GOLD,width=5)
        rounded_shape(c,8,8,77,20,10,"#162a34")
        c.create_oval(14,15,20,21,fill=TEAL,outline="")
        c.create_text(25,18,anchor="w",text="Mô phỏng",fill="white",font=(FACE,8,"bold"))
    job=None
    def resize(e):
        nonlocal job
        if job:c.after_cancel(job)
        job=c.after(35,lambda:paint(e))
    c.bind("<Configure>",resize)
    c.bind("<Destroy>",lambda _:c.after_cancel(job) if job else None)
    return c

def slot_status(s):
    if s["disabled"]: return "Tạm ngừng","#E2E4E2","#505B58"
    if s["ticket"]: return "Có xe","#F8E5BC",GOLD
    return "Trống","#D3ECDD",TEAL

def mini_map(parent,spots,on_open):
    c=tk.Canvas(parent,bg="#F4F5EE",width=110,height=62,highlightthickness=0,cursor="hand2",takefocus=1)
    revealed=[False]
    def paint(e):
        c.delete("all");w,h=e.width,e.height
        if not spots:
            c.create_text(w/2,h/2,text="Chưa có vị trí",fill=MUTED);return
        groups=[(k,[s for s in spots if s["kind"]==k]) for k in ("Ô tô","Xe máy")]
        groups=[g for g in groups if g[1]]
        for gi,(kind,group) in enumerate(groups):
            y=gi*h/len(groups);block=h/len(groups);width=w-18
            c.create_text(8,y+8,text=kind,anchor="w",fill=MUTED,font=(FACE,8,"bold"))
            # Use a compact sample for very large lots; the full map is one click away.
            cap=max(1,int(width/26))*2
            shown=group[:cap];cols=(len(shown)+1)//2
            ch=max(3,(block-20)/2);cw=width/max(1,cols)
            if len(group)>cap:c.create_text(w-8,y+8,text="+"+str(len(group)-cap),anchor="e",fill=MUTED)
            for i,s in enumerate(shown):
                x=8+(i%cols)*cw;top=y+18+i//cols*ch
                _,bg,fg=slot_status(s)
                tile=rounded_shape(c,x,top,max(1,cw-3),max(1,ch-2),6,bg)
                label=c.create_text(x+(cw-3)/2,top+ch/2-1,text=s["name"],fill=fg,font=(FACE,8)) if ch>11 and cw>23 else None
                if not revealed[0]:
                    # Bays switch on one after another, like lights across a lot.
                    from .motion import animate,blend
                    c.itemconfig(tile,fill="#F4F5EE")
                    if label:c.itemconfig(label,fill="#F4F5EE")
                    animate(c,320,lambda t,a=tile,b=label,f=bg,g=fg:(c.itemconfig(a,fill=blend("#F4F5EE",f,t)),
                            b and c.itemconfig(b,fill=blend("#F4F5EE",g,t))),delay=60+i*35+gi*120)
        revealed[0]=True
    c.bind("<Configure>",paint);c.bind("<Button-1>",lambda e:on_open());c.bind("<Return>",lambda e:on_open())
    return c
