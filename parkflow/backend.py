from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from typing import Literal
from .runtime import service_id
INSTALLATION=service_id()

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("PARKFLOW_DB", ROOT.parent / "data" / "parkflow.sqlite3"))
VN = timezone(timedelta(hours=7))
KEY = ""
def now(): return int(time.time())
def local_day(stamp): return datetime.fromtimestamp(stamp, VN).date().isoformat()
def fail(msg, status=400): raise HTTPException(status, msg)

@contextmanager
def db(write=False):
    cx = sqlite3.connect(DB, timeout=8, isolation_level=None)
    cx.row_factory = sqlite3.Row
    try:
        cx.execute("PRAGMA foreign_keys=ON")
        cx.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield cx
        cx.commit()
    except sqlite3.IntegrityError as exc:
        cx.rollback()
        raise HTTPException(409, "Dữ liệu trùng, chỗ đã có xe hoặc mục liên kết không tồn tại.") from exc
    finally:
        cx.close()

def rows(cx, sql, args=()): return [dict(row) for row in cx.execute(sql, args)]
def one(cx, sql, args=()):
    row = cx.execute(sql,args).fetchone()
    if row is None: fail("Không tìm thấy dữ liệu.",404)
    return dict(row)

def init():
    global KEY
    DB.parent.mkdir(parents=True, exist_ok=True)
    cx=sqlite3.connect(DB)
    try:
        cx.execute("PRAGMA journal_mode=WAL")
        cx.executescript((ROOT/"schema.sql").read_text(encoding="utf-8"))
    finally: cx.close()
    with db(True) as cx:
        cx.execute("INSERT OR IGNORE INTO settings VALUES ('jwt',?)",(secrets.token_hex(48),))
        KEY=one(cx,"SELECT value FROM settings WHERE key='jwt'")["value"]
        if not cx.execute("SELECT 1 FROM lots").fetchone():
            cx.execute("INSERT INTO lots VALUES (1,'Bãi Trung Tâm',15000,5000)")
            for kind,prefix,count in [('Ô tô','A',12),('Xe máy','B',8)]:
                cx.executemany("INSERT INTO spots(lot,name,kind) VALUES(1,?,?)",[(f"{prefix}-{i:02d}",kind) for i in range(1,count+1)])
@asynccontextmanager
async def lifespan(app):
    init()
    yield
app=FastAPI(title="ParkFlow",lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)

class Credentials(BaseModel):
    login:str=Field(min_length=1,max_length=40)
    password:str=Field(min_length=1,max_length=160)
class NewUser(Credentials):
    role:Literal['admin','staff']='staff'
class Toggle(BaseModel):
    enabled:bool
class RoleChange(BaseModel):
    role:Literal['admin','staff']
class Lot(BaseModel):
    name:str=Field(min_length=1,max_length=80)
    car:int=Field(ge=0,le=100000000)
    bike:int=Field(ge=0,le=100000000)
class Spot(BaseModel):
    name:str=Field(min_length=1,max_length=20)
    kind:Literal['Ô tô','Xe máy']
class Arrival(BaseModel):
    lot:int
    plate:str=Field(max_length=24)
    kind:Literal['Ô tô','Xe máy']
class Entry(Arrival):
    spot:int
    request_id:int|None=None
class Pass(BaseModel):
    lot:int
    plate:str=Field(max_length=24)
    start:date
    finish:date
    price:int=Field(ge=0,le=100000000)
class Payment(BaseModel):
    success:bool

def plate(raw):
    p=re.sub(r"[\s.\-]","",raw.upper())
    if not re.fullmatch(r"[0-9]{2}[A-Z][A-Z0-9]{4,8}",p): fail("Biển số không hợp lệ.")
    return p
def password_hash(password,salt):
    return hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),350000).hex()
def create_user(cx,data):
    name=data.login.strip()
    if len(name)<3 or len(data.password)<10: fail("Tên đăng nhập cần ít nhất 3 ký tự, mật khẩu ít nhất 10 ký tự.")
    salt=secrets.token_hex(16)
    cx.execute("INSERT INTO users(login,hash,role) VALUES(?,?,?)",(name,salt+":"+password_hash(data.password,salt),data.role))
def current(authorization:str|None=Header(None)):
    try:
        if not authorization or not authorization.startswith("Bearer "): raise ValueError()
        payload=jwt.decode(authorization[7:],KEY,algorithms=["HS256"],options={"require":["exp","sub","ver"]})
        with db() as cx: user=cx.execute("SELECT id,login,role,enabled,version FROM users WHERE id=?",(int(payload["sub"]),)).fetchone()
        if user is None or not user["enabled"] or user["version"]!=payload["ver"]: raise ValueError()
        return dict(user)
    except (ValueError,jwt.PyJWTError,KeyError): fail("Phiên đăng nhập không hợp lệ.",401)
def admin(user=Depends(current)):
    if user["role"]!="admin": fail("Cần quyền quản trị viên.",403)
    return user
def event(cx,user,action,detail,lot=None):
    cx.execute("INSERT INTO events(lot,stamp,actor,action,detail) VALUES(?,?,?,?,?)",(lot,now(),user,action,detail))
@app.get("/health")
def health():
    with db() as cx: return {"service":"ParkFlow","installation":INSTALLATION,"ok":True,"setup":not bool(cx.execute("SELECT 1 FROM users").fetchone())}
@app.post("/api/setup")
def setup(data:Credentials):
    with db(True) as cx:
        if cx.execute("SELECT 1 FROM users").fetchone(): fail("Quản trị viên đã được khởi tạo.",409)
        create_user(cx,NewUser(**data.model_dump(),role="admin"))
    return {"ok":True}
@app.post("/api/login")
def login(data:Credentials):
    with db() as cx: u=cx.execute("SELECT * FROM users WHERE login=? AND enabled=1",(data.login.strip(),)).fetchone()
    if u:
        salt,digest=u["hash"].split(":")
        if hmac.compare_digest(digest,password_hash(data.password,salt)):
            return {"token":jwt.encode({"sub":str(u["id"]),"ver":u["version"],"exp":now()+8*3600},KEY,algorithm="HS256"),"role":u["role"],"login":u["login"]}
    fail("Sai tài khoản, mật khẩu hoặc tài khoản đã bị khóa.",401)
@app.get("/api/users")
def users(u=Depends(admin)):
    with db() as cx: return rows(cx,"SELECT id,login,role,enabled FROM users ORDER BY login")
@app.post("/api/users")
def add_user(data:NewUser,u=Depends(admin)):
    with db(True) as cx:
        create_user(cx,data)
        event(cx,u["login"],"Tạo tài khoản",data.login)
    return {"ok":True}
@app.put("/api/users/{uid}")
def set_user(uid:int,data:Toggle,u=Depends(admin)):
    with db(True) as cx:
        one(cx,"SELECT id FROM users WHERE id=?",(uid,))
        if uid==u["id"] and not data.enabled: fail("Không thể tự khóa tài khoản.")
        cx.execute("UPDATE users SET enabled=?, version=version+1 WHERE id=?",(data.enabled,uid))
        event(cx,u["login"],"Cập nhật tài khoản",str(uid))
    return {"ok":True}
@app.put("/api/users/{uid}/role")
def change_role(uid:int,data:RoleChange,u=Depends(admin)):
    with db(True) as cx:
        target=one(cx,"SELECT login,role FROM users WHERE id=?",(uid,))
        if uid==u["id"] and data.role!="admin": fail("Không thể tự bỏ quyền quản trị.")
        if target["role"]!=data.role:
            cx.execute("UPDATE users SET role=?,version=version+1 WHERE id=?",(data.role,uid))
            event(cx,u["login"],"Đổi vai trò",target["login"]+" · "+data.role)
    return {"ok":True}
@app.get("/api/kiosk/lots")
def public_lots():
    with db() as cx: return rows(cx,"SELECT id,name,car,bike FROM lots ORDER BY name")
@app.post("/api/kiosk/requests")
def request_slot(data:Arrival):
    p=plate(data.plate)
    with db(True) as cx:
        one(cx,"SELECT id FROM lots WHERE id=?",(data.lot,))
        if cx.execute("SELECT 1 FROM tickets WHERE plate=? AND exited IS NULL",(p,)).fetchone(): fail("Xe đang có vé mở.",409)
        pending=cx.execute("SELECT id,lot,kind FROM arrivals WHERE plate=? AND state='pending'",(p,)).fetchone()
        if pending:
            if pending["lot"]==data.lot and pending["kind"]==data.kind:return {"id":pending["id"]}
            fail("Biển số đã có yêu cầu chờ với bãi hoặc loại xe khác.",409)
        available=cx.execute("SELECT 1 FROM spots s WHERE s.lot=? AND s.kind=? AND s.disabled=0 AND NOT EXISTS (SELECT 1 FROM tickets t WHERE t.spot=s.id AND t.exited IS NULL) LIMIT 1",(data.lot,data.kind)).fetchone()
        if not available:fail("Bãi hiện hết chỗ phù hợp. Vui lòng chọn bãi khác hoặc thử lại sau.",409)
        rid=cx.execute("INSERT INTO arrivals(lot,plate,kind,created) VALUES(?,?,?,?)",(data.lot,p,data.kind,now())).lastrowid
        event(cx,"Kiosk","Yêu cầu vào bãi",p,data.lot)
    return {"id":rid}
@app.post("/api/requests/{rid}/reject")
def reject(rid:int,u=Depends(current)):
    with db(True) as cx:
        r=one(cx,"SELECT * FROM arrivals WHERE id=? AND state='pending'",(rid,))
        cx.execute("UPDATE arrivals SET state='rejected' WHERE id=?",(rid,))
        event(cx,u["login"],"Từ chối yêu cầu",r["plate"],r["lot"])
    return {"ok":True}
@app.post("/api/entry")
def entry(data:Entry,u=Depends(current)):
    p=plate(data.plate)
    with db(True) as cx:
        s=one(cx,"SELECT s.*, l.car,l.bike FROM spots s JOIN lots l ON s.lot=l.id WHERE s.id=? AND s.lot=?",(data.spot,data.lot))
        if s["disabled"] or s["kind"]!=data.kind: fail("Vị trí tạm ngừng hoặc sai loại xe.")
        if cx.execute("SELECT 1 FROM tickets WHERE spot=? AND exited IS NULL",(data.spot,)).fetchone():fail("Chỗ vừa có xe. Hãy làm mới sơ đồ và chọn vị trí khác.",409)
        if cx.execute("SELECT 1 FROM tickets WHERE plate=? AND exited IS NULL",(p,)).fetchone():fail("Biển số này đang có vé mở. Hãy tra cứu vé hiện tại.",409)
        if data.request_id:
            one(cx,"SELECT id FROM arrivals WHERE id=? AND lot=? AND plate=? AND kind=? AND state='pending'",(data.request_id,data.lot,p,data.kind))
        stamp=now(); day=local_day(stamp)
        covered=cx.execute("SELECT 1 FROM passes WHERE plate=? AND lot=? AND start<=? AND finish>=?",(p,data.lot,day,day)).fetchone()
        token=secrets.token_urlsafe(20)
        cx.execute("INSERT INTO tickets(id,spot,plate,entered,rate,covered) VALUES(?,?,?,?,?,?)",(token,data.spot,p,stamp,s["car" if data.kind=="Ô tô" else "bike"],int(bool(covered))))
        cx.execute("UPDATE arrivals SET state=CASE WHEN lot=? AND kind=? THEN 'approved' ELSE 'cancelled' END WHERE plate=? AND state='pending'",(data.lot,data.kind,p))
        event(cx,u["login"],"Xe vào",p+" · "+s["name"],data.lot)
    return {"id":token}
TICKET_SQL="SELECT t.*,s.lot,s.name AS position,s.kind FROM tickets t JOIN spots s ON t.spot=s.id"
@app.get("/api/tickets/{tid}")
def ticket(tid:str,u=Depends(current)):
    with db() as cx: return one(cx,TICKET_SQL+" WHERE t.id=?",(tid,))
@app.post("/api/tickets/{tid}/quote")
def quote(tid:str,u=Depends(current)):
    with db(True) as cx:
        t=one(cx,TICKET_SQL+" WHERE t.id=?",(tid,))
        if t["exited"] is not None: fail("Vé đã đóng.")
        if t["quoted"] is None:
            stamp=now(); fee=0 if t["covered"] else max(1,(stamp-t["entered"]+3599)//3600)*t["rate"]
            cx.execute("UPDATE tickets SET fee=?,quoted=? WHERE id=?",(fee,stamp,tid))
            event(cx,u["login"],"Chốt phí",t["plate"],t["lot"])
        return one(cx,TICKET_SQL+" WHERE t.id=?",(tid,))
@app.post("/api/tickets/{tid}/pay")
def pay(tid:str,data:Payment,u=Depends(current)):
    with db(True) as cx:
        t=one(cx,TICKET_SQL+" WHERE t.id=?",(tid,))
        if t["quoted"] is None: fail("Cần chốt phí trước.")
        if t["exited"] is not None: return {"paid":True}
        if data.success: cx.execute("UPDATE tickets SET exited=? WHERE id=?",(now(),tid))
        event(cx,u["login"],"Xe ra" if data.success else "Thanh toán lỗi",f'{t["plate"]} · {t["position"]} · {t["fee"]} đ',t["lot"])
    return {"paid":data.success}
@app.post("/api/passes")
def sell(data:Pass,u=Depends(current)):
    p=plate(data.plate);a=data.start.isoformat();b=data.finish.isoformat()
    if b<a: fail("Khoảng hiệu lực không hợp lệ.")
    with db(True) as cx:
        if cx.execute("SELECT 1 FROM passes WHERE lot=? AND plate=? AND start<=? AND finish>=?",(data.lot,p,b,a)).fetchone(): fail("Trùng thời hạn vé tháng.")
        cx.execute("INSERT INTO passes(lot,plate,start,finish,price,sold) VALUES(?,?,?,?,?,?)",(data.lot,p,a,b,data.price,now()))
        event(cx,u["login"],"Thu vé tháng",p,data.lot)
    return {"ok":True}
@app.post("/api/lots")
def add_lot(data:Lot,u=Depends(admin)):
    if not data.name.strip(): fail("Nhập tên bãi.")
    with db(True) as cx: lid=cx.execute("INSERT INTO lots(name,car,bike) VALUES(?,?,?)",(data.name.strip(),data.car,data.bike)).lastrowid
    return {"id":lid}
@app.put("/api/lots/{lid}")
def edit_lot(lid:int,data:Lot,u=Depends(admin)):
    if not data.name.strip(): fail("Nhập tên bãi.")
    with db(True) as cx:
        previous=one(cx,"SELECT * FROM lots WHERE id=?",(lid,))
        cx.execute("UPDATE lots SET name=?,car=?,bike=? WHERE id=?",(data.name.strip(),data.car,data.bike,lid))
        event(cx,u["login"],"Cập nhật bãi",f'{previous["name"]} → {data.name.strip()} · Ô tô {previous["car"]} → {data.car} · Xe máy {previous["bike"]} → {data.bike}',lid)
    return {"ok":True}
@app.post("/api/lots/{lid}/spots")
def add_spot(lid:int,data:Spot,u=Depends(admin)):
    if not data.name.strip(): fail("Nhập mã chỗ.")
    with db(True) as cx: cx.execute("INSERT INTO spots(lot,name,kind) VALUES(?,?,?)",(lid,data.name.strip().upper(),data.kind))
    return {"ok":True}
@app.put("/api/spots/{sid}")
def toggle_spot(sid:int,data:Toggle,u=Depends(admin)):
    with db(True) as cx:
        spot=one(cx,"SELECT lot,name,disabled FROM spots WHERE id=?",(sid,))
        if not data.enabled and cx.execute("SELECT 1 FROM tickets WHERE spot=? AND exited IS NULL",(sid,)).fetchone(): fail("Chỗ đang có xe.")
        cx.execute("UPDATE spots SET disabled=? WHERE id=?",(not data.enabled,sid))
        if bool(spot["disabled"])==data.enabled:
            event(cx,u["login"],"Mở lại vị trí" if data.enabled else "Tạm ngừng vị trí",spot["name"],spot["lot"])
    return {"ok":True}
@app.get("/api/lots/{lid}/state")
def state(lid:int,u=Depends(current)):
    with db() as cx:
        return {"lot":one(cx,"SELECT * FROM lots WHERE id=?",(lid,)),
                "spots":rows(cx,"SELECT s.*,t.id ticket,t.plate FROM spots s LEFT JOIN tickets t ON s.id=t.spot AND t.exited IS NULL WHERE s.lot=? ORDER BY s.kind,s.name",(lid,)),
                "tickets":rows(cx,TICKET_SQL+" WHERE s.lot=? ORDER BY entered DESC",(lid,)),
                "passes":rows(cx,"SELECT * FROM passes WHERE lot=? ORDER BY sold DESC",(lid,)),
                "requests":rows(cx,"SELECT * FROM arrivals WHERE lot=? AND state='pending' ORDER BY created",(lid,)),
                "events":rows(cx,"SELECT * FROM events WHERE lot=? ORDER BY id DESC",(lid,))}

@app.get("/api/lots/{lid}/overview")
def overview(lid:int,u=Depends(current)):
    with db() as cx:
        summary={
            "lot":one(cx,"SELECT * FROM lots WHERE id=?",(lid,)),
            "spots":rows(cx,"SELECT s.*,t.id ticket,t.plate FROM spots s LEFT JOIN tickets t ON t.spot=s.id AND t.exited IS NULL WHERE s.lot=? ORDER BY s.kind,s.name",(lid,)),
            "request_count":one(cx,"SELECT COUNT(*) n FROM arrivals WHERE lot=? AND state='pending'",(lid,))["n"],
            "events":rows(cx,"SELECT * FROM events WHERE lot=? AND action IN ('Xe vào','Xe ra') ORDER BY stamp DESC,id DESC LIMIT 12",(lid,))
        }
        if u["role"]=="admin":
            start=int(datetime.fromtimestamp(now(),VN).replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
            summary["receipts"]=one(cx,"""SELECT coalesce(sum(amount),0) total,count(*) n FROM (
                SELECT fee amount FROM tickets JOIN spots ON spots.id=tickets.spot WHERE lot=? AND exited>=? AND exited<?
                UNION ALL SELECT price FROM passes WHERE lot=? AND sold>=? AND sold<?)""",(lid,start,start+86400,lid,start,start+86400))
        return summary
@app.get("/api/lots/{lid}/revenue")
def revenue(lid:int,day:date,u=Depends(admin)):
    start=int(datetime.combine(day,datetime.min.time(),tzinfo=VN).timestamp())
    with db() as cx:
        return rows(cx,"SELECT * FROM (SELECT exited stamp,plate,CASE covered WHEN 1 THEN 'Vé tháng bao phí' ELSE 'Vé lượt' END category,fee amount FROM tickets JOIN spots ON spot=spots.id WHERE lot=? UNION ALL SELECT sold,plate,'Bán vé tháng',price FROM passes WHERE lot=?) WHERE stamp>=? AND stamp<? ORDER BY stamp DESC",(lid,lid,start,start+86400))

