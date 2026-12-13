# ParkFlow · Kịch bản vận hành và đối soát

Dùng dữ liệu thử trong một thư mục riêng. Mở ứng dụng nhân viên và kiosk theo [hướng dẫn cài đặt](README.md). Khi thử với hai tài khoản, kiểm tra cả màn hình thao tác và lịch sử ở bãi tương ứng.

## Tiếp nhận và cấp vé

| Thao tác | Kết quả cần thấy |
|---|---|
| Gửi hai lần cùng biển số, bãi và loại xe tại kiosk | Kiosk trả mã yêu cầu đang chờ. Danh sách chỉ có một dòng. |
| Chọn loại xe đã hết chỗ hoặc chỉ còn chỗ bảo trì | Kiosk báo hết chỗ. Nhân viên kiểm tra lại chỗ trống khi duyệt vì yêu cầu chưa giữ chỗ. |
| Hai nhân viên cùng cấp chỗ cuối | Chỉ một vé được cấp. Nếu biển số có vé đang mở, thông báo nêu rõ lý do. |
| Tìm biển số có dấu chấm hoặc gạch ngang | Hệ thống tìm theo biển đã chuẩn hóa. Mã vé vẫn giữ ký tự phân cách. |
| Quét vé bằng camera hoặc đầu đọc USB | Vé hợp lệ mở đúng lượt gửi. Với mã không hợp lệ, nhân viên có thể quét lại hoặc nhập tay. |

## Thanh toán và lịch sử

- Đổi biểu phí khi xe đang gửi. Khi xe ra, đối chiếu khoản thu với giá đã lưu lúc xe vào. Kiểm tra người thao tác, thời gian và mức giá trong lịch sử.
- Xác nhận lại một khoản đã thanh toán. Tổng doanh thu chỉ tính khoản này một lần.
- Tạm ngừng rồi mở lại chỗ trống. Mỗi lần đổi trạng thái cần có sự kiện tương ứng ở đúng bãi.
- Kiểm tra biển số, vị trí và số tiền trên sự kiện xe ra.

## Bàn giao ca

- **Rà soát xe trong ca.** Trong Phương tiện & vé, chọn Đang gửi, Từ 24 giờ, Đã chốt phí hoặc Đã ra. Có thể kết hợp với biển/mã vé, mở vé cụ thể và xuất CSV tập kết quả.
- **Theo dõi vé tháng sắp hết hạn.** Lọc vé còn tối đa 7 ngày, gồm ngày hết hạn; phân biệt vé tương lai và vé hết hạn. Chọn một vé để gia hạn hoặc xuất danh sách CSV.
- **Đối soát doanh thu.** Báo cáo ngày thể hiện tổng thu, tiền vé lượt và tiền bán vé tháng. Lượt ra đã được vé tháng bao phí có số thu bằng 0.

## Phạm vi kiểm thử

Bộ kiểm thử dùng cơ sở dữ liệu tạm, gọi FastAPI qua ASGI và mô phỏng tín hiệu camera. Trước khi vận hành cần thử kết nối TCP trên máy Windows, đo thời gian tải khi lịch sử có nhiều dòng và kiểm tra hành vi khi rút camera hoặc khi thiết bị đang bận.

Thử vé in và vé trên điện thoại ở các mức sáng khác nhau. Với đầu đọc USB dạng bàn phím, kiểm tra bố cục bàn phím và phím kết thúc. Giao diện còn gọi một số API đồng bộ nên thời gian chờ máy chủ có thể ảnh hưởng thao tác. Thanh toán và barrier đều là mô phỏng.
