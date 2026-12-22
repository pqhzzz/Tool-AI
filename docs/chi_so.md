# Hợp đồng chỉ số (nháp)
| Chỉ số | Tử số | Mẫu số/đơn vị | Phạm vi |
|---|---|---|---|
| Hiệu suất phòng | Phút đặt hợp lệ trong giờ mở | Tổng phút mở của phòng | Tuần/học kỳ, loại bỏ hủy |
| Hiệu suất thiết bị | Phút được mượn hợp lệ | Phút thiết bị khả dụng | Tuần/học kỳ, loại bỏ bảo trì |
| Phát hiện chênh lệch | Số lỗi cài sẵn phát hiện đúng | Tổng lỗi cài sẵn | Tập kiểm cố định |
| Giảm thời gian kiểm kê | Thời gian cũ - mới | Thời gian cũ | Cùng một phòng, cùng số lượng |
Các KPI định lượng phía trên chưa có kết quả đo; cần bổ sung SQL, ca tính tay, quy ước múi giờ, n và trục từ 0.

## F5 trên Labspace

- Múi giờ UTC+7. Với từng phòng, lấy phần mỗi lịch giao với 08:00–18:00 trong ngày, cộng số phút rồi chia 600. Ví dụ 07:30–09:00 và 17:30–19:00 đóng góp 90 phút, tương ứng 15%.
- Trong 30 ngày tính cả ngày chọn, đếm phiếu theo ngày bắt đầu mượn. Tỷ lệ thiết bị có lượt mượn dùng số mã khác nhau chia tổng số tài sản. Phiếu đã trả vẫn tính vào tần suất. Mốc thời gian ở mức ngày nên đây là chỉ số tần suất, chưa đo thời lượng theo phút.
- Đề xuất tối đa 10 thiết bị sẵn sàng có 0–1 lượt, không còn phiếu mở. Cùng loại thiết bị, so sánh số lượt chia số máy ngoài bảo trì tại từng phòng. Phòng nguồn cần có ít nhất hai máy. Chỉ đề xuất phòng có bình quân cao hơn, ưu tiên thiết bị ít lượt rồi đến mã tăng dần. Trạng thái sẵn sàng và bảo trì lấy lúc xem báo cáo.

## Bằng chứng kiểm thử F4/M9

| Nội dung kiểm thử | Kết quả |
|---|---|
| Phân quyền API nhắc hạn | 401 khi chưa đăng nhập; 403 với member; 200 với specialist |
| Chống tạo nhắc hạn và ngoại lệ trùng | Lần đầu tạo 1 nhắc hạn và 1 ngoại lệ; lần chạy lại tạo 0 bản ghi mới |
| Bỏ qua khoản mượn đã trả | Đạt |
| Đánh dấu nhắc hạn đã gửi | Đạt; không còn trong danh sách pending |
| Xử lý ngoại lệ và từ chối ngày không hợp lệ | Đạt; ngày không hợp lệ trả HTTP 422 |

- `tests/test_tv2_reminders.py`: 5/5 test đạt.
- Kiểm thử cục bộ ngày 21/12/2026: 105/105 test Python đạt trên SQLite tạm (chế độ offline, thư mục tạm riêng); 13/13 ca giao diện trợ lý bằng Node.js.
- Test sử dụng CSDL tạm; không thay đổi dữ liệu demo.
- Đây là bằng chứng kiểm thử chức năng, không phải kết quả benchmark hiệu năng.
- Chưa xác nhận gửi email/SMS thực tế hoặc vận hành Task Scheduler trên môi trường triển khai.
