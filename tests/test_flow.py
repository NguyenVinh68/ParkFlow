"""Integration tests drive the actual FastAPI ASGI router and a disposable SQLite database."""
import asyncio
import csv
import gc
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
import weakref
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from unittest.mock import patch

from parkflow import backend as api

# Mẫu vé giả lập (cùng định dạng secrets.token_urlsafe(20)) mà cv2.QRCodeDetector mặc định bỏ sót ở ít nhất một
# dạng ảnh với OpenCV 4.14: ảnh 370 px của nút "Lưu vé QR", ảnh 230 px trên cửa sổ vé, hoặc ảnh vé đó trong khung
# webcam 640×480. Tìm bằng cách quét 10.000 mã sinh từ random.Random(1..4).
MISSED_TOKENS=["SGNSp45QtWF1xxjBbBiyNAhcuPg","ZilSXT4lCGsOsrdeMeFrZlvzkRM","cBobMfWru7PpPlKJTHFYpT7CSPg",
               "_-6NjpoAmxnKJgtXjV4XghYfVHg","BxDRplQV9dczDken0Kd2kEx8oPE","lAOc6th3UICf_QrYDxW8AoUdxto",
               "XxUxealSZphkjjA-5JRhf9BGitM"]
def ticket_images(value):
    """Ba dạng ảnh mà máy quét gặp: PNG đã lưu, ảnh trên cửa sổ vé, và ảnh đó trong một khung webcam có nhiễu."""
    import cv2,numpy,qrcode
    from PIL import Image
    full=qrcode.make(value).convert("RGB");shown=full.resize((230,230),Image.Resampling.NEAREST)
    frame=numpy.clip(numpy.random.default_rng(7).normal(150,12,(480,640,3)),0,255).astype(numpy.uint8)
    frame[125:355,205:435]=cv2.cvtColor(numpy.asarray(shown),cv2.COLOR_RGB2BGR)
    return {"png_370":numpy.asarray(full),"window_230":numpy.asarray(shown),"webcam_640":frame}

class LocalAPI:
    def __init__(self): self.token=""
    def response(self,path,data=None,method=None):
        async def send_request():
            url=urlsplit(path);body=json.dumps(data).encode() if data is not None else b""
            headers=[(b"content-type",b"application/json")]
            if self.token:headers.append((b"authorization",("Bearer "+self.token).encode()))
            scope={"type":"http","http_version":"1.1","method":method or ("POST" if data is not None else "GET"),"scheme":"http","path":url.path,"raw_path":url.path.encode(),"query_string":url.query.encode(),"headers":headers,"server":("test",80),"client":("test",1),"root_path":""}
            messages=[]
            async def receive():return {"type":"http.request","body":body,"more_body":False}
            async def send(message):messages.append(message)
            await api.app(scope,receive,send)
            return messages[0]["status"],json.loads(b"".join(m.get("body",b"") for m in messages[1:]))
        return asyncio.run(send_request())
    def call(self,path,data=None,method=None):
        status,result=self.response(path,data,method)
        if status>=400:raise ValueError(f"{status}: {result}")
        return result

class Base(unittest.TestCase):
    """Dữ liệu thử tách biệt: SQLite tạm, tài khoản owner/staff giả, gọi thẳng ASGI app (không mở cổng mạng)."""
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.addCleanup(self.dir.cleanup)
        self.old=api.DB;api.DB=Path(self.dir.name)/"park.sqlite3";self.addCleanup(setattr,api,"DB",self.old);api.init()
        self.a=LocalAPI();self.s=LocalAPI();self.k=LocalAPI()
        cred={"login":"owner","password":"test-password-owner"}
        self.a.call("/api/setup",cred)
        self.a.token=self.a.call("/api/login",cred)["token"]
        staff={"login":"staff","password":"test-password-staff"}
        self.a.call("/api/users",dict(staff,role="staff"));self.s.token=self.s.call("/api/login",staff)["token"]
        self.vehicle=dict(lot=1,plate="30A-123.45",kind="Ô tô")
    def new_tk(self):
        """Tạo Tk và hủy nó trên chính luồng đã tạo ra nó khi bài test kết thúc.
        root.destroy() chưa giải phóng interpreter: App, widget và callback tạo chu trình tham chiếu, còn mỗi
        lệnh `after` đang chờ giữ callback Python bên trong Tcl. Nếu để GC tự dọn sau này, việc dọn có thể rơi
        vào luồng phụ (ThreadPoolExecutor của test_simultaneous_spot) và Tcl dừng tiến trình với
        "Tcl_AsyncDelete: async handler deleted by the wrong thread"."""
        import tkinter as tk
        root=tk.Tk();ref=weakref.ref(root)
        def close():
            r=ref()
            if r is not None and self.tk_alive(r):
                # Hủy hẹn giờ ở tầng Tcl; destroy() sẽ xóa các lệnh Python mà widget đã đăng ký.
                for job in r.tk.splitlist(r.tk.call("after","info")):r.tk.call("after","cancel",job)
                r.destroy()
            del r
            gc.collect()
            self.assertIsNone(ref(),"Tk chưa được giải phóng trên luồng chính")
        self.addCleanup(close)
        return root
    @staticmethod
    def tk_alive(root):
        """Sai khi chính bài test đã hủy root (ví dụ mô phỏng đóng cửa sổ chính)."""
        import tkinter as tk
        try:return bool(int(root.tk.call("winfo","exists",".")))
        except tk.TclError:return False
class Flow(Base):
    def test_kiosk_retry_and_full_lot(self):
        first=self.k.call("/api/kiosk/requests",self.vehicle)
        self.assertEqual(first,self.k.call("/api/kiosk/requests",self.vehicle))
        for s in self.a.call("/api/lots/1/state")["spots"]:
            if s["kind"]=="Ô tô":self.a.call(f'/api/spots/{s["id"]}',{"enabled":False},"PUT")
        self.assertEqual(self.k.response("/api/kiosk/requests",dict(self.vehicle,plate="30A99999"))[0],409)

    def test_rate_change_trace_and_snapshot(self):
        tid=self.s.call("/api/entry",dict(self.vehicle,spot=1))["id"]
        self.a.call("/api/lots/1",dict(name="Trung Tâm",car=19000,bike=6000),"PUT")
        events=self.a.call("/api/lots/1/state")["events"]
        self.assertTrue(any(e["actor"]=="owner" and "15000" in e["detail"] and "19000" in e["detail"] for e in events))
        self.assertEqual(self.s.call("/api/tickets/"+tid)["rate"],15000)

    def test_payment_trace_records_position(self):
        tid=self.s.call("/api/entry",dict(self.vehicle,spot=1))["id"]
        self.s.call("/api/tickets/"+tid+"/quote",{});self.s.call("/api/tickets/"+tid+"/pay",dict(success=True))
        log=self.a.call("/api/lots/1/state")["events"]
        self.assertIn("A-01",next(e["detail"] for e in log if e["action"]=="Xe ra"))

    def test_permissions(self):
        self.assertNotIn("receipts",self.s.call("/api/lots/1/overview"))
        self.assertEqual(self.a.call("/api/lots/1/overview")["receipts"],{"total":0,"n":0})
        self.assertEqual(self.k.response("/api/lots/1/state")[0],401)
        for path in ("/api/users","/api/lots/1/revenue?day=2026-12-09"):
            self.assertEqual(self.s.response(path)[0],403)
        self.assertEqual(self.s.response("/api/lots",dict(name="X",car=1,bike=1))[0],403)
        self.assertEqual(self.a.response("/api/users/1",dict(enabled=False),"PUT")[0],400)
        self.assertEqual(self.a.response("/api/users/1/role",dict(role="staff"),"PUT")[0],400)
        self.assertEqual(self.s.response("/api/users/2/role",dict(role="admin"),"PUT")[0],403)
        self.a.call("/api/users/2",dict(enabled=False),"PUT");self.assertEqual(self.s.response("/api/lots/1/state")[0],401)
        self.a.call("/api/users/2",dict(enabled=True),"PUT");self.assertEqual(self.s.response("/api/lots/1/state")[0],401)
    def test_kiosk_qr_and_payment(self):
        import cv2,numpy,qrcode
        initial=1800000000
        req=self.k.call("/api/kiosk/requests",self.vehicle)["id"]
        with patch.object(api,"now",return_value=initial):
            t=self.s.call("/api/entry",dict(self.vehicle,spot=3,request_id=req))["id"]
        from parkflow.desktop import ticket_qr
        for kind,image in ticket_images("PF:"+t).items():
            with self.subTest(kind):self.assertEqual(ticket_qr(image),"PF:"+t)
        code=ticket_qr(ticket_images("PF:"+t)["window_230"])
        path="/api/tickets/"+code[3:];self.assertEqual(self.s.call(path)["position"],"A-03")
        state=self.s.call("/api/lots/1/state");self.assertEqual(state["requests"],[])
        self.assertEqual(self.s.response("/api/entry",dict(self.vehicle,spot=4))[0],409)
        with patch.object(api,"now",return_value=initial+10800):
            self.assertEqual(self.s.call(path+"/quote",{})["fee"],45000)
            self.assertFalse(self.s.call(path+"/pay",{"success":False})["paid"])
        with patch.object(api,"now",return_value=initial+10900):
            self.assertEqual(self.s.call(path+"/quote",{})["fee"],45000)
            for _ in range(2):self.assertTrue(self.s.call(path+"/pay",dict(success=True))["paid"])
        report=self.a.call("/api/lots/1/revenue?day="+api.local_day(initial+10900))
        self.assertEqual([r["amount"] for r in report],[45000])
        self.assertFalse(self.s.call(path)["exited"] is None)
        api.init();self.assertEqual(self.s.call(path)["fee"],45000)
    def test_qr_reader_samples_wrong_codes_and_blank_images(self):
        import numpy
        from parkflow.desktop import decode_qr,ticket_qr
        for token in MISSED_TOKENS:
            for kind,image in ticket_images("PF:"+token).items():
                with self.subTest(token=token,kind=kind):self.assertEqual(ticket_qr(image),"PF:"+token)
        # QR hợp lệ nhưng không phải vé ParkFlow: đọc được nội dung nhưng máy quét không nhận.
        for other in ("https://example.test/PF:abc","pf:"+MISSED_TOKENS[0],MISSED_TOKENS[0]):
            with self.subTest(other=other):
                image=ticket_images(other)["window_230"]
                self.assertEqual(decode_qr(image),other);self.assertEqual(ticket_qr(image),"")
        noise=numpy.random.default_rng(3).integers(0,256,(480,640,3),dtype=numpy.uint8)
        for name,image in (("trắng",numpy.full((480,640,3),255,numpy.uint8)),("đen",numpy.zeros((480,640),numpy.uint8)),
                           ("nhiễu",noise),("rỗng",numpy.zeros((0,0,3),numpy.uint8)),("None",None)):
            with self.subTest(name):self.assertEqual(ticket_qr(image),"")
    def test_simultaneous_spot(self):
        def enter(p):return self.s.response("/api/entry",dict(self.vehicle,spot=2,plate=p))[0]
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(enter,["30A43210","30A32109"])),[200,409])
    def test_monthly_and_config(self):
        d=api.local_day(api.now())
        self.s.call("/api/passes",dict(lot=1,plate=self.vehicle["plate"],start=d,finish=d,price=300000))
        self.assertEqual(self.s.response("/api/passes",dict(lot=1,plate=self.vehicle["plate"],start=d,finish=d,price=3))[0],400)
        tid=self.s.call("/api/entry",dict(self.vehicle,spot=1))["id"]
        self.assertEqual(self.s.call("/api/tickets/"+tid+"/quote",{})["fee"],0)
        self.assertEqual(self.a.response("/api/spots/1",{"enabled":False},"PUT")[0],400)
        lot=self.a.call("/api/lots",dict(name="Bãi Tây",car=18000,bike=6000))["id"]
        self.a.call(f"/api/lots/{lot}/spots",dict(name="B1",kind="Xe máy"))
        self.assertEqual(len(self.a.call(f"/api/lots/{lot}/state")["spots"]),1)
    def test_native_windows(self):
        import tkinter as tk
        from parkflow.desktop import App
        root=self.new_tk();app=App(root,api=self.a)
        self.a.token=self.a.call("/api/login",dict(login="owner",password="test-password-owner"))["token"]
        app.role="admin";app.login="owner";app.shell()
        for page in ("Sơ đồ vị trí","Yêu cầu kiosk","Phương tiện & vé","Vé tháng","Lịch sử","Doanh thu","Cấu hình bãi","Quản trị tài khoản","Tổng quan"):
            app.render(page);root.update();self.assertTrue(app.body.winfo_children(),page)
        dest=str(Path(self.dir.name)/"test.csv")
        with patch("parkflow.desktop.filedialog.asksaveasfilename",return_value=dest):app.export([("plate","Biển số")],[{"plate":"30A12345"}])
        self.assertEqual(list(csv.reader(io.StringIO(Path(dest).read_text(encoding="utf-8-sig"))))[1],["30A12345"])
        if app.job:root.after_cancel(app.job)
        k=tk.Toplevel(root);App(k,kiosk=True,api=self.k);root.update();self.assertTrue(k.winfo_children())

    def test_overview_poll_keeps_window_responsive(self):
        import tkinter as tk
        from threading import Event
        from parkflow.desktop import App
        root=self.new_tk()
        app=App(root,api=self.a)
        self.a.token=self.a.call("/api/login",dict(login="owner",password="test-password-owner"))["token"]
        app.login="owner";app.role="admin";app.shell()
        root.after_cancel(app.job)
        before=app.body.winfo_children()
        gate=Event();ticks=[];finished=Event()
        def delayed(path):
            if not gate.wait(2):raise AssertionError("Giao diện bị chặn")
            finished.set()
            return app.state.copy()
        with patch.object(app.api,"call",side_effect=delayed):
            app.poll_overview()
            root.after(15,lambda:(ticks.append(True),gate.set()))
            root.after(250,root.quit);root.mainloop()
        self.assertTrue(ticks and finished.is_set())
        self.assertEqual(before,app.body.winfo_children())
        root.after_cancel(app.job)

if __name__=="__main__":unittest.main()
