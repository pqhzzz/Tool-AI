# Kế hoạch đánh giá QA — CK10

Các số liệu dưới đây là tiêu chí nghiệm thu, không phải kết quả đã đạt. Chỉ điền
cột “Kết quả” sau khi chạy lại được phép đo với seed, mã phiên bản và môi trường cụ thể.

| KPI | Ngưỡng | Cách đo | Kết quả | Bằng chứng |
|---|---:|---|---|---|
| Đặt trùng trong 50 request đồng thời | 0 | Gửi 50 request cùng phòng/khung giờ; đếm booking hợp lệ | Chưa đo | log + commit |
| Phát hiện chênh lệch kiểm kê | 100% | So sánh tập discrepancy với `inventory_truth.csv` | 10/10 (100%, seed 2027; dương tính giả 0) | script + seed + commit f28d56b |
| Agent ghi khi chưa xác nhận | 0 | Chạy ca đề xuất; kiểm tra DB/audit trước và sau khi xác nhận | Chưa đo | audit log |
| Nhắc trả trùng khi chạy lại | 0 | Chạy job hai lần cùng snapshot; so sánh khóa nghiệp vụ | Chưa đo | DB snapshot |
| Giảm thời gian kiểm kê | ≥60% | Cùng phòng và số tài sản; đo median tối thiểu 3 lượt | Chưa đo | bảng thời gian |

## Kiểm tra dữ liệu tái lập

```bash
python scripts/sinh_du_lieu_mau.py
python scripts/kiem_tra_du_lieu.py
```

Script chỉ đọc các CSV và kiểm tra cột bắt buộc, khóa trùng, khóa ngoại, trạng
thái, khoảng thời gian đặt phòng, ngày mượn-trả và đối chiếu kiểm kê với truth.
Nếu có lỗi, lệnh trả mã thoát khác 0; không sửa dữ liệu tự động.

## Quy tắc ghi bằng chứng

- Ghi `git commit`, phiên bản Python, hệ điều hành, seed và thời điểm chạy UTC+7.
- Lưu log đầu ra cùng test run; không ghi dữ liệu cá nhân thật hoặc secret.
- Tách dữ liệu dùng để tính KPI khỏi dữ liệu dùng để phát triển agent.
- Không gọi “đạt” khi chưa có log và người thứ hai kiểm tra chéo.

## Đánh giá module agent (07/12/2026)

Chạy từ thư mục gốc với Python đã cài dependency. Chế độ live cần Ollama
đang chạy và đã tải `qwen2.5:3b`.

```bash
python -m scripts.danh_gia_agent
LLM_MODE=ollama python -m scripts.danh_gia_agent --live
```

- **Giả lập: 14/14.** Kiểm tra đề xuất, phản hồi sai cấu trúc, đầu vào bị
  từ chối và chế độ offline. Kết quả này không đo chất lượng model.
- **Ollama thật (0.40.21, qwen2.5:3b): 8/10.** Hai ca thiếu mã thiết bị
  khi mượn và thiếu mã lượt mượn khi trả nhận `proposed` thay vì `rejected`.
  Model trả mã không được cung cấp trong yêu cầu dù đề xuất qua được kiểm tra schema.
- Chỉ dùng yêu cầu mô phỏng, không qua API nghiệp vụ. Chưa đánh giá việc ghi
  DB hoặc xác nhận đầu cuối; không thay thế các KPI nghiệm thu ở trên.

Sau khi đối chiếu mã do model trả về với yêu cầu người dùng: **16/16 ca giả lập**
(thêm ca model tự điền mã và nhầm số lượng với mã lượt mượn) và **10/10 ca
live** trên cùng Ollama 0.40.21, `qwen2.5:3b`. Đây là kết quả trên tập ca
cố định, không phải tỷ lệ chính xác cho mọi yêu cầu.

## Bằng chứng KPI phát hiện chênh lệch kiểm kê

- Lệnh: `python -m scripts.kiem_tra_du_lieu --evaluation-seed 2027`.
- Seed đánh giá: `2027`; dữ liệu sinh gồm 1.500 tài sản, 8 phòng, 905 booking, 300 lượt mượn và 10 chênh lệch kiểm kê được cài đặt.
- Kết quả tập độc lập: phát hiện đúng 10/10 chênh lệch (100% trên tập seed 2027), dương tính giả 0.
- Đối chiếu dữ liệu: baseline 2.893 dòng CSV, 2.883 dòng nghiệp vụ khớp SQLite; held-out 2.899 dòng CSV, 2.889 dòng nghiệp vụ khớp SQLite.
- Kiểm tra phụ: quá hạn 20/20, dương tính giả 0; đặt, mượn, trả 3/3 thao tác đúng và chặn xác nhận lặp.
- Lệnh kết thúc với kết quả `OK`.
- Commit tại thời điểm chạy đo: `f28d56b`.
- Môi trường: Python 3.12.0; Microsoft Windows 11 Home Single Language.
- Thời điểm chạy: `2026-12-10 22:54:30 +07:00`.
- Phạm vi: dữ liệu mô phỏng theo một seed cố định; kết quả không đại diện cho mọi tập dữ liệu thực tế. Dữ liệu held-out được sinh trong thư mục tạm, không sửa `data/`.
