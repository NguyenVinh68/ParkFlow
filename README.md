# ParkFlow · Trung tâm điều hành bãi đỗ xe

Ứng dụng Windows cho nhân viên, quản trị viên và kiosk tài xế. Cùng mô hình triển khai với VisitFlow: Tkinter/ttk gọi FastAPI nội bộ, xác thực JWT, lưu SQLite. Giao diện chính là bảng điều hành nền tối, hai làn xe mô phỏng, sơ đồ thu nhỏ, lịch sử và cảnh báo. Tự cập nhật tổng quan mỗi 10 giây.

## Mở ứng dụng trên Windows

Sơ đồ bãi xe cho phép lọc theo loại xe và trạng thái. Chọn ô trống để cấp vé hoặc chọn ô có xe để xem thông tin lượt gửi.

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

## Chạy thử một lượt

- Kiosk: chọn bãi, nhập biển số, chọn ô tô hoặc xe máy, gửi yêu cầu. Màn hình hiển thị số yêu cầu.
- Nhân viên: mở **Yêu cầu kiosk → Làm mới**, chọn dòng rồi **Duyệt và cấp vé**. Chọn vị trí đúng loại. Chỗ được giữ ngay khi cấp vé. Nhân viên cũng có thể nhập xe trực tiếp trên màn hình Tổng quan.
- Vé hiển thị QR, mã vé, vị trí, giờ vào và đơn giá. Chọn **Lưu vé QR (PNG)** để lưu bản ảnh.
- Khi xe ra: chọn **Tra / quét vé ra**. Có thể dùng webcam, đầu đọc QR USB dạng bàn phím hoặc nhập mã thủ công. Camera chạy ở luồng nền nên cửa sổ vẫn phản hồi khi camera mở hoặc đọc chậm; dòng trạng thái báo khi không mở được, mất tín hiệu, camera không phản hồi hoặc vé quét được bị máy chủ từ chối. Trong **Phương tiện & vé** cũng có thể tìm theo biển số.
- Chọn **Chốt phí xe ra**, thử giao dịch lỗi rồi xác nhận thanh toán mô phỏng. Chỗ được trả sau khi giao dịch thành công. Quét lại vé đã đóng để xem thông tin.
- Admin xem **Doanh thu** theo ngày Việt Nam và xuất CSV. **Lịch sử** ghi nhân viên, thời gian và xe liên quan cho các sự kiện tại bãi.

## Giao diện kể chuyện

Tổng quan kể lại hành trình một lượt gửi xe qua bốn chương: **Tài xế đến kiosk → Nhận vé QR → Tìm chỗ đỗ → Thanh toán & rời bãi**. Một chiếc xe hoạt hình chạy qua từng chương, barrier nâng lên khi xe tới, chương đang diễn ra được làm nổi bật. Số liệu thật của bãi (yêu cầu chờ, chỗ trống, xe đang đỗ, doanh thu với Admin) gắn dưới từng chương và lăn từ giá trị cũ sang giá trị mới khi dữ liệu thay đổi. Bấm vào một chương để đi tới thao tác tương ứng. Dòng dẫn chuyện phía trên tóm tắt tình hình bằng một câu (`parkflow/story.py`).

Các hiệu ứng khác: bãi xe chuyển động sau màn đăng nhập, tiêu đề trang hiện dần cùng vạch nhấn, ô trong sơ đồ thu nhỏ bật sáng lần lượt, mã QR "in" ra bằng tia quét, kiosk có thanh bước và cảnh xe qua barrier khi gửi yêu cầu thành công. Mã hiệu ứng nằm trong `parkflow/motion.py`.

Đặt biến môi trường `PARKFLOW_REDUCED_MOTION=1` trước khi mở ứng dụng để tắt chuyển động (máy yếu, Remote Desktop hoặc người dùng nhạy cảm với chuyển động).

## Quyền sử dụng

| Vai trò | Phạm vi |
|---|---|
| Kiosk | Xem danh sách bãi và giá, gửi yêu cầu vào bãi, nhận số yêu cầu |
| Nhân viên | Duyệt/từ chối, cấp và quét vé, chốt phí, xử lý thanh toán mô phỏng, bán/gia hạn vé tháng, tra cứu và xuất CSV lịch sử/vé |
| Admin | Toàn bộ nghiệp vụ nhân viên, quản lý tài khoản, khóa/mở lại, tạo bãi, sửa biểu phí, thêm chỗ, tạm ngừng/mở chỗ, xem và xuất doanh thu |

JWT có hiệu lực 8 giờ. Khóa/mở tài khoản làm mất hiệu lực các phiên cũ. Admin không thể tự khóa chính mình. Tài khoản khởi tạo và dữ liệu của ParkFlow được lưu riêng với VisitFlow.

## Phí và dữ liệu

Bãi ban đầu có 12 chỗ ô tô và 8 chỗ xe máy. Giá mẫu 15.000 đồng/giờ và 5.000 đồng/giờ. Ô tô gửi đúng 3 giờ thu 45.000 đồng. Mỗi lượt tính tối thiểu một giờ, làm tròn lên. Chốt phí giữ nguyên số tiền khi thanh toán lại. Vé tháng còn hiệu lực lúc vào bao trọn lượt. Mục **Mô phỏng phí** trên tổng quan cho thử số giờ mà không phát sinh giao dịch.

Cơ sở dữ liệu tạo ở `data/parkflow.sqlite3`, có thể đổi bằng biến `PARKFLOW_DB` trước khi khởi động API. Mã QR chứa mã ngẫu nhiên của lượt gửi. Hai khung tổng quan minh họa làn; webcam thật chỉ mở khi nhân viên chọn quét QR. Thanh toán và barrier là mô phỏng. Dữ liệu triển khai, khóa ký và mật khẩu không nằm trong gói mã nguồn.

## Cấu trúc và kiểm thử

```text
parkflow/backend.py    FastAPI, phân quyền, giao dịch, phí và sự kiện
parkflow/desktop.py    Tkinter cho nhân viên và kiosk, QR, webcam và CSV
parkflow/camera.py     Luồng nền giữ camera (mở, đọc, giải mã QR, giải phóng); giao diện Tk chỉ hỏi kết quả
parkflow/motion.py     Hiệu ứng: tween, pha màu, cảnh hành trình, bãi xe nền, stepper kiosk
parkflow/story.py      Câu dẫn chuyện trên Tổng quan
parkflow/schema.sql    Bảng, khóa ngoại và ràng buộc chống trùng
tests/test_flow.py     Kiểm thử API qua ASGI, QR, nghiệp vụ và giao diện Tkinter
tests/test_camera.py   Màn hình quét với camera giả: chậm, lỗi mở, mất tín hiệu, treo, đóng/mở lại, USB bàn phím
run.ps1                Tạo môi trường, khởi động API cùng desktop hoặc kiosk
```

Sau khi chạy lần đầu:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Bộ kiểm thử sử dụng SQLite tạm, không ghi vào dữ liệu vận hành. Để phát triển hoặc theo dõi log, có thể chạy API độc lập bằng `python -m uvicorn parkflow.backend:app --host 127.0.0.1 --port 8766` rồi chạy `python -m parkflow.desktop` trong môi trường đã cài thư viện. Màn hình kiosk dùng tham số `--kiosk`.

## Kiểm tra tại bãi

Xem [Kịch bản vận hành và đối soát](REVIEW.md) để thử quy trình từ khi nhận xe đến lúc bàn giao ca. Các bài kiểm thử camera dùng thiết bị mô phỏng. Hãy kiểm tra webcam và đầu đọc QR USB trên máy vận hành trước khi sử dụng.
