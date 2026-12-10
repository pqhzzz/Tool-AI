# Kế hoạch đánh giá QA — CK10

Các số liệu dưới đây là tiêu chí nghiệm thu, không phải kết quả đã đạt. Chỉ điền
cột “Kết quả” sau khi chạy lại được phép đo với seed, mã phiên bản và môi trường cụ thể.

| KPI | Ngưỡng | Cách đo | Kết quả | Bằng chứng |
|---|---:|---|---|---|
| Đặt trùng trong 50 request đồng thời | 0 | Gửi 50 request cùng phòng/khung giờ; đếm booking hợp lệ | Chưa đo | log + commit |
| Phát hiện chênh lệch kiểm kê | 100% | So sánh tập discrepancy với `inventory_truth.csv` | Chưa đo | log script + seed |
| Agent ghi khi chưa xác nhận | 0 | Chạy ca đề xuất; kiểm tra DB/audit trước và sau khi xác nhận | Chưa đo | audit log |
| Nhắc trả trùng khi chạy lại | 0 | Chạy job hai lần cùng snapshot; so sánh số reminder/exception được tạo | 0 bản ghi trùng (lần 2 tạo thêm 0 reminder, 0 exception) | test + commit 8463368 |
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

## Bằng chứng KPI nhắc trả trùng

- Test: `tests/test_tv2_reminders.py::test_reminders_are_idempotent_and_ignore_returned_loans`.
- Kết quả: `1 passed`.
- Lần chạy đầu tạo 1 reminder và 1 exception cho khoản vay quá hạn chưa trả.
- Chạy lại cùng dữ liệu và cùng ngày đánh giá: tạo thêm 0 reminder và 0 exception.
- Danh sách pending có đúng 1 reminder cho khoản vay chưa trả; khoản vay đã trả không xuất hiện.
- Danh sách exception open có đúng 1 exception cho khoản vay chưa trả.
- Thời điểm đo: `2026-12-10 23:11:05 +07:00`.
- Commit tại thời điểm đo: `8463368`.
- Môi trường: Python 3.12.0; Microsoft Windows 11 Home Single Language.
- Phạm vi: xác nhận idempotency trên SQLite tạm bằng test tích hợp; không đo việc gửi email/SMS hay hiệu năng job production.
