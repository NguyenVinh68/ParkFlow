"""Integration tests drive the actual FastAPI ASGI router and a disposable SQLite database."""
import asyncio
import csv
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from unittest.mock import patch

from parkflow import backend as api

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

class Flow(unittest.TestCase):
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
        image=numpy.asarray(qrcode.make("PF:"+t).convert("RGB"))
        code=cv2.QRCodeDetector().detectAndDecode(image)[0];self.assertEqual(code,"PF:"+t)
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
        root=tk.Tk();self.addCleanup(root.destroy);app=App(root,api=self.a)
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
        root=tk.Tk();self.addCleanup(root.destroy)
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

