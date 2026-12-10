# Data Card — dữ liệu mô phỏng CK10

Dữ liệu dùng mã người dùng giả và lịch mô phỏng 16 tuần từ 01/09/2026 theo giờ Việt Nam. Mốc chấm quá hạn là 06/12/2026.

| Tập | Seed | Phòng | Tài sản | Lượt đặt | Lượt mượn | Lượt quét | Nhãn kiểm kê | Tổng CSV | Dòng khớp SQLite |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 2026 | 8 | 1.500 | 896 | 300 | 179 | 10 | 2.893 | 2.883 |
| Đánh giá độc lập | 2027 | 8 | 1.500 | 905 | 300 | 176 | 10 | 2.899 | 2.889 |

- **Đối chiếu dữ liệu.** Kiểm tra khóa, ô bắt buộc, trạng thái, lịch chồng lấn và ngày mượn/trả. Đối chiếu từng dòng nghiệp vụ với SQLite mới, chuẩn hóa giờ đặt sang UTC và ô ngày trả trống sang `NULL`.
- **Sau thao tác AI.** 3/3 ca đặt phòng, mượn và trả giữ đúng trạng thái dự kiến. Đề xuất và cấp token chưa ghi dữ liệu nghiệp vụ. Xác nhận cập nhật đúng bản ghi và việc dùng lại token bị từ chối. Phản hồi mô hình được giả lập, còn xác nhận và ghi SQLite chạy thật trên DB tạm. Ca mượn xác minh ngày xác nhận và hạn trả sau 7 ngày được lưu qua nghiệp vụ Backend.
- **Tập độc lập.** Backend tìm đúng 10/10 chênh lệch kiểm kê LAB01 (5 thiếu, 5 sai phòng) và 20/20 phiếu quá hạn, với 0 dương tính giả cho cả hai. Seed 2027 sinh dữ liệu riêng bằng cùng bộ sinh, nên kết quả đo độ đúng của truy vấn trên dữ liệu mô phỏng và chưa đo độ chính xác của mô hình hoặc khả năng áp dụng cho dữ liệu thật.
- **Cách ly ground truth.** Script chấm giữ `inventory_truth.csv`, `planted_error` và `planted_overdue` ở phía đánh giá. Mỗi lần chạy dùng thư mục CSV nghiệp vụ được xuất theo danh sách cột cho phép và một SQLite tạm riêng. Agent, RAG và bộ truy vấn nghiệp vụ đọc dữ liệu đã lọc.

```bash
python scripts/kiem_tra_du_lieu.py
python scripts/sinh_du_lieu_mau.py --seed 2026
python scripts/kiem_tra_du_lieu.py --data-dir out/seed-2026 --evaluation-seed 2027
```

Bộ sinh mặc định ghi vào `out/seed-<seed>`. Kiểm tra chỉ đọc CSV nguồn và tự dọn tập đánh giá cùng các DB tạm sau khi chạy.
