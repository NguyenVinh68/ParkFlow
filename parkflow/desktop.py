import argparse
import csv
import math
import queue
import threading
import os
import tkinter as tk
from datetime import date, datetime, timedelta, timezone
from tkinter import ttk, messagebox, filedialog, simpledialog

import qrcode
import requests
from .filters import matches_ticket,pass_status,TICKET_FILTERS,PASS_FILTERS
from PIL import Image, ImageTk

URL=os.environ.get("PARKFLOW_API_URL","http://127.0.0.1:8766").rstrip("/")
from .visuals import BG, SIDEBAR, PANEL, ALT, FG, MUTED, TEAL, LINE, GOLD, BLUE, brand, card, rounded_button, button_style, lane_image, slot_status, mini_map
from .motion import JourneyScene, AmbientLot, Stepper, ArrivalCheck, typewriter, fade_text, underline, animate, blend
from .story import narrate
import time
from .camera import CameraScanner, decode_qr, open_webcam, ticket_qr
VN=timezone(timedelta(hours=7))
def stamp(t): return datetime.fromtimestamp(t,VN).strftime("%d/%m/%Y %H:%M") if t is not None else "—"
def today(): return datetime.now(VN).date()
def cash(n): return f"{n:,}".replace(",",".")+" đ"
def text(p,s,size=10,color=FG,bold=False):
    return tk.Label(p,text=s,fg=color,bg=p.cget("bg"),anchor="w",font=("Segoe UI",size,"bold" if bold else "normal"))
def button(p,s,cmd,primary=False):
    return rounded_button(p,s,cmd,fill=TEAL if primary else ALT,fg="#FFFFFF" if primary else FG,
                          hover="#056352" if primary else "#C7DCD1",bold=primary)
def clear(p):
    for w in p.winfo_children(): w.destroy()
class SessionExpired(Exception):
    pass

class API:
    def __init__(self): self.token="";self.session=requests.Session();self.session.trust_env=False
    def call(self,path,data=None,method=None):
        try:
            r=self.session.request(method or ("POST" if data is not None else "GET"),URL+path,json=data,headers={"Authorization":"Bearer "+self.token} if self.token else {},timeout=8)
        except requests.RequestException as exc: raise ValueError("Không kết nối được API ParkFlow. Mở ứng dụng bằng run.ps1.") from exc
        if not r.ok:
            if r.status_code==401 and self.token:
                self.token=""
                raise SessionExpired("Phiên đã kết thúc. Vui lòng đăng nhập lại.")
            try:detail=r.json().get("detail")
            except (ValueError,AttributeError):detail="Dịch vụ trả về phản hồi không hợp lệ."
            raise ValueError(detail if isinstance(detail,str) else "Kiểm tra các trường dữ liệu.")
        return r.json()

def form(parent,title,fields,submit):
    win=tk.Toplevel(parent);win.title(title);win.configure(bg=PANEL);win.transient(parent);win.grab_set()
    text(win,title,15,bold=True).pack(fill="x",padx=20,pady=12)
    values={}
    for key,label,value,options in fields:
        text(win,label,color=MUTED).pack(anchor="w",padx=20)
        var=tk.StringVar(value=value);values[key]=var
        if isinstance(options,list): widget=ttk.Combobox(win,textvariable=var,values=options,state="readonly",width=36)
        else: widget=ttk.Entry(win,textvariable=var,show="*" if options=="password" else "",width=39)
        widget.pack(fill="x",padx=20,pady=(2,8))
        if len(values)==1: widget.focus_set()
    def save():
        try: submit({k:v.get() for k,v in values.items()})
        except (ValueError,KeyError) as exc: messagebox.showerror(title,str(exc),parent=win);return
        if win.winfo_exists(): win.destroy()
    bar=tk.Frame(win,bg=PANEL);bar.pack(fill="x",padx=20,pady=12)
    button(bar,"Xác nhận",save).pack(side="right");button(bar,"Hủy",win.destroy).pack(side="left")
    win.bind("<Return>",lambda _:save());return win

class App:
    open_camera=staticmethod(open_webcam)  # test thay bằng camera giả; ứng dụng thật chỉ mở khi bấm Dùng webcam
    decode_ticket=staticmethod(ticket_qr)
    CAMERA_STALL=5.0  # giây không có phản hồi nào từ camera (kể cả khung lỗi) thì coi camera bị treo
    def __init__(self,root,kiosk=False,api=None):
        self.root=root;self.api=api or API();self.role="";self.job=None;self.page="";self.scanners=set()
        root.title("ParkFlow • "+("Kiosk tài xế" if kiosk else "Điều hành bãi đỗ"))
        root.configure(bg=BG);root.geometry("1240x750");root.minsize(900,570)
        root.report_callback_exception=self.handle_error
        style=ttk.Style(root);style.theme_use("clam")
        style.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=32,borderwidth=0)
        style.configure("Treeview.Heading",background=ALT,foreground=FG,font=("Segoe UI",10,"bold"))
        style.map("Treeview",background=[("selected","#CBDFD4")],foreground=[("selected",FG)])
        style.configure("Treeview.Heading",padding=(6,6),relief="flat")
        style.configure("TEntry",padding=5)
        style.configure("TCombobox",padding=4)
        self.map_kind="Tất cả";self.map_state="Tất cả"
        if kiosk: self.kiosk()
        else: self.signin()
    def handle_error(self,typ,err,tb):
        messagebox.showerror("ParkFlow",str(err),parent=self.root)
        if isinstance(err,SessionExpired):self.signin()

    def signin(self):
        self.view_version=getattr(self,"view_version",0)+1
        if self.job: self.root.after_cancel(self.job);self.job=None
        self.api.token="";self.role="";clear(self.root)
        first=self.api.call("/health")["setup"]
        lot=AmbientLot(self.root);lot.place(relx=0,rely=0,relwidth=1,relheight=1)
        lot.caption("kicker",.07,-62,("Segoe UI",9,"bold"),TEAL)("CA TRỰC MỚI")
        title=lot.caption("title",.07,-24,("Segoe UI",24,"bold"),FG)
        lead=lot.caption("lead",.07,30,("Segoe UI",11),MUTED,400)
        typewriter(lot,"Mỗi lượt gửi xe là một câu chuyện.",28,setter=title)
        typewriter(lot,"Tài xế đến cổng, nhận vé, tìm chỗ đỗ rồi rời bãi. Bạn là người giữ cho câu chuyện ấy trôi chảy.",14,delay=1100,setter=lead)
        box=card(self.root);box.configure(padding=(34,32));box.place(relx=.72,rely=.5,anchor="center")
        brand(box).pack(anchor="w",pady=(0,10))
        text(box,"Khởi tạo quản trị viên" if first else "Đăng nhập ca làm việc",15,bold=True).pack(anchor="w",pady=12)
        vals=[]
        for label,hidden in [("Tên đăng nhập",False),("Mật khẩu",True)]+([("Nhập lại mật khẩu",True)] if first else []):
            text(box,label,color=MUTED).pack(anchor="w");e=ttk.Entry(box,width=37,show="*" if hidden else "");e.pack(pady=(2,8));vals.append(e)
        vals[0].focus_set()
        def submit():
            cred=dict(login=vals[0].get(),password=vals[1].get())
            if first:
                if vals[1].get()!=vals[2].get(): raise ValueError("Hai mật khẩu chưa khớp.")
                self.api.call("/api/setup",cred)
            result=self.api.call("/api/login",cred);self.api.token=result["token"];self.role=result["role"];self.login=result["login"]
            self.shell()
        button(box,"Tạo tài khoản và vào bãi" if first else "Đăng nhập",submit,True).pack(fill="x",pady=8)
        vals[-1].bind("<Return>",lambda _:submit())
    def shell(self):
        clear(self.root)
        side=tk.Frame(self.root,bg=SIDEBAR,width=190);side.pack(side="left",fill="y");side.pack_propagate(False)
        brand(side).pack(anchor="w",padx=16,pady=(20,16))
        self.nav={}
        sections=[("VẬN HÀNH",["Tổng quan","Sơ đồ vị trí","Yêu cầu kiosk","Phương tiện & vé","Vé tháng","Lịch sử"])]
        if self.role=="admin":sections.append(("QUẢN TRỊ",["Doanh thu","Cấu hình bãi","Quản trị tài khoản"]))
        for title,pages in sections:
            text(side,title,8,MUTED,True).pack(anchor="w",padx=19,pady=(8,4))
            for name in pages:
                row=tk.Frame(side,bg=SIDEBAR);row.pack(fill="x",padx=8,pady=1)
                bar=tk.Frame(row,width=3,bg=SIDEBAR);bar.pack(side="left",fill="y")
                nav=tk.Button(row,text=name,anchor="w",font=("Segoe UI",10),command=lambda n=name:self.navigate(n),bg=SIDEBAR,fg=FG,activebackground=ALT,activeforeground=FG,relief="flat",bd=0,padx=12,pady=5,cursor="hand2")
                nav.pack(fill="x");self.nav[name]=(nav,bar)
        button(side,"Đăng xuất",self.signin).pack(side="bottom",fill="x",padx=12,pady=(4,10))
        text(side,self.login+" · "+("Quản trị viên" if self.role=="admin" else "Nhân viên"),9,MUTED).pack(side="bottom",anchor="w",padx=15)
        outer=tk.Frame(self.root,bg=BG,padx=16,pady=10);outer.pack(fill="both",expand=True)
        top=tk.Frame(outer,bg=BG);top.pack(fill="x",pady=(0,5))
        self.crumb=text(top,"",9,MUTED);self.crumb.pack(side="left")
        self.lots=ttk.Combobox(top,state="readonly",width=20);self.lots.pack(side="right")
        self.heading=text(outer,"",20,bold=True);self.heading.pack(anchor="w")
        self.rule=underline(outer);self.rule.pack(anchor="w",pady=(1,2))
        self.update_lots();self.lots.bind("<<ComboboxSelected>>",lambda _:self.render(self.page))
        self.toolbar=tk.Frame(outer,bg=BG);self.toolbar.pack(fill="x",pady=(3,7))
        self.body=tk.Frame(outer,bg=BG);self.body.pack(fill="both",expand=True)
        self.render("Tổng quan")
    def update_lots(self,select=None):
        lots=self.api.call("/api/kiosk/lots");self.lot_ids={l["name"]:l["id"] for l in lots};self.lots["values"]=list(self.lot_ids)
        self.lots.set(next((n for n,i in self.lot_ids.items() if i==select),next(iter(self.lot_ids))))
    def tool(self,name,fn): button(self.toolbar,name,fn).pack(side="left",padx=(0,4))
    def render(self,name,loaded=None):
        self.view_version+=1
        if self.job: self.root.after_cancel(self.job);self.job=None
        self.page=name;self.lid=self.lot_ids[self.lots.get()]
        resource="overview" if name=="Tổng quan" else "state"
        self.state=loaded if loaded is not None else self.api.call(f"/api/lots/{self.lid}/{resource}")
        clear(self.toolbar);clear(self.body)
        heading="Trung tâm điều hành" if name=="Tổng quan" else name
        if heading!=self.heading.cget("text"):
            self.heading.config(text=heading);fade_text(self.heading,BG,FG,360);self.rule.replay()
        self.crumb.config(text="ParkFlow   /   "+name)
        for title,(item,bar) in self.nav.items():
            item.config(bg=ALT if title==name else SIDEBAR,fg=TEAL if title==name else FG)
            bar.config(bg=TEAL if title==name else SIDEBAR)
        views={"Tổng quan":self.overview,"Sơ đồ vị trí":self.map,"Yêu cầu kiosk":self.pending,"Phương tiện & vé":self.history,"Vé tháng":self.passes,"Lịch sử":self.events,"Doanh thu":self.revenue,"Cấu hình bãi":self.settings,"Quản trị tài khoản":self.users}
        views[name]()
        if name=="Tổng quan": self.job=self.root.after(10000,self.poll_overview)

    def navigate(self,name):
        self.view_version+=1
        if self.job:self.root.after_cancel(self.job)
        self.crumb.config(text="ParkFlow   /   Đang mở "+name)
        self.job=self.root.after(45,lambda:self.load_background(name,False))

    def poll_overview(self):
        self.load_background("Tổng quan",True)

    def load_background(self,name,periodic):
        version=self.view_version;lid=self.lid;token=self.api.token
        api=self.api
        path=f"/api/lots/{lid}/"+("overview" if name=="Tổng quan" else "state")
        result=queue.Queue(maxsize=1)
        def fetch():
            try:
                if type(api) is API:
                    client=API();client.token=token
                    try:data=client.call(path)
                    finally:client.session.close()
                else:data=api.call(path)
                result.put(data)
            except Exception as exc:result.put(exc)
        def finish():
            if self.view_version!=version:return
            try:data=result.get_nowait()
            except queue.Empty:
                self.job=self.root.after(40,finish);return
            if isinstance(data,SessionExpired):raise data
            if not periodic:
                if isinstance(data,Exception):
                    self.crumb.config(text="ParkFlow   /   "+self.page)
                    if self.page=="Tổng quan":self.job=self.root.after(10000,self.poll_overview)
                    raise data
                self.render(name,loaded=data);return
            if isinstance(data,Exception):
                self.updated.config(text="Chưa cập nhật được · đang thử lại")
            elif data!=self.state:
                self.render("Tổng quan",loaded=data);return
            else:self.updated.config(text="Cập nhật lúc "+datetime.now(VN).strftime("%H:%M:%S"))
            self.job=self.root.after(10000,self.poll_overview)
        threading.Thread(target=fetch,daemon=True).start();finish()
    def refresh(self): self.render(self.page)
    def table(self,parent,cols,rows,openrow=None):
        wrap=tk.Frame(parent,bg=PANEL);wrap.pack(expand=True,fill="both")
        tv=ttk.Treeview(wrap,columns=[c[0] for c in cols],show="headings",selectmode="browse");scroll=ttk.Scrollbar(wrap,command=tv.yview)
        tv.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y");tv.pack(fill="both",expand=True)
        for key,label in cols: tv.heading(key,text=label);tv.column(key,width=85,minwidth=38)
        for i,row in enumerate(rows): tv.insert("","end",iid=str(i),values=[row.get(k,"") for k,_ in cols],tags=("alt" if i%2 else "base",))
        tv.tag_configure("alt",background="#F2F6F0")
        def selected():
            if not tv.selection(): raise ValueError("Hãy chọn một dòng.")
            return rows[int(tv.selection()[0])]
        if openrow:tv.bind("<Double-1>",lambda _:openrow(selected()))
        return selected
    def export(self,cols,rows):
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")],initialfile="ParkFlow.csv")
        if path:
            with open(path,"w",newline="",encoding="utf-8-sig") as f:
                writer=csv.writer(f);writer.writerow([v for _,v in cols])
                for row in rows:
                    values=[row.get(k,"") for k,_ in cols];writer.writerow(["'"+v if isinstance(v,str) and v.startswith(("=","+","-","@","\t","\r")) else v for v in values])
    def panel(self,parent,title):
        p=tk.Frame(parent,bg=PANEL,padx=9,pady=7);text(p,title,10,bold=True).pack(fill="x",pady=(0,6));return p
    def overview(self):
        state=self.state;spots=state["spots"]
        occupied=sum(bool(s["ticket"]) for s in spots);paused=sum(s["disabled"] for s in spots)
        free=len(spots)-occupied-paused;usable=len(spots)-paused
        story=narrate(state,self.role)
        line=text(self.toolbar,"",11,FG);line.pack(side="left")
        if story!=getattr(self,"last_story",None):typewriter(line,story,16)
        else:line.config(text=story)
        self.last_story=story
        button(self.toolbar,"Mô phỏng phí",self.simulate).pack(side="right")
        self.updated=text(self.toolbar,"Cập nhật lúc "+datetime.now(VN).strftime("%H:%M:%S"),9,MUTED)
        self.updated.pack(side="right",padx=8)
        rate=round(100*occupied/usable) if usable else 0
        if self.role=="admin":
            receipts=state["receipts"]
            finale=dict(title="Thanh toán & rời bãi",value=receipts["total"],fmt=cash,detail=f'{receipts["n"]} giao dịch hôm nay',action=self.scan)
        else:finale=dict(title="Thanh toán & rời bãi",value=None,detail="Quét vé · chốt phí · mở barrier",action=self.scan)
        chapters=[dict(title="Tài xế đến kiosk",value=state["request_count"],fmt=lambda n:f"{n} yêu cầu",detail="đang chờ duyệt",action=lambda:self.render("Yêu cầu kiosk")),
                  dict(title="Nhận vé QR",value=free,fmt=lambda n:f"{n} chỗ trống",detail=f"{paused} chỗ tạm ngừng",action=self.entry),
                  dict(title="Tìm chỗ đỗ",value=occupied,fmt=lambda n:f"{n} xe đang đỗ",detail=f"Lấp đầy {rate}% chỗ hoạt động",action=lambda:self.render("Sơ đồ vị trí")),
                  finale]
        if not hasattr(self,"story_clock"):self.story_clock=time.perf_counter()
        journey=card(self.body,padding=(6,4));journey.pack(fill="x",pady=(0,6))
        scene=JourneyScene(journey,chapters,self.story_clock,getattr(self,"story_values",{}).get(self.lid))
        scene.pack(fill="x")
        self.story_values=getattr(self,"story_values",{})
        self.story_values[self.lid]={i:c["value"] for i,c in enumerate(chapters) if c["value"] is not None}
        zone=tk.Frame(self.body,bg=BG);zone.pack(fill="both",expand=True)
        zone.columnconfigure(0,weight=2,uniform="col");zone.columnconfigure(1,weight=1,uniform="col")
        zone.rowconfigure(0,weight=3,uniform="line");zone.rowconfigure(1,weight=2,uniform="line")
        gates=card(zone);gates.grid(row=0,column=0,sticky="nsew",padx=(0,6),pady=(0,6))
        text(gates,"Giám sát làn xe",13,bold=True).pack(anchor="w",padx=10,pady=(5,2))
        lanes=tk.Frame(gates,bg=PANEL);lanes.pack(fill="both",expand=True,padx=8,pady=(0,7))
        for i,enter in enumerate((True,False)):
            lanes.columnconfigure(i,weight=1,uniform="lane");lanes.rowconfigure(0,weight=1)
            lane=card(lanes,fill=ALT,radius=14,padding=(6,5),outline=None);lane.grid(row=0,column=i,sticky="nsew",padx=2)
            text(lane,"Làn vào 01" if enter else "Làn ra 01",10,bold=True).pack(anchor="w",padx=3)
            button(lane,"Ghi nhận xe vào" if enter else "Tra / quét vé ra",self.entry if enter else self.scan,enter).pack(side="bottom",fill="x",pady=(3,0))
            lane_image(lane,enter).pack(fill="both",expand=True)
        mini=card(zone);mini.grid(row=0,column=1,sticky="nsew",pady=(0,6))
        text(mini,"Sơ đồ bãi",13,bold=True).pack(anchor="w",padx=10,pady=(5,2))
        button(mini,"Mở sơ đồ chi tiết  →",lambda:self.render("Sơ đồ vị trí")).pack(side="bottom",fill="x",padx=7,pady=(2,7))
        text(mini,"Trống · xanh    Có xe · vàng",8,MUTED).pack(side="bottom",anchor="w",padx=8)
        mini_map(mini,spots,lambda:self.render("Sơ đồ vị trí")).pack(fill="both",expand=True,padx=7)
        log=card(zone);log.grid(row=1,column=0,sticky="nsew",padx=(0,6))
        text(log,"Lịch sử xe ra vào",13,bold=True).pack(anchor="w",padx=10,pady=(5,4))
        recent=[dict(x,time=stamp(x["stamp"])) for x in state["events"] if x["action"] in ("Xe vào","Xe ra")]
        recent.sort(key=lambda x:(x["stamp"],x["id"]),reverse=True)
        if recent:self.table(log,[("time","Thời điểm"),("detail","Xe / vị trí"),("action","Sự kiện")],recent[:12])
        else:text(log,"Chưa có lượt xe tại bãi này.",10,MUTED).pack(anchor="w",padx=12,pady=8)
        alerts=card(zone);alerts.grid(row=1,column=1,sticky="nsew")
        text(alerts,"Yêu cầu & cảnh báo",13,bold=True).pack(anchor="w",padx=10,pady=(5,4))
        text(alerts,f'{state["request_count"]} yêu cầu chờ duyệt',11,TEAL,True).pack(anchor="w",padx=10)
        text(alerts,"Bãi đã hết chỗ trống" if free==0 else f"{paused} vị trí tạm ngừng",9,MUTED).pack(anchor="w",padx=10)
        button(alerts,"Xử lý yêu cầu",lambda:self.render("Yêu cầu kiosk")).pack(anchor="w",padx=9,pady=5)
    def simulate(self):
        def show(d):
            hours=float(d["hours"]);rate=self.state["lot"]["car" if d["kind"]=="Ô tô" else "bike"]
            if not math.isfinite(hours) or not 0<hours<=10000:raise ValueError("Nhập thời gian lớn hơn 0 và tối đa 10.000 giờ.")
            messagebox.showinfo("Mô phỏng",cash(math.ceil(hours)*rate))
        form(self.root,"Mô phỏng tính phí",[("kind","Loại xe","Ô tô",["Ô tô","Xe máy"]),("hours","Số giờ",3,None)],show)
    def map(self):
        self.tool("Ghi xe vào",self.entry)
        filters=[]
        for label,default,options in [("Loại xe",self.map_kind,["Tất cả","Ô tô","Xe máy"]),("Trạng thái",self.map_state,["Tất cả","Trống","Có xe","Tạm ngừng"])]:
            text(self.toolbar,label,9,MUTED).pack(side="left",padx=(9,3))
            box=ttk.Combobox(self.toolbar,values=options,width=11,state="readonly");box.set(default);box.pack(side="left");filters.append(box)
        self.tool("Làm mới",self.refresh)
        viewport=tk.Canvas(self.body,bg=BG,highlightthickness=0);scroll=ttk.Scrollbar(self.body,orient="vertical",command=viewport.yview)
        scroll.pack(side="right",fill="y");viewport.pack(fill="both",expand=True);viewport.configure(yscrollcommand=scroll.set)
        floor=tk.Frame(viewport,bg=BG);item=viewport.create_window(0,0,window=floor,anchor="nw")
        floor.bind("<Configure>",lambda _:viewport.configure(scrollregion=viewport.bbox("all")))
        drawn=[None]
        def paint(*_):
            self.map_kind,self.map_state=[box.get() for box in filters]
            width=viewport.winfo_width();cols=max(2,width//155)
            key=(cols,self.map_kind,self.map_state)
            if key==drawn[0]:return
            drawn[0]=key;clear(floor);row=0
            for kind in ("Ô tô","Xe máy"):
                group=[s for s in self.state["spots"] if s["kind"]==kind and self.map_kind in ("Tất cả",kind) and self.map_state in ("Tất cả",slot_status(s)[0])]
                if not group:continue
                text(floor,f"{kind}   ·   {len(group)} vị trí",13,bold=True).grid(row=row,column=0,columnspan=cols,sticky="w",pady=(10,5))
                row+=1
                for i,s in enumerate(group):
                    status,bg,fg=slot_status(s);floor.columnconfigure(i%cols,weight=1,uniform="space")
                    cmd=lambda spot=s:self.ticket(spot["ticket"]) if spot["ticket"] else self.entry(pre=spot)
                    cell=rounded_button(floor,s["name"]+"    "+status+"\n"+(s["plate"] or s["kind"]),cmd,
                                        fill=bg,fg=fg,bold=True,left=True,disabled=bool(s["disabled"]))
                    cell.grid(row=row+i//cols,column=i%cols,sticky="ew",padx=3,pady=3)
                row+=(len(group)+cols-1)//cols
            if row==0:text(floor,"Không có vị trí phù hợp với bộ lọc.",11,MUTED).grid(padx=10,pady=20)
        def size(e):
            viewport.itemconfigure(item,width=e.width);paint()
        viewport.bind("<Configure>",size)
        # Route wheel events from the tiles as well as from the canvas itself.
        distance=0.0;animation=None
        viewport.configure(yscrollincrement=1)
        def step():
            nonlocal distance,animation
            movement=round(distance*.28) or (1 if distance>0 else -1)
            before=viewport.yview()
            viewport.yview_scroll(movement,"units");distance-=movement
            if abs(distance)>=1 and viewport.yview()!=before:
                animation=viewport.after(16,step)
            else:distance=0;animation=None
        def wheel(e):
            nonlocal distance
            if e.widget is not viewport and not str(e.widget).startswith(str(viewport)+"."):return
            distance=max(-360,min(360,distance-e.delta*0.55))
            if abs(distance)>=1 and animation is None:step()
            return "break"
        binding=self.root.bind("<MouseWheel>",wheel,add="+")
        def release(e):
            if e.widget is viewport:
                self.root.unbind("<MouseWheel>",binding)
                if animation is not None:viewport.after_cancel(animation)
        viewport.bind("<Destroy>",release)
        for box in filters:box.bind("<<ComboboxSelected>>",paint)
        paint()
    def entry(self,request=None,pre=None):
        spots={s["name"]+" · "+s["kind"]:s for s in self.state["spots"] if not s["ticket"] and not s["disabled"] and (not request or request["kind"]==s["kind"])}
        if not spots:raise ValueError("Hết chỗ phù hợp.")
        default=next((k for k,s in spots.items() if pre and s["id"]==pre["id"]),next(iter(spots)))
        def save(d):
            s=spots[d["spot"]];r=self.api.call("/api/entry",dict(lot=self.lid,plate=d["plate"],spot=s["id"],kind=s["kind"],request_id=request["id"] if request else None))
            self.refresh();self.ticket(r["id"])
        form(self.root,"Duyệt và cấp vé QR" if request else "Ghi nhận xe vào",[("plate","Biển số",request["plate"] if request else "",None),("spot","Vị trí · loại xe",default,list(spots))],save)
    def pending(self):
        self.tool("Làm mới",self.refresh)
        sel=self.table(self.body,[("id","Mã yêu cầu"),("plate","Biển số"),("kind","Loại xe"),("time","Gửi lúc")],[dict(x,time=stamp(x["created"])) for x in self.state["requests"]],self.entry)
        self.tool("Duyệt và cấp vé",lambda:self.entry(sel()))
        def reject():
            row=sel()
            if messagebox.askyesno("Từ chối",row["plate"]+" · Từ chối yêu cầu này?"):
                self.api.call(f'/api/requests/{row["id"]}/reject',{});self.refresh()
        self.tool("Từ chối",reject)
    def ticket(self,tid):
        t=self.api.call("/api/tickets/"+tid)
        win=tk.Toplevel(self.root);win.title("Vé điện tử ParkFlow");win.configure(bg=PANEL,padx=16,pady=14)
        text(win,t["plate"]+"   ·   "+t["position"],15,bold=True).pack()
        qr=qrcode.make("PF:"+tid).convert("RGB");photo=ImageTk.PhotoImage(qr.resize((230,230),Image.Resampling.NEAREST))
        sheet=tk.Canvas(win,width=230,height=230,bg=PANEL,highlightthickness=0);sheet.image=photo;sheet.pack(pady=8)
        sheet.create_image(0,0,anchor="nw",image=photo)
        cover=sheet.create_rectangle(0,0,230,230,fill=PANEL,outline="")
        beam=sheet.create_line(0,0,230,0,fill=TEAL,width=3)
        def scan_line(t):
            y=230*t;sheet.coords(cover,0,y,230,230);sheet.coords(beam,0,y,230,y)
            if t>=1:sheet.delete(beam)
        animate(sheet,700,scan_line)
        code=ttk.Entry(win,width=36);code.insert(0,tid);code.configure(state="readonly");code.pack()
        for s in ["Vào "+stamp(t["entered"]),("Vé tháng bao phí" if t["covered"] else cash(t["rate"])+"/giờ"),"Giờ ra "+stamp(t["exited"])]:
            text(win,s).pack(anchor="w")
        if t["fee"] is not None:text(win,"Tổng tiền   "+cash(t["fee"]),13,TEAL,True).pack(anchor="w")
        def save():
            path=filedialog.asksaveasfilename(parent=win,defaultextension=".png",initialfile="Ve-"+t["plate"]+".png")
            if path:qr.save(path)
        button(win,"Lưu vé QR (PNG)",save).pack(fill="x",pady=2)
        def process(action,success=True):
            result=self.api.call(f"/api/tickets/{tid}/"+action,{"success":success} if action=="pay" else {})
            if result.get("paid") is False:messagebox.showinfo("Thanh toán","Giao dịch lỗi. Vé vẫn mở.",parent=win);return
            win.destroy();self.refresh();self.ticket(tid)
        if not t["exited"]:
            if t["quoted"] is None:button(win,"Chốt phí xe ra",lambda:process("quote")).pack(fill="x")
            else:
                button(win,"Xác nhận thanh toán mô phỏng",lambda:process("pay")).pack(fill="x")
                button(win,"Thử giao dịch lỗi",lambda:process("pay",False)).pack(fill="x")
    def scan(self):
        win=tk.Toplevel(self.root);win.title("Quét vé xe ra");win.configure(bg=PANEL,padx=15,pady=15)
        text(win,"Quét bằng đầu đọc USB hoặc nhập mã vé").pack();entry=ttk.Entry(win,width=40);entry.pack(pady=7);entry.focus_set()
        scanner=None;job=None;rejected={}
        def stop_camera():
            nonlocal scanner,job
            if job:
                try:win.after_cancel(job)
                except tk.TclError:pass
                job=None
            # Giữ scanner đã dừng trong self.scanners đến khi luồng kết thúc để shutdown() còn chờ camera giải phóng.
            if scanner is not None:scanner.stop();scanner=None
        def close():
            stop_camera();win.destroy()
        # Đóng cửa sổ chính cũng hủy cửa sổ quét mà không qua close(): <Destroy> bảo đảm camera và vòng hỏi được dừng.
        # So theo tên: khi cả cây bị hủy, tkinter không tra lại được đối tượng nên e.widget chỉ còn là chuỗi tên.
        win.bind("<Destroy>",lambda e:stop_camera() if str(e.widget)==str(win) else None,add="+")
        def accept(value):
            tid=value.strip().removeprefix("PF:");self.api.call("/api/tickets/"+tid);close();self.ticket(tid)
        def typed(_=None):
            # Đầu đọc USB dạng bàn phím gõ mã rồi Enter vào ô này. Vé bị từ chối thì giữ chữ và chọn hết: người gõ tay
            # sửa được, còn lần quét USB tiếp theo gõ đè thay vì nối vào mã cũ.
            try:accept(entry.get())
            except BaseException:
                if entry.winfo_exists():entry.selection_range(0,"end");entry.icursor("end");entry.focus_set()
                raise
        entry.bind("<Return>",typed);button(win,"Mở vé",typed).pack(fill="x")
        preview=tk.Label(win,bg=PANEL);preview.pack()
        status=text(win,"",9,MUTED);status.pack(fill="x")
        def poll():
            nonlocal job
            job=None
            current=scanner
            if current is None:return
            image,events=current.poll()
            if image is not None:
                pic=ImageTk.PhotoImage(Image.fromarray(image),master=win);preview.configure(image=pic);preview.image=pic
            for kind,value in events:
                if kind=="opened":status.config(text="Camera đã sẵn sàng. Đưa mã QR của vé vào khung.")
                elif kind=="error":stop_camera();status.config(text=value);return
                elif kind=="code" and time.monotonic()-rejected.get(value,-10)>=3:
                    try:accept(value);return
                    except ValueError as exc:
                        # Vé không tồn tại hoặc sai: báo ngay, không gọi lại API cho cùng mã trong 3 giây, camera vẫn quét.
                        rejected[value]=time.monotonic();status.config(text="Không mở được vé vừa quét: "+str(exc))
                    except BaseException:
                        # Phiên hết hạn, mất kết nối API…: tắt camera rồi để handle_error báo lỗi, không để camera chạy mồ côi.
                        stop_camera();raise
            if current.alive() and time.monotonic()-current.last_activity>self.CAMERA_STALL:
                stop_camera();status.config(text="Camera không phản hồi. Có thể dùng USB hoặc nhập mã vé.");return
            if current.alive() or events:job=win.after(50,poll)
            else:stop_camera()
        def webcam():
            nonlocal scanner
            if scanner is not None:return
            self.scanners={s for s in self.scanners if s.alive()}
            scanner=CameraScanner(open_camera=self.open_camera,decode=self.decode_ticket).start();self.scanners.add(scanner)
            status.config(text="Đang mở camera…");poll()
        button(win,"Dùng webcam",webcam).pack(fill="x");win.protocol("WM_DELETE_WINDOW",close)
        win.entry,win.status=entry,status
        return win
    def shutdown(self,timeout=2.0):
        """Gọi sau mainloop: dừng mọi camera và chờ có giới hạn để camera được giải phóng. Luồng camera là daemon nên
        một driver treo cũng không giữ tiến trình lại."""
        scanners=list(self.scanners);self.scanners.clear()
        for s in scanners:s.stop()
        deadline=time.monotonic()+timeout
        return all(s.join(max(0,deadline-time.monotonic())) for s in scanners)
    def history(self):
        query=tk.StringVar();search_box=ttk.Entry(self.toolbar,textvariable=query,width=18);search_box.pack(side="left")
        status=ttk.Combobox(self.toolbar,state="readonly",values=TICKET_FILTERS,width=13);status.current(0);status.pack(side="left")
        cols=[("plate","Biển số"),("position","Vị trí"),("start","Giờ vào"),("end","Giờ ra"),("id","Mã vé")]
        visible=[];sel=None
        def filter_rows():
            nonlocal sel
            current=int(datetime.now(VN).timestamp())
            visible[:]=[dict(t,start=stamp(t["entered"]),end=stamp(t["exited"])) for t in self.state["tickets"] if matches_ticket(t,query.get(),status.get(),current)]
            clear(self.body);sel=self.table(self.body,cols,visible,lambda t:self.ticket(t["id"]))
        search_box.bind("<Return>",lambda _:filter_rows());status.bind("<<ComboboxSelected>>",lambda _:filter_rows())
        filter_rows();self.tool("Tìm",filter_rows);self.tool("Mở vé",lambda:self.ticket(sel()["id"]));self.tool("Quét QR",self.scan);self.tool("CSV",lambda:self.export(cols,visible))
    def passes(self):
        cols=[("plate","Biển số"),("start","Từ ngày"),("finish","Đến ngày"),("price","Phí (đ)")]
        cols.append(("status","Hiệu lực"))
        mode=ttk.Combobox(self.toolbar,state="readonly",values=PASS_FILTERS,width=16);mode.current(0);mode.pack(side="left")
        rs=[];sel=None
        def apply_filter(*_):
            nonlocal sel
            data=[dict(p,status=pass_status(p,today())) for p in self.state["passes"]]
            rs[:]=[p for p in data if mode.get()=="Tất cả" or mode.get()==p["status"] or (mode.get()=="Còn hiệu lực" and p["status"]=="Sắp hết hạn")]
            clear(self.body);sel=self.table(self.body,cols,rs)
        mode.bind("<<ComboboxSelected>>",apply_filter);apply_filter()
        def sell(old=None):
            a=max(today(),date.fromisoformat(old["finish"])+timedelta(days=1)) if old else today()
            def save(d):
                self.api.call("/api/passes",dict(d,price=int(d["price"]),lot=self.lid));self.refresh()
            form(self.root,"Thu phí vé tháng",[("plate","Biển số",old["plate"] if old else "",None),("start","Từ ngày (YYYY-MM-DD)",a,None),("finish","Đến hết ngày",a+timedelta(days=29),None),("price","Phí (đồng)",old["price"] if old else 300000,None)],save)
        self.tool("Cấp vé tháng",sell);self.tool("Gia hạn",lambda:sell(sel()));self.tool("CSV",lambda:self.export(cols,rs))
    def events(self):
        cols=[("time","Thời gian"),("actor","Người thao tác"),("action","Sự kiện"),("detail","Chi tiết")]
        rs=[dict(e,time=stamp(e["stamp"])) for e in self.state["events"]];self.table(self.body,cols,rs);self.tool("CSV",lambda:self.export(cols,rs))
    def revenue(self):
        day=tk.StringVar(value=str(today()));ttk.Entry(self.toolbar,textvariable=day,width=13).pack(side="left")
        cols=[("time","Thời điểm"),("plate","Biển số"),("category","Khoản thu"),("amount","Tiền (đ)")];rs=[]
        def load():
            try:d=date.fromisoformat(day.get().strip())
            except ValueError:raise ValueError("Nhập ngày báo cáo theo dạng YYYY-MM-DD, ví dụ 2026-12-09.") from None
            data=self.api.call(f"/api/lots/{self.lid}/revenue?day={d}")
            rs[:]=[dict(r,time=stamp(r["stamp"])) for r in data];clear(self.body)
            total=sum(r["amount"] for r in rs)
            monthly=sum(r["amount"] for r in rs if r["category"]=="Bán vé tháng")
            text(self.body,"Tổng thu   "+cash(total),16,TEAL,True).pack(anchor="w",pady=(8,2))
            text(self.body,f"Vé lượt   {cash(total-monthly)}     ·     Bán vé tháng   {cash(monthly)}",10,MUTED).pack(anchor="w",pady=(0,8))
            self.table(self.body,cols,rs)
        self.tool("Xem ngày",load);self.tool("CSV",lambda:self.export(cols,rs));load()
    def settings(self):
        lot=self.state["lot"];spots=self.state["spots"]
        sel=self.table(self.body,[("name","Mã chỗ"),("kind","Loại xe"),("status","Trạng thái")],[dict(s,status="Tạm ngừng" if s["disabled"] else "Có xe" if s["ticket"] else "Trống") for s in spots])
        def lotform(new):
            def save(d):
                result=self.api.call("/api/lots" if new else f"/api/lots/{self.lid}",dict(d,car=int(d["car"]),bike=int(d["bike"])), "POST" if new else "PUT")
                self.update_lots(result.get("id",self.lid));self.refresh()
            form(self.root,"Cấu hình bãi",[("name","Tên bãi","" if new else lot["name"],None),("car","Giá ô tô/giờ",lot["car"],None),("bike","Giá xe máy/giờ",lot["bike"],None)],save)
        def spot(d):self.api.call(f"/api/lots/{self.lid}/spots",d);self.refresh()
        def toggle():
            s=sel();self.api.call(f'/api/spots/{s["id"]}',{"enabled":bool(s["disabled"])},"PUT");self.refresh()
        self.tool("Thêm bãi",lambda:lotform(True));self.tool("Sửa giá / tên",lambda:lotform(False));self.tool("Thêm chỗ",lambda:form(self.root,"Thêm vị trí",[("name","Mã vị trí","",None),("kind","Loại xe","Ô tô",["Ô tô","Xe máy"])],spot));self.tool("Tạm ngừng / mở lại",toggle)
    def users(self):
        cols=[("login","Tên đăng nhập"),("role","Vai trò"),("status","Trạng thái")]
        rs=[dict(u,status="Đang hoạt động" if u["enabled"] else "Đã khóa") for u in self.api.call("/api/users")]
        sel=self.table(self.body,cols,rs)
        def add(d):self.api.call("/api/users",d);self.refresh()
        def toggle():
            u=sel();self.api.call(f'/api/users/{u["id"]}',{"enabled":not u["enabled"]},"PUT");self.refresh()
        self.tool("Tạo tài khoản",lambda:form(self.root,"Tài khoản mới",[("login","Tên đăng nhập","",None),("password","Mật khẩu (ít nhất 10 ký tự)","","password"),("role","Vai trò","staff",["staff","admin"])],add))
        def role():
            u=sel()
            def save(d):
                self.api.call(f'/api/users/{u["id"]}/role',d,"PUT");self.refresh()
            form(self.root,"Đổi vai trò · "+u["login"],[("role","Vai trò",u["role"],["staff","admin"])],save)
        self.tool("Đổi vai trò",role);self.tool("Khóa / mở lại",toggle);self.tool("CSV",lambda:self.export(cols,rs))
    def kiosk(self):
        self.root.attributes("-fullscreen",True);self.root.bind("<Escape>",lambda _:self.root.destroy())
        p=card(self.root);p.configure(padding=(40,30));p.place(relx=.5,rely=.5,anchor="center")
        brand(p).pack(anchor="w");text(p,"Xin chào! Hãy bắt đầu lượt gửi xe",21,bold=True).pack(anchor="w",pady=(15,8))
        steps=Stepper(p,["Chọn bãi","Biển số","Loại xe","Chờ cấp vé"]);steps.pack(pady=(0,10))
        lots={x["name"]:x["id"] for x in self.api.call("/api/kiosk/lots")}
        text(p,"Bãi đỗ",color=MUTED).pack(anchor="w",pady=(0,2))
        box=ttk.Combobox(p,values=list(lots),state="readonly",width=34);box.current(0);box.pack(fill="x")
        text(p,"Biển số xe",color=MUTED).pack(anchor="w",pady=(12,2));plate=ttk.Entry(p);plate.pack(fill="x");plate.focus_set()
        text(p,"Loại xe",color=MUTED).pack(anchor="w",pady=(12,2))
        kind=ttk.Combobox(p,values=["Ô tô","Xe máy"],state="readonly");kind.current(0);kind.pack(fill="x",pady=(0,10))
        for widget,index in ((box,0),(plate,1),(kind,2)):widget.bind("<FocusIn>",lambda _,i=index:steps.go(i),add="+")
        scene=ArrivalCheck(p);scene.pack(pady=(0,4))
        status=text(p,"",11,TEAL,True);status.pack(fill="x")
        def submit():
            r=self.api.call("/api/kiosk/requests",dict(lot=lots[box.get()],plate=plate.get(),kind=kind.get()))
            steps.go(3);scene.play()
            status.config(text=f'Yêu cầu #{r["id"]} đã gửi. Vui lòng chờ nhân viên cấp vé.');plate.delete(0,"end")
        button(p,"Gửi yêu cầu vào bãi",submit,True).pack(fill="x");text(p,"Esc để đóng kiosk",9,MUTED).pack(anchor="w",pady=6)

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--kiosk",action="store_true");args=parser.parse_args()
    root=tk.Tk()
    app=None
    try:app=App(root,args.kiosk);root.mainloop()
    except (ValueError,requests.RequestException) as exc:messagebox.showerror("ParkFlow",str(exc));root.destroy()
    finally:
        if app is not None:app.shutdown()
