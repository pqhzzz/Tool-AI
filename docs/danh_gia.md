# Kế hoạch đánh giá QA — CK10

Các số liệu dưới đây là tiêu chí nghiệm thu, không phải kết quả đã đạt. Chỉ điền
cột “Kết quả” sau khi chạy lại được phép đo với seed, mã phiên bản và môi trường cụ thể.

| KPI | Ngưỡng | Cách đo | Kết quả | Bằng chứng |
|---|---:|---|---|---|
| Đặt trùng trong 50 request đồng thời | 0 | Gửi 50 request cùng phòng/khung giờ; đếm booking hợp lệ | 0 booking trùng (1 tạo thành công, 49 bị từ chối) | test concurrency; commit `8463368` |
| Phát hiện chênh lệch kiểm kê | 100% | So sánh tập discrepancy với `inventory_truth.csv` | Chưa đo | log script + seed |
| Agent ghi khi chưa xác nhận | 0 | Đối chiếu snapshot bảng nghiệp vụ trước/sau xác nhận; thử xác nhận lặp | 0 ghi nghiệp vụ trước xác nhận (3/3 luồng) | script + commit 8463368 |
| Nhắc trả trùng khi chạy lại | 0 | Chạy job hai lần cùng snapshot; so sánh khóa nghiệp vụ | Chưa đo | DB snapshot |
| Giảm thời gian kiểm kê | ≥60% | Cùng phòng và số tài sản; đo median tối thiểu 3 lượt | Chưa đo | bảng thời gian |

### Bằng chứng KPI F2 — 50 request đặt phòng đồng thời

- Test: `tests/test_tv2_bookings.py::test_booking_concurrent_50_requests_no_overlap`.
- Kết quả: `1 passed` trong 2.19 giây; 1 request HTTP 201, 49 request HTTP 409.
- Database SQLite tạm: xác nhận đúng 1 booking cho phòng và khung giờ được gửi đồng thời.
- Commit khi chạy: `8463368`.
- Môi trường: Python 3.12.0; Microsoft Windows 11 Home Single Language.
- Thời điểm chạy: `2026-12-10 22:46:31 +07:00`.
- Seed: Không áp dụng; test không dùng dữ liệu ngẫu nhiên, sử dụng database tạm.
- Cảnh báo: một `DeprecationWarning` từ Starlette/AnyIO; không ảnh hưởng kết quả test.
- Phạm vi: xác nhận tính đúng đắn khi có request đồng thời, không phải benchmark tải production.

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

## Bằng chứng KPI Agent xác nhận trước khi ghi

- Lệnh: `python -m scripts.kiem_tra_du_lieu --evaluation-seed 2027`.
- Kết quả: `3/3` luồng đặt phòng, mượn thiết bị và trả thiết bị giữ nguyên snapshot bảng nghiệp vụ trước khi xác nhận.
- Sau xác nhận, dữ liệu thay đổi đúng theo thao tác dự kiến; xác nhận lại cùng token bị từ chối (`409`).
- Script kết thúc `OK`.
- Cơ sở dữ liệu kiểm thử được tạo trong thư mục tạm; không ghi vào database dự án.
- Cơ chế LLM được mock để kiểm tra luồng Agent và cổng xác nhận; đây không phải kiểm thử Ollama live.
- Phạm vi KPI: không có ghi dữ liệu nghiệp vụ trước xác nhận. Sự kiện audit `agent.proposed` vẫn được ghi để lưu dấu đề xuất; script không đối chiếu độc lập bảng audit.
- Commit tại thời điểm chạy: `8463368`.
- Môi trường: Python 3.12.0; Microsoft Windows 11 Home Single Language.
- Thời điểm chạy: `2026-12-10 23:04:31 +07:00`.
