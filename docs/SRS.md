# SRS rút gọn — CK10 (bản nháp)
## 1. Vấn đề và mục tiêu
Theo đề CK10 trang 14–15, quản lý thủ công dễ trùng lịch, chậm kiểm kê, quá hạn mượn. Chưa có khảo sát thực tế; sử dụng dữ liệu mô phỏng.
## 2. Vai trò (đề xuất)
| Vai trò | Quyền |
|---|---|
| Sinh viên/giảng viên | Tra cứu, đặt phòng, mượn/trả theo quyền, kiểm kê cá nhân, xem yêu cầu của mình |
| Chuyên viên | Kiểm kê, quản lý tài sản, xử lý ngoại lệ |
| Quản trị | Cấu hình, xem báo cáo và nhật ký; không xóa audit qua ứng dụng |
## 3. Chức năng
| Mã | Mô tả | Nghiệm thu |
|---|---|---|
| F1 | Danh mục QR, quét điện thoại, kiểm kê | Phát hiện 100% chênh lệch cài sẵn |
| F2 | Đặt phòng | Không trùng trong 50 yêu cầu đồng thời |
| F3 | AI đặt phòng/mượn, xác nhận | 0 ghi qua agent khi chưa xác nhận |
| F4 | Nhắc trả, quá hạn, hàng đợi | Chạy lại không tạo nhắc trùng |
| F5 | Dashboard, đề xuất điều chuyển | Chỉ số có hợp đồng, SQL kiểm tay |
## 4. Phi chức năng
API /docs; CORS giới hạn; xác thực và phân quyền; SQLite ràng buộc; audit append-only; chế độ offline an toàn; ≥15 test; CI cho PR.
## 5. Phạm vi
Demo bằng dữ liệu giả; chưa tích hợp SSO, email thật hay hệ thống tài sản thật. Đề xuất M8, M9, M10 ngoài M1–M6. M10 cần nhóm xác nhận.
## 6. Rủi ro
Trùng lịch, giả danh, prompt injection, nhắc trùng, QR giả. Các quy tắc cụ thể trong spec là dự thảo cần nhóm duyệt.
