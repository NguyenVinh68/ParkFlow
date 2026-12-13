"""Đọc vé QR từ camera mà không chặn giao diện Tk.

Mọi thao tác camera có thể chậm (mở thiết bị, đọc khung, giải phóng) và việc giải mã QR đều nằm trên một luồng nền
của CameraScanner. Luồng Tk chỉ gọi start(), stop() và poll(); poll() trả ảnh xem trước mới nhất cùng vài sự kiện gần
nhất. Không có hàng đợi ảnh: chỉ giữ một ảnh xem trước và tối đa EVENT_LIMIT sự kiện.
"""
from collections import deque
import threading
import time

_qr_local = threading.local()
EVENT_LIMIT = 8
# Một tiến trình chỉ mở một camera tại một thời điểm: lần mở lại chờ lần trước giải phóng xong (trên luồng nền).
_DEVICE_LOCK = threading.Lock()


def decode_qr(image):
    """Trả nội dung mã QR trong ảnh (mảng numpy BGR, RGB hoặc xám); trả "" nếu không đọc được hoặc ảnh rỗng.
    cv2.QRCodeDetector không định vị được một số mã QR hợp lệ, tùy nội dung (đo trên 10.000 vé giả lập:
    ~0,6% ở ảnh 370 px lưu ra, ~0,05% ở ảnh 230 px hiển thị). QRCodeDetectorAruco đọc được các mã đó nên được
    thử khi bộ đầu trả rỗng. Bộ dò của OpenCV không dùng chung an toàn giữa các luồng nên mỗi luồng giữ bản riêng."""
    import cv2
    if image is None or getattr(image, "size", 0) == 0:
        return ""
    detectors = getattr(_qr_local, "detectors", None)
    if detectors is None:
        detectors = _qr_local.detectors = (cv2.QRCodeDetector(), cv2.QRCodeDetectorAruco())
    for detector in detectors:
        try:
            value = detector.detectAndDecode(image)[0]
        except cv2.error:
            value = ""
        if value:
            return value
    return ""


def ticket_qr(image):
    """Chỉ nhận QR của vé ParkFlow (tiền tố PF:). Máy chủ vẫn kiểm tra mã vé khi mở vé."""
    value = decode_qr(image)
    return value if value.startswith("PF:") else ""


def open_webcam():
    import cv2
    return cv2.VideoCapture(0)


class CameraScanner:
    OPEN_FAILED = "Không mở được webcam. Có thể dùng USB hoặc nhập mã vé."
    BUSY = "Camera vẫn đang được giải phóng từ lần quét trước. Hãy thử lại sau giây lát."
    LOST = "Mất tín hiệu camera. Có thể bấm Dùng webcam để thử lại, dùng USB hoặc nhập mã vé."

    def __init__(self, open_camera=open_webcam, decode=ticket_qr, preview_size=(400, 280),
                 lost_after=2.0, busy_after=5.0, repeat_after=1.0, clock=time.monotonic):
        self.open_camera, self.decode, self.preview_size = open_camera, decode, preview_size
        self.lost_after, self.busy_after, self.repeat_after, self.clock = lost_after, busy_after, repeat_after, clock
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._preview = None
        self._events = deque(maxlen=EVENT_LIMIT)
        self.last_activity = clock()  # lần cuối camera trả lời (khung tốt hoặc lỗi); dùng để phát hiện camera treo
        self.thread = threading.Thread(target=self._run, name="parkflow-camera", daemon=True)

    # ---- gọi từ luồng Tk ----
    def start(self):
        self.thread.start()
        return self

    def stop(self):
        """Không chờ: camera được giải phóng trên luồng nền. Kết quả đến sau khi dừng bị bỏ."""
        self._stop.set()

    @property
    def stopped(self):
        return self._stop.is_set()

    def alive(self):
        return self.thread.is_alive()

    def join(self, timeout=None):
        self.thread.join(timeout)
        return not self.thread.is_alive()

    def poll(self):
        """(ảnh xem trước RGB mới nhất hoặc None, danh sách sự kiện mới). Sự kiện: ("opened"|"code"|"error", giá trị)."""
        with self._lock:
            preview, self._preview = self._preview, None
            events = list(self._events)
            self._events.clear()
        if self._stop.is_set():
            return None, []
        return preview, events

    # ---- luồng nền ----
    def _post(self, kind, value=None):
        with self._lock:
            self._events.append((kind, value))

    def _run(self):
        if not _DEVICE_LOCK.acquire(timeout=self.busy_after):
            self._post("error", self.BUSY)
            return
        cap = None
        try:
            if self._stop.is_set():
                return
            try:
                cap = self.open_camera()
                opened = cap is not None and cap.isOpened()
            except Exception:
                opened = False
            self.last_activity = self.clock()
            if not opened:
                self._post("error", self.OPEN_FAILED)
                return
            self._post("opened")
            self._loop(cap)
        finally:
            try:
                if cap is not None:
                    cap.release()
            finally:
                _DEVICE_LOCK.release()

    def _loop(self, cap):
        import cv2
        good_at = self.clock()
        last_code, last_code_at = "", 0.0
        while not self._stop.is_set():
            try:
                ok, image = cap.read()
            except Exception:
                ok, image = False, None
            now = self.last_activity = self.clock()
            if not ok or image is None or getattr(image, "size", 0) == 0:
                # Vài khung lỗi rời rạc là bình thường với webcam; chỉ báo mất tín hiệu khi lỗi kéo dài.
                if now - good_at >= self.lost_after:
                    self._post("error", self.LOST)
                    return
                self._stop.wait(0.05)
                continue
            good_at = now
            try:
                small = cv2.cvtColor(cv2.resize(image, self.preview_size), cv2.COLOR_BGR2RGB)
            except cv2.error:
                small = None
            with self._lock:
                self._preview = small
            try:
                value = self.decode(image)
            except Exception:
                value = ""
            if self._stop.is_set():
                return
            now = self.clock()
            if value and (value != last_code or now - last_code_at >= self.repeat_after):
                last_code, last_code_at = value, now
                self._post("code", value)
