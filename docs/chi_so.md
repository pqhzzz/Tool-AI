# Hợp đồng chỉ số (nháp)
| Chỉ số | Tử số | Mẫu số/đơn vị | Phạm vi |
|---|---|---|---|
| Hiệu suất phòng | Phút đặt hợp lệ trong giờ mở | Tổng phút mở của phòng | Tuần/học kỳ, loại bỏ hủy |
| Hiệu suất thiết bị | Phút được mượn hợp lệ | Phút thiết bị khả dụng | Tuần/học kỳ, loại bỏ bảo trì |
| Phát hiện chênh lệch | Số lỗi cài sẵn phát hiện đúng | Tổng lỗi cài sẵn | Tập kiểm cố định |
| Giảm thời gian kiểm kê | Thời gian cũ - mới | Thời gian cũ | Cùng một phòng, cùng số lượng |
Các KPI định lượng phía trên chưa có kết quả đo; cần bổ sung SQL, ca tính tay, quy ước múi giờ, n và trục từ 0.

## Bằng chứng kiểm thử F4/M9

| Nội dung kiểm thử | Kết quả |
|---|---|
| Phân quyền API nhắc hạn | 401 khi chưa đăng nhập; 403 với member; 200 với specialist |
| Chống tạo nhắc hạn và ngoại lệ trùng | Lần đầu tạo 1 nhắc hạn và 1 ngoại lệ; lần chạy lại tạo 0 bản ghi mới |
| Bỏ qua khoản mượn đã trả | Đạt |
| Đánh dấu nhắc hạn đã gửi | Đạt; không còn trong danh sách pending |
| Xử lý ngoại lệ và từ chối ngày không hợp lệ | Đạt; ngày không hợp lệ trả HTTP 422 |

- `tests/test_tv2_reminders.py`: 5/5 test đạt.
- Toàn bộ dự án: 56/56 test đạt.
- Test sử dụng CSDL tạm; không thay đổi dữ liệu demo.
- Đây là bằng chứng kiểm thử chức năng, không phải kết quả benchmark hiệu năng.
- Chưa xác nhận gửi email/SMS thực tế hoặc vận hành Task Scheduler trên môi trường triển khai.
