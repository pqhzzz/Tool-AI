# Data card — dữ liệu mô phỏng CK10 v0.1
Nguồn: scripts/sinh_du_lieu_mau.py; seed 2026; toàn bộ mã người dùng giả. Khoảng lịch mô phỏng 16 tuần từ 01/09/2026, UTC+7; không phải lịch học thật.
- rooms.csv: 8 phòng; assets.csv: 1.500 tài sản có mã, loại, vị trí, trạng thái, người phụ trách.
- bookings.csv: lịch giả không chồng lấn theo slot 2 giờ.
- loans.csv: 300 lượt, 20 ca chưa trả quá hạn tính tại 06/12/2026.
- inventory_scans.csv: lượt quét LAB01; inventory_truth.csv: 5 thiếu + 5 sai phòng. Giữ tập truth riêng khi đánh giá; không cho agent đọc nhãn.

Bốn phép kiểm gồm khóa trùng, định dạng/trạng thái không chuẩn, ô thiếu bắt buộc,
khóa ngoại/ngoại lai; kiểm tra thêm khoảng thời gian đặt phòng, ngày mượn-trả và
đối chiếu inventory truth. Chạy bằng:

```bash
python scripts/kiem_tra_du_lieu.py
python scripts/sinh_du_lieu_mau.py --seed 2026 --data-dir out/seed-2026
python scripts/kiem_tra_du_lieu.py --data-dir out/seed-2026
```

Kết quả baseline ngày 07/12/2026: 2.893 bản ghi trên 6 bảng, không phát hiện lỗi.
Sinh lại vào thư mục riêng với seed 2026 cho sáu CSV giống từng byte với bản trong kho
(896 lượt đặt, 179 lượt quét). Không đưa các cột nhãn `planted_error`,
`planted_overdue` hoặc bảng truth vào đầu vào mô hình.
Kết quả này chỉ áp dụng cho dữ liệu mô phỏng hiện tại và phải chạy lại khi seed,
schema hoặc dữ liệu thay đổi. Chỉ dành cho demo, không đại diện phân bố tài sản thật.
