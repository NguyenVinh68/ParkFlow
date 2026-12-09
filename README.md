# 🅿️ ParkFlow – Quản lý bãi đỗ xe

<p align="center">
  <strong>Phần mềm desktop cho nhân viên trực cổng, quản trị viên và tài xế</strong><br>
  Theo dõi từng lượt gửi xe từ lúc chọn chỗ đỗ đến khi thanh toán và trả chỗ.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Desktop-Windows-0078D4?logo=windows&logoColor=white" alt="Windows desktop">
  <img src="https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite">
  <img src="https://img.shields.io/badge/Auth-JWT-7A3E9D?logo=jsonwebtokens&logoColor=white" alt="JWT">
</p>

## 📖 Giới thiệu

ParkFlow có hai cửa sổ dùng chung dữ liệu trên Windows. Tài xế gửi yêu cầu ở kiosk. Nhân viên duyệt yêu cầu, chọn chỗ trên sơ đồ và cấp vé QR. Khi xe ra, nhân viên quét vé để chốt phí. Nếu thanh toán mô phỏng gặp lỗi, vé vẫn mở và chỗ đỗ được giữ cho đến khi thu phí thành công.

[Tải mã nguồn Windows](https://github.com/NguyenVinh68/ParkFlow/archive/refs/heads/main.zip) · [Cài đặt](#cài-đặt-trên-windows) · [Chạy thử](#chạy-thử-một-lượt) · [Kiểm thử](#kiểm-thử)

## ✨ Tính năng

| Màn hình | Thao tác |
| --- | --- |
| Tổng quan và sơ đồ | Theo dõi hai làn mô phỏng, lịch sử xe và chỗ trống. Lọc theo loại xe hoặc trạng thái rồi chọn một ô để cấp hoặc xem vé. |
| Phương tiện và vé | Tra theo biển số, quét mã bằng webcam hoặc đầu đọc USB, nhập mã thủ công và lưu vé QR dưới dạng PNG. |
| Vé tháng và thu phí | Bán, gia hạn vé tháng, chốt phí theo thời gian gửi và thử lại giao dịch. |
| Quản trị | Quản lý tài khoản, cấu hình bãi, biểu phí và vị trí đỗ. Xem doanh thu theo ngày Việt Nam và xuất CSV. |

## 🧰 Công nghệ

Tkinter/ttk hiển thị giao diện. FastAPI chạy trên máy Windows, xử lý nghiệp vụ và phân quyền bằng JWT. SQLite lưu lượt gửi, vé và thanh toán. OpenCV phục vụ quét QR bằng webcam. Hai ảnh làn xe, barrier và thanh toán dùng để mô phỏng. Có thể chạy thử toàn bộ quy trình bằng bàn phím.

## Cài đặt trên Windows

1. Giải nén **toàn bộ** ZIP vào thư mục có quyền ghi. Cài Python 3.10 trở lên có Tkinter và thêm Python vào PATH.
2. Nhấp đúp **Mo-ParkFlow.cmd**. Lần đầu cần Internet để cài thư viện vào môi trường riêng `.venv`. Đợi cửa sổ desktop xuất hiện.
3. Tạo quản trị viên đầu tiên, tên đăng nhập từ 3 ký tự, mật khẩu từ 10 ký tự. Trong **Quản trị tài khoản**, tạo tài khoản vai trò `staff` cho nhân viên.
4. Mở **Mo-Kiosk.cmd** ở cùng thư mục nếu muốn chạy đồng thời màn hình tài xế. Nhấn Esc để đóng kiosk.
5. Các lần sau mở lại cùng thư mục. API ưu tiên 127.0.0.1:8766 và có thể chọn cổng 8767–8769 khi đã có dịch vụ khác; hai ứng dụng dùng chung API. VisitFlow dùng cổng riêng.

Lệnh PowerShell tương ứng:

```powershell
.\run.ps1
.\run.ps1 -Kiosk
```

**Khi nâng cấp**, đóng ứng dụng và kiosk, sao lưu thư mục `data`, rồi cập nhật mã nguồn trong thư mục cài đặt hiện tại. Giữ lại `data` và `.venv`. Nếu API dừng lúc khởi động, xem `data/api.log`.

## Chạy thử một lượt

- Kiosk: chọn bãi, nhập biển số, chọn ô tô hoặc xe máy, gửi yêu cầu. Màn hình hiển thị số yêu cầu.
- Nhân viên: mở **Yêu cầu kiosk → Làm mới**, chọn dòng rồi **Duyệt và cấp vé**. Chọn vị trí đúng loại. Chỗ được giữ ngay khi cấp vé. Nhân viên cũng có thể nhập xe trực tiếp trên màn hình Tổng quan.
- Vé hiển thị QR, mã vé, vị trí, giờ vào và đơn giá. Chọn **Lưu vé QR (PNG)** để lưu bản ảnh.
- Khi xe ra: chọn **Tra / quét vé ra**. Có thể dùng webcam, đầu đọc QR USB dạng bàn phím hoặc nhập mã thủ công. Trong **Phương tiện & vé** cũng có thể tìm theo biển số.
- Chọn **Chốt phí xe ra**, thử giao dịch lỗi rồi xác nhận thanh toán mô phỏng. Chỗ được trả sau khi giao dịch thành công. Quét lại vé đã đóng để xem thông tin.
- Admin xem **Doanh thu** theo ngày Việt Nam và xuất CSV. **Lịch sử** ghi nhân viên, thời gian và xe liên quan cho các sự kiện tại bãi.

## Quyền sử dụng

| Vai trò | Phạm vi |
|---|---|
| Kiosk | Xem danh sách bãi và giá, gửi yêu cầu vào bãi, nhận số yêu cầu |
| Nhân viên | Duyệt/từ chối, cấp và quét vé, chốt phí, xử lý thanh toán mô phỏng, bán/gia hạn vé tháng, tra cứu và xuất CSV lịch sử/vé |
| Admin | Toàn bộ nghiệp vụ nhân viên, quản lý tài khoản, khóa/mở lại, tạo bãi, sửa biểu phí, thêm chỗ, tạm ngừng/mở chỗ, xem và xuất doanh thu |

JWT có hiệu lực 8 giờ. Khóa/mở tài khoản làm mất hiệu lực các phiên cũ. Admin không thể tự khóa chính mình. Tài khoản khởi tạo và dữ liệu của ParkFlow được lưu riêng với VisitFlow.

## Phí và dữ liệu

Bãi ban đầu có 12 chỗ ô tô và 8 chỗ xe máy. Giá mẫu 15.000 đồng/giờ và 5.000 đồng/giờ. Ô tô gửi đúng 3 giờ thu 45.000 đồng. Mỗi lượt tính tối thiểu một giờ, làm tròn lên. Chốt phí giữ nguyên số tiền khi thanh toán lại. Vé tháng còn hiệu lực lúc vào bao trọn lượt. Mục **Mô phỏng phí** trên tổng quan cho thử số giờ mà không phát sinh giao dịch.

Cơ sở dữ liệu tạo ở `data/parkflow.sqlite3`, có thể đổi bằng biến `PARKFLOW_DB` trước khi khởi động API. Bản Python dùng cơ sở dữ liệu riêng với bản C# đã phát hành. Mã QR chứa mã ngẫu nhiên của lượt gửi. Hai khung tổng quan minh họa làn; webcam thật chỉ mở khi nhân viên chọn quét QR. Thanh toán và barrier là mô phỏng. Dữ liệu triển khai, khóa ký và mật khẩu không nằm trong gói mã nguồn.

## 🗂️ Cấu trúc dự án

| Tệp | Nội dung |
| --- | --- |
| `launcher.py` | Chuẩn bị môi trường Python, tìm cổng trống và khởi động ứng dụng |
| `parkflow/desktop.py` | Giao diện nhân viên, quản trị và kiosk |
| `parkflow/backend.py` | API, phân quyền và nghiệp vụ gửi xe |
| `parkflow/schema.sql` | Cấu trúc dữ liệu SQLite và ràng buộc |
| `tests/` | Kiểm thử luồng gửi xe, API và giao diện |

## Kiểm thử

Sau lần khởi động đầu tiên, chạy lệnh sau trong thư mục dự án. Bộ kiểm thử dùng cơ sở dữ liệu SQLite tạm.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Khi phát triển, có thể chạy API riêng bằng `python -m uvicorn parkflow.backend:app --host 127.0.0.1 --port 8766` và mở giao diện bằng `python -m parkflow.desktop` trong môi trường đã cài thư viện. Thêm `--kiosk` để mở màn hình tài xế.

[Báo cáo rà soát và các thay đổi sau kiểm thử](REVIEW.md)

## 👤 Tác giả

[Nguyễn Quang Vinh](https://github.com/NguyenVinh68)
