# Data card — dữ liệu mô phỏng CK10 v0.1
Nguồn: scripts/sinh_du_lieu_mau.py; seed 2026; toàn bộ mã người dùng giả. Khoảng lịch mô phỏng 16 tuần từ 01/09/2026, UTC+7; không phải lịch học thật.
- rooms.csv: 8 phòng; assets.csv: 1.500 tài sản có mã, loại, vị trí, trạng thái, người phụ trách.
- bookings.csv: lịch giả không chồng lấn theo slot 2 giờ.
- loans.csv: 300 lượt, 20 ca chưa trả quá hạn tính tại 06/12/2026.
- inventory_scans.csv: lượt quét LAB01; inventory_truth.csv: 5 thiếu + 5 sai phòng. Giữ tập truth riêng khi đánh giá; không cho agent đọc nhãn.

Bốn phép kiểm dự kiến: khóa trùng, định dạng/trạng thái không chuẩn, ô thiếu bắt buộc, khóa ngoại/ngoại lai. Chưa có script hồ sơ dữ liệu và chưa có kết quả bốn phép kiểm. Chỉ dành cho demo, không đại diện phân bố tài sản thật.
