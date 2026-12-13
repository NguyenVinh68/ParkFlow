"""Màn hình quét vé với camera giả: không mở thiết bị thật nào. Mỗi bài dùng SQLite tạm và tài khoản giả của Base."""
import threading
import time
import unittest
from unittest.mock import patch

import numpy

from parkflow import backend as api
from parkflow import camera
from test_flow import Base, MISSED_TOKENS, ticket_images

BLANK = numpy.full((480, 640, 3), 150, numpy.uint8)
MAIN = threading.main_thread()
# Ngưỡng độ trễ luồng Tk khi camera giả chậm. Đo trên máy này với 2 bộ test chạy song song: chỉ riêng việc Tk vẽ một
# cửa sổ đứng yên đã có lúc mất 0,38–0,50 s, lần vẽ đầu tới 0,79 s. Thao tác camera giả chậm SLOW = 2 s, nên nếu mở/đọc/
# giải phóng camera chạy trên luồng Tk thì độ trễ ≥ 2 s và bài test vẫn trượt chắc chắn.
SLOW = 2.0
MAX_TK_STALL = 1.0


class FakeCamera:
    """Camera giả có thể chậm khi mở, đọc, giải phóng; mất tín hiệu; hoặc treo. Ghi luồng thực hiện mọi thao tác."""
    open_now = 0
    opened_max = 0
    lock = threading.Lock()

    def __init__(self, frames=(BLANK,), open_delay=0, read_delay=0.02, release_delay=0, opens=True, fail_after=None, hang_after=None):
        self.frames, self.open_delay, self.read_delay, self.release_delay = list(frames), open_delay, read_delay, release_delay
        self.opens, self.fail_after, self.hang_after = opens, fail_after, hang_after
        self.reads = 0; self.released = threading.Event(); self.threads = set(); self.unhang = threading.Event()

    def factory(self):
        self.threads.add(threading.current_thread()); time.sleep(self.open_delay)
        with FakeCamera.lock:
            FakeCamera.open_now += 1; FakeCamera.opened_max = max(FakeCamera.opened_max, FakeCamera.open_now)
        return self

    def isOpened(self):
        return self.opens

    def read(self):
        self.threads.add(threading.current_thread()); time.sleep(self.read_delay); self.reads += 1
        if self.hang_after is not None and self.reads > self.hang_after:
            self.unhang.wait(30)
        if self.fail_after is not None and self.reads > self.fail_after:
            return False, None
        return True, self.frames[min(self.reads - 1, len(self.frames) - 1)].copy()

    def release(self):
        self.threads.add(threading.current_thread()); time.sleep(self.release_delay)
        with FakeCamera.lock:
            FakeCamera.open_now -= 1
        self.released.set()


class Scanner(Base):
    def setUp(self):
        super().setUp()
        FakeCamera.open_now = FakeCamera.opened_max = 0
        import parkflow.desktop as desktop
        from parkflow.desktop import App
        self.desktop = desktop
        self.errors = []
        patcher = patch.object(desktop.messagebox, "showerror", new=lambda *a, **k: self.errors.append(a[1]))  # không giữ parent=root như Mock
        patcher.start(); self.addCleanup(patcher.stop)
        self.root = self.new_tk(); self.app = App(self.root, api=self.s)
        self.s.token = self.s.call("/api/login", dict(login="staff", password="test-password-staff"))["token"]
        self.opened = []; self.app.ticket = self.opened.append
        # Thứ tự dọn (ngược thứ tự đăng ký): dừng camera → bỏ tham chiếu tới widget → new_tk hủy Tk trên luồng chính.
        self.addCleanup(self.drop_tk_refs)
        self.addCleanup(lambda: self.assertTrue(self.app.shutdown(5), "camera giả chưa được giải phóng"))

    def drop_tk_refs(self):
        for name in ("root", "app", "buttons", "entry", "status"):
            self.__dict__.pop(name, None)

    def ticket(self, token=None):
        if token is None:
            return self.s.call("/api/entry", dict(self.vehicle, spot=1))["id"]
        # Mã vé vẫn do máy chủ sinh và lưu; chỉ cố định giá trị ngẫu nhiên để dùng đúng mẫu QR cần thử.
        with patch.object(api.secrets, "token_urlsafe", return_value=token):
            return self.s.call("/api/entry", dict(self.vehicle, spot=1))["id"]

    def open_scan(self, cam):
        self.app.open_camera = cam.factory
        win = self.app.scan()
        self.buttons = {w.cget("text"): w for w in win.winfo_children() if w.winfo_class() == "TButton"}
        self.entry, self.status = win.entry, win.status
        self.root.update()  # lần vẽ đầu của cửa sổ không tính vào độ trễ do camera
        return win

    def pump(self, until, timeout=10):
        """Chạy vòng sự kiện Tk đến khi until() đúng; trả thời gian lâu nhất của một lần root.update() (độ trễ giao diện)."""
        worst = 0; deadline = time.monotonic() + timeout
        while not until() and time.monotonic() < deadline:
            t = time.perf_counter(); self.root.update(); worst = max(worst, time.perf_counter() - t); time.sleep(0.005)
        self.assertTrue(until(), "hết thời gian chờ")
        return worst

    def test_slow_open_read_release_stay_off_tk_thread(self):
        tid = self.ticket(MISSED_TOKENS[1])
        frames = [BLANK] * 4 + [ticket_images("PF:" + tid)["webcam_640"]]
        cam = FakeCamera(frames, open_delay=SLOW, read_delay=0.3, release_delay=SLOW)
        self.open_scan(cam); self.buttons["Dùng webcam"].invoke()
        self.assertIn("Đang mở camera", self.status.cget("text"))
        worst = self.pump(lambda: self.opened)
        self.assertEqual(self.opened, [tid])
        worst = max(worst, self.pump(cam.released.is_set))
        self.assertNotIn(MAIN, cam.threads, "mở/đọc/giải phóng camera không được chạy trên luồng Tk")
        self.assertLess(worst, MAX_TK_STALL, f"luồng Tk bị chặn {worst:.2f} s")

    def test_wrong_then_right_ticket_and_missed_qr_sample(self):
        tid = self.ticket(MISSED_TOKENS[0])
        wrong = ticket_images("PF:" + "x" * 27)["webcam_640"]
        not_ticket = ticket_images("https://example.test/PF:" + tid)["webcam_640"]
        # Camera giả lặp lại khung cuối: chỉ đưa vé đúng vào khung sau khi đã thấy mã sai bị từ chối, để thứ tự là tất định.
        cam = FakeCamera([BLANK, not_ticket, not_ticket, wrong], read_delay=0.15)
        calls = []; original = self.s.call
        def spy(path, *a, **k):
            calls.append(path); return original(path, *a, **k)
        with patch.object(self.s, "call", side_effect=spy):
            self.open_scan(cam); self.buttons["Dùng webcam"].invoke()
            self.pump(lambda: "Không mở được vé vừa quét" in self.status.cget("text"))
            self.assertEqual(self.opened, [])
            cam.frames.append(ticket_images("PF:" + tid)["webcam_640"])
            self.pump(lambda: self.opened)
        self.assertEqual(self.opened, [tid])
        self.assertEqual(calls.count("/api/tickets/" + "x" * 27), 1, "mã sai không bị gọi API lặp lại")
        self.assertNotIn("/api/tickets/https://example.test/PF:" + tid, calls, "QR không phải vé không được gửi lên API")

    def test_open_failure_then_retry(self):
        bad = FakeCamera(opens=False)
        self.open_scan(bad); self.buttons["Dùng webcam"].invoke()
        self.pump(lambda: camera.CameraScanner.OPEN_FAILED in self.status.cget("text"))
        self.pump(bad.released.is_set)  # giải phóng ngay sau khi báo lỗi, trên luồng nền
        tid = self.ticket()
        good = FakeCamera([ticket_images("PF:" + tid)["webcam_640"]])
        self.app.open_camera = good.factory; self.buttons["Dùng webcam"].invoke()
        self.pump(lambda: self.opened)
        self.assertEqual(self.opened, [tid])

    def test_signal_lost_releases_camera(self):
        cam = FakeCamera(fail_after=3)
        self.open_scan(cam); self.buttons["Dùng webcam"].invoke()
        self.pump(lambda: camera.CameraScanner.LOST in self.status.cget("text"))
        self.pump(cam.released.is_set)
        self.assertTrue(all(sc.stopped for sc in self.app.scanners))

    def test_camera_hang_is_reported_without_blocking(self):
        cam = FakeCamera(hang_after=2); self.addCleanup(cam.unhang.set)
        self.app.CAMERA_STALL = 1.0
        self.open_scan(cam); self.buttons["Dùng webcam"].invoke()
        worst = self.pump(lambda: "Camera không phản hồi" in self.status.cget("text"))
        self.assertLess(worst, MAX_TK_STALL)
        cam.unhang.set(); self.pump(cam.released.is_set)

    def test_late_result_after_closing_scan_window_is_dropped(self):
        tid = self.ticket()
        cam = FakeCamera([ticket_images("PF:" + tid)["webcam_640"]], read_delay=0)
        started = threading.Event(); finish = threading.Event()
        def slow_decode(image):
            started.set(); finish.wait(5); return camera.ticket_qr(image)
        self.app.decode_ticket = slow_decode
        with self.subTest("đóng khi đang giải mã"):
            win = self.open_scan(cam); self.buttons["Dùng webcam"].invoke()
            self.pump(started.is_set)
            win.tk.call(win.protocol("WM_DELETE_WINDOW"))  # như bấm nút X của cửa sổ quét
            self.assertFalse(win.winfo_exists())
            finish.set(); self.pump(cam.released.is_set)
            for _ in range(20): self.root.update(); time.sleep(0.01)
        self.assertEqual(self.opened, [])

    def test_closing_main_window_while_scanning(self):
        cam = FakeCamera(read_delay=0.05, release_delay=0.3)
        self.open_scan(cam); self.buttons["Dùng webcam"].invoke()
        self.pump(lambda: cam.reads > 3)
        scanners = list(self.app.scanners)
        self.root.destroy()  # như bấm X ở cửa sổ chính khi màn hình quét còn mở
        self.assertTrue(all(s.stopped for s in scanners))
        self.assertTrue(self.app.shutdown(5))
        self.assertTrue(cam.released.is_set())
        self.assertFalse(any(t.name == "parkflow-camera" for t in threading.enumerate()))

    def test_reopen_waits_for_previous_release(self):
        tid = self.ticket()
        first = FakeCamera(release_delay=SLOW)
        win = self.open_scan(first); self.buttons["Dùng webcam"].invoke()
        self.pump(lambda: first.reads > 2)
        win.tk.call(win.protocol("WM_DELETE_WINDOW"))
        second = FakeCamera([ticket_images("PF:" + tid)["webcam_640"]])
        self.open_scan(second); self.buttons["Dùng webcam"].invoke()
        worst = self.pump(lambda: self.opened)
        self.assertEqual(self.opened, [tid])
        self.assertEqual(FakeCamera.opened_max, 1, "hai camera không được mở cùng lúc")
        self.assertLess(worst, MAX_TK_STALL)

    def test_scanner_keeps_only_latest_preview_and_bounded_events(self):
        frames = [ticket_images(f"PF:mau-{i}")["window_230"] for i in range(30)]
        cam = FakeCamera(frames, read_delay=0)
        s = camera.CameraScanner(open_camera=cam.factory, repeat_after=0).start()
        try:
            deadline = time.monotonic() + 10
            while cam.reads < 30 and time.monotonic() < deadline: time.sleep(0.01)
        finally:
            preview, events = s.poll(); s.stop()
        self.assertTrue(s.join(5))
        self.assertLessEqual(len(events), camera.EVENT_LIMIT)
        self.assertEqual(preview.shape, (280, 400, 3))
        self.assertEqual(s.poll(), (None, []), "dừng rồi thì không trả kết quả muộn")

    def test_usb_keyboard_wedge(self):
        tid = self.ticket(MISSED_TOKENS[2])
        self.open_scan(FakeCamera())
        def scan_usb(code):
            # Đầu đọc USB gõ từng ký tự như bàn phím rồi Enter vào ô đang có focus.
            self.entry.focus_force(); self.root.update()
            for ch in code:
                self.entry.event_generate("<KeyPress>", keysym=KEYSYMS.get(ch, ch), when="tail")
            self.entry.event_generate("<KeyPress>", keysym="Return", when="tail"); self.root.update()
        scan_usb("PF:" + "y" * 27)
        self.assertEqual(len(self.errors), 1); self.assertEqual(self.opened, [])
        self.assertEqual(self.entry.selection_get(), "PF:" + "y" * 27, "mã sai được chọn hết để lần quét sau gõ đè")
        scan_usb("PF:" + tid)
        self.assertEqual(self.opened, [tid])


KEYSYMS = {":": "colon", "-": "minus", "_": "underscore"}

if __name__ == "__main__":
    unittest.main()
