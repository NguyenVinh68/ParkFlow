# 🚗 ParkFlow – Quản lý bãi đỗ xe trên Windows

<p align="center">
  <strong>Tiếp nhận xe · Cấp vé QR · Đối soát doanh thu</strong><br>
  Ứng dụng desktop và kiosk dùng chung API nội bộ, lưu dữ liệu vào SQLite.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Desktop-Windows-0078D4" alt="Desktop Windows">
  <img src="https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white" alt="API FastAPI">
  <img src="https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white" alt="Database SQLite">
  <img src="https://img.shields.io/badge/Auth-JWT-7A3E9D?logo=jsonwebtokens&logoColor=white" alt="Auth JWT">
</p>

## 📖 Giới thiệu

ParkFlow giúp nhân viên theo dõi chỗ trống, cấp vé và tính phí cho ô tô, xe máy. Tài xế có thể gửi yêu cầu tại kiosk. Nhân viên chọn vị trí phù hợp, cấp mã QR rồi quét lại khi xe ra.

Màn hình tổng quan cập nhật mỗi 10 giây. Bốn bước từ khi nhận xe đến khi xe rời bãi gắn với số liệu trong ngày. Chọn một bước để mở thao tác tương ứng, hoặc chọn trực tiếp một ô trên sơ đồ để xem lượt gửi.

> Đây là bản demo chạy trên Windows. Hai làn xe, thanh chắn và thanh toán đều được mô phỏng. Webcam chỉ dùng để đọc vé QR khi nhân viên mở chức năng quét.

## 🧭 Mục lục

- [Tính năng](#-tính-năng)
- [Luồng gửi và nhận xe](#-luồng-gửi-và-nhận-xe)
- [Công nghệ](#-công-nghệ)
- [Cấu trúc thư mục](#-cấu-trúc-thư-mục)
- [Cài đặt và chạy](#-cài-đặt-và-chạy)
- [Vai trò và quyền truy cập](#-vai-trò-và-quyền-truy-cập)
- [Cấu hình và an toàn](#-cấu-hình-và-an-toàn)
- [Kiểm thử](#-kiểm-thử)
- [Giới hạn hiện tại](#-giới-hạn-hiện-tại)
- [Tác giả](#-tác-giả)

## ✨ Tính năng

| Khu vực | Chức năng |
| --- | --- |
| Kiosk | Chọn bãi, nhập biển số, chọn loại xe và nhận số yêu cầu |
| Sơ đồ bãi | Lọc theo loại xe hoặc trạng thái, xem chi tiết ô có xe và cấp vé cho ô trống |
| Vé lượt | Duyệt yêu cầu hoặc nhận xe trực tiếp, tạo vé QR và lưu ảnh PNG |
| Tra vé | Tìm theo biển số, nhập mã vé, dùng webcam hoặc đầu đọc QR USB dạng bàn phím |
| Tính phí | Giữ đơn giá lúc vào, chốt phí một lần và cho phép thử lại nếu giao dịch lỗi |
| Vé tháng | Bán, gia hạn và xác định quyền miễn phí theo bãi, biển số và ngày vào |
| Lịch sử và doanh thu | Tra cứu sự kiện, xem doanh thu theo ngày Việt Nam và xuất CSV |
| Quản trị | Cấu hình bãi, biểu phí, chỗ đỗ, tài khoản và vai trò |

### 🔄 Luồng gửi và nhận xe

1. Tài xế gửi yêu cầu từ kiosk. Ở màn hình nhân viên, mở **Yêu cầu kiosk**, làm mới danh sách và chọn **Duyệt và cấp vé**.
2. Chọn một chỗ trống đúng loại xe. Khi cấp vé thành công, chỗ chuyển sang trạng thái có xe. Chọn **Lưu vé QR (PNG)** nếu cần bản ảnh.
3. Khi xe ra, mở **Tra / quét vé ra** và quét QR hoặc nhập mã thủ công.
4. Chọn **Chốt phí xe ra** rồi thử tình huống thanh toán lỗi. Vé vẫn mở, ô vẫn có xe và số tiền đã chốt được giữ nguyên.
5. Xác nhận thanh toán mô phỏng thành công. Kiểm tra chỗ vừa được trả và đối chiếu giao dịch trong **Doanh thu** bằng tài khoản quản trị.

**Ví dụ tính phí** · Bãi mẫu có 12 chỗ ô tô với giá 15.000 đồng/giờ và 8 chỗ xe máy với giá 5.000 đồng/giờ. Ô tô vào lúc 08:00, ra lúc 11:00 trả 45.000 đồng. Nếu ra lúc 11:01, phí là 60.000 đồng vì mỗi lượt tính tối thiểu một giờ và làm tròn lên. Vé tháng hợp lệ lúc vào bao trọn lượt. Bạn có thể thử các mốc này ở **Mô phỏng phí** mà không tạo giao dịch.

## 🧰 Công nghệ

- **Python, Tkinter/ttk và Pillow** dựng màn hình nhân viên, kiosk và sơ đồ bãi.
- **FastAPI, Uvicorn và Requests** kết nối hai giao diện với dịch vụ cục bộ.
- **SQLite** lưu vị trí, lượt gửi, vé tháng, biểu phí và lịch sử.
- **PyJWT** quản lý phiên đăng nhập và quyền truy cập.
- **qrcode và OpenCV** tạo vé PNG và đọc mã từ webcam ở luồng nền.

## 🗂 Cấu trúc thư mục

~~~text
ParkFlow/
├── Mo-ParkFlow.cmd          # Mở ứng dụng nhân viên
├── Mo-Kiosk.cmd             # Mở màn hình tài xế
├── launcher.py              # Tạo môi trường và tìm cổng API
├── run.ps1                  # Khởi chạy bằng PowerShell
├── parkflow/
│   ├── backend.py           # API, phân quyền, vé và tính phí
│   ├── desktop.py           # Giao diện, vé QR và xuất CSV
│   ├── camera.py            # Đọc và giải phóng webcam
│   ├── motion.py            # Chuyển động trên giao diện
│   ├── story.py             # Nội dung tổng quan
│   └── schema.sql           # Bảng và ràng buộc SQLite
├── tests/                   # Kiểm thử nghiệp vụ, camera và giao diện
├── requirements.txt
└── REVIEW.md                # Kịch bản kiểm tra tại bãi
~~~

## 🚀 Cài đặt và chạy

### Yêu cầu

Windows, Python 3.10 trở lên có Tkinter và lệnh `python` trong `PATH`. Lần đầu chạy cần Internet và quyền ghi vào thư mục dự án.

### 1. Tải mã nguồn

~~~powershell
git clone https://github.com/NguyenVinh68/ParkFlow.git
cd ParkFlow
~~~

Nếu tải ZIP, hãy giải nén toàn bộ trước khi chạy.

### 2. Mở màn hình nhân viên

Nhấp đúp **Mo-ParkFlow.cmd** hoặc chạy lệnh sau trong PowerShell.

~~~powershell
.\run.ps1
~~~

Trình khởi chạy tạo `.venv`, cài thư viện và tìm API của cùng bản cài trên `127.0.0.1`. Cổng ưu tiên là `8766`, các cổng dự phòng là `8767–8769`.

### 3. Tạo quản trị viên và mở kiosk

Tạo tài khoản đầu tiên với tên đăng nhập ít nhất 3 ký tự và mật khẩu ít nhất 10 ký tự. Trong **Quản trị tài khoản**, tạo một tài khoản `staff`. Sau đó mở **Mo-Kiosk.cmd** hoặc dùng cửa sổ PowerShell thứ hai trong cùng thư mục.

~~~powershell
.\run.ps1 -Kiosk
~~~

Nhấn `Esc` để đóng kiosk. Mở lại từ cùng thư mục để tiếp tục dùng dữ liệu đã tạo.

## 🔐 Vai trò và quyền truy cập

| Vai trò | Phạm vi |
|---|---|
| Kiosk | Xem danh sách bãi và giá, gửi yêu cầu vào bãi, nhận số yêu cầu |
| Nhân viên | Duyệt/từ chối, cấp và quét vé, chốt phí, xử lý thanh toán mô phỏng, bán/gia hạn vé tháng, tra cứu và xuất CSV lịch sử/vé |
| Admin | Toàn bộ nghiệp vụ nhân viên, quản lý tài khoản, khóa/mở lại, tạo bãi, sửa biểu phí, thêm chỗ, tạm ngừng/mở chỗ, xem và xuất doanh thu |

Phiên JWT có hiệu lực 8 giờ. Khóa, mở lại tài khoản hoặc thay đổi vai trò sẽ làm mất hiệu lực phiên cũ. Quản trị viên không thể tự khóa tài khoản của mình.

## ⚙ Cấu hình và an toàn

- Dữ liệu mặc định nằm ở `data/parkflow.sqlite3`. Đặt `PARKFLOW_DB` trước khi mở API để dùng đường dẫn khác. Hai cửa sổ cần dùng cùng cơ sở dữ liệu.
- Tệp SQLite chứa dữ liệu xe, tài khoản và khóa ký phiên. Hạn chế quyền truy cập và giữ bản sao lưu ở nơi riêng tư.
- QR chứa mã ngẫu nhiên của lượt gửi. Hãy quản lý ảnh vé và các bản xuất CSV như dữ liệu nội bộ.
- Đặt `PARKFLOW_REDUCED_MOTION=1` trước khi mở ứng dụng để giảm chuyển động trên máy yếu hoặc khi dùng Remote Desktop.

## 🧪 Kiểm thử

Sau lần khởi chạy đầu tiên, chạy bộ kiểm thử từ thư mục gốc.

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
~~~

Bộ kiểm thử sử dụng cơ sở dữ liệu tạm và camera giả. Xem [kịch bản vận hành và đối soát](REVIEW.md) để thử giao dịch lỗi, vé tháng, tra vé đã đóng và bàn giao ca.

Khi cần theo dõi nhật ký API, có thể chạy riêng dịch vụ trên cổng trống.

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn parkflow.backend:app --host 127.0.0.1 --port 8766
~~~

Ở cửa sổ thứ hai, chạy `.\.venv\Scripts\python.exe -m parkflow.desktop`. Thêm `--kiosk` để mở màn hình tài xế.

## 🧩 Giới hạn hiện tại

- Bản này dành cho các cửa sổ dùng chung dịch vụ trên một máy Windows.
- Chưa tích hợp nhận diện biển số tự động, thanh chắn vật lý hoặc cổng thanh toán thật.
- Cần thử webcam và đầu đọc QR trên thiết bị thực tế trước khi sử dụng tại bãi.

## 👤 Tác giả

**Nguyễn Quang Vinh** · [GitHub](https://github.com/NguyenVinh68)

---

<p align="center"><sub>ParkFlow · Quản lý một lượt gửi xe từ lúc vào đến khi rời bãi</sub></p>
