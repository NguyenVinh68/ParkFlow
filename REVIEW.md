# ParkFlow — nhận xét tuyển dụng và biên bản sửa lỗi

Ngày rà soát 09/12/2026. Đối tượng là bản Python/Tkinter màu Sage. Đánh giá cho vị trí thực tập sinh hoặc fresher. Dữ liệu kiểm thử được tạo riêng.

## Quyết định ở vòng portfolio

Tôi sẽ mời ứng viên demo. Đáng xem nhất là tình huống hai người chọn cùng một ô đỗ: ứng dụng chỉ cấp một vé. Khi một lượt thanh toán đã thành công, thao tác xác nhận lại không ghi doanh thu lần thứ hai. Đây là hai quyết định kỹ thuật ứng viên có thể giải thích bằng giao dịch SQLite, ràng buộc duy nhất và kiểm thử chạy được.

Điểm làm tôi dè dặt là kết quả trên màn hình chưa đủ để biết chuyện gì đã xảy ra trong một ca trực. Tôi sẽ yêu cầu ứng viên chứng minh bằng dữ liệu: ai đổi giá, giá nào áp dụng cho xe đã vào, vì sao thanh toán lại chỉ tính một lần và vì sao một bản ứng dụng mới không đọc nhầm bãi cũ.

## Những điểm đã sửa

| Tình huống trên bản trước | Tác động ở quầy | Hành vi trong bản mới |
|---|---|---|
| Kiosk gửi cùng biển, bãi và loại xe hai lần | Lần hai báo lỗi 409 chung; tài xế không biết lần một đã thành công | Trả lại đúng mã yêu cầu đang chờ, chỉ ghi một lượt yêu cầu |
| Loại xe đã hết chỗ hoặc mọi chỗ phù hợp đang bảo trì | Kiosk vẫn nhận yêu cầu mà nhân viên chưa thể duyệt | Kiểm tra chỗ hoạt động trước khi nhận yêu cầu mới. Duyệt vé vẫn kiểm tra lại vì yêu cầu chưa giữ chỗ |
| Hai xe cùng chọn chỗ cuối, hoặc một xe vào hai lần | Ràng buộc dữ liệu đúng nhưng thông báo giống nhau | Phân biệt chỗ đã có xe và biển số có vé mở ngay trong giao dịch |
| Admin sửa tên bãi hoặc biểu phí | Lịch sử không cho biết giá trước/sau | Ghi người thao tác, thời điểm, bãi và giá trước/sau. Lượt đang gửi tiếp tục dùng giá đã lưu lúc vào |
| Tạm ngừng hoặc mở lại chỗ | Không truy lại được ai thao tác | Ghi sự kiện theo bãi khi trạng thái thực sự đổi |
| Xem lịch sử xe ra | Chỉ có biển số dù tiêu đề cột ghi xe/vị trí | Sự kiện mới ghi biển, vị trí và số tiền chốt. Không suy đoán bổ sung cho lịch sử cũ |
| Gõ biển theo cách ghi trên xe, như 30A-123.45 | Có vé nhưng tìm không ra | So khớp bản chuẩn hóa cho biển; giữ dấu trong mã vé. Enter thực hiện tìm |
| Xem chỗ trong Cấu hình bãi | Cả chỗ trống và có xe đều hiện “Đang dùng” | Hiện ba trạng thái Trống, Có xe và Tạm ngừng |
| Gõ sai ngày báo cáo | Hộp thoại hiển thị lỗi kỹ thuật của Python | Chỉ rõ định dạng và cho ví dụ ngày hợp lệ |
| Để tổng quan mở suốt ca | Mỗi 10 giây tải cả vé, vé tháng, toàn bộ sự kiện và danh sách khoản thu | API tổng quan đọc một ảnh chụp dữ liệu nhất quán: sơ đồ, số yêu cầu, tối đa 12 lượt gần nhất và số tổng hợp thu dành cho Admin |
| Mở bản mới khi API bản cũ còn chạy | Chỉ so tên ParkFlow nên có thể dùng nhầm API hoặc dữ liệu | Launcher đối chiếu mã nhận dạng của mã máy chủ, schema và đường dẫn dữ liệu. Kiểm tra cổng 8766–8769; tái sử dụng đúng dịch vụ cho kiosk và nhân viên |
| Tài khoản bị khóa hoặc JWT hết hạn | Người dùng phải tự tìm cách đăng xuất | Yêu cầu tiếp theo trả 401 sẽ xóa token ở client và đưa người dùng về màn hình đăng nhập |

## Chức năng bổ sung

- **Rà soát xe trong ca.** Trong Phương tiện & vé, chọn Đang gửi, Từ 24 giờ, Đã chốt phí hoặc Đã ra. Có thể kết hợp với biển/mã vé, mở vé cụ thể và xuất CSV tập kết quả.
- **Theo dõi vé tháng sắp hết hạn.** Lọc vé còn tối đa 7 ngày, gồm ngày hết hạn; phân biệt vé tương lai và vé hết hạn. Chọn một vé để gia hạn hoặc xuất danh sách CSV.
- **Đối soát doanh thu.** Báo cáo ngày thể hiện tổng thu, tiền vé lượt và tiền bán vé tháng. Lượt ra đã được vé tháng bao phí có số thu bằng 0.

## Cách xác minh

Chạy lệnh kiểm thử trong README. Các bài kiểm thử dùng cơ sở dữ liệu tạm và đưa yêu cầu qua router FastAPI. Ba ca đã thất bại trên bản cũ là gửi lại yêu cầu kiosk, truy vết thay đổi giá và truy vết vị trí khi xe ra. Các ca bổ sung kiểm tra mốc 24 giờ, ranh giới 7 ngày, biển có dấu và nhận dạng phiên bản API.

## Phần còn cần bằng chứng trước khi vận hành thật

- Đo thời gian phản hồi với dữ liệu lớn. Tổng quan đã giảm lượng dữ liệu truyền nhưng các bảng lịch sử và màn hình quản trị vẫn đọc cả tập dữ liệu của bãi.
- Hành trình qua TCP thực, webcam/USB và cài mới trên Windows sạch cần nghiệm thu riêng. Bài kiểm thử giải mã ảnh QR không đại diện cho webcam trong điều kiện ánh sáng kém.
- Giao diện Tkinter còn gọi API đồng bộ; API chậm có thể làm cửa sổ tạm ngừng phản hồi. Đây là lý do nên đo trải nghiệm ca trực trước khi mở rộng cho nhiều máy.
- Khoản thu đang mô phỏng. Khi giới thiệu với nhà tuyển dụng, mô tả đúng mức đã triển khai và chỉ dùng số liệu hiệu năng thực sự đã đo.
