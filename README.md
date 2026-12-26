# CK10 · Quản lý tài sản, thiết bị và đặt phòng thí nghiệm

CSE3051 – Các công cụ trong AI | Trường Đại học Việt Nhật

**Trạng thái:** bản demo có API sức khỏe, tra cứu danh mục và đặt phòng/mượn trả qua đề xuất có xác nhận, dùng SQLite và dữ liệu mô phỏng.

## Mục tiêu
Quản lý tài sản QR, kiểm kê chênh lệch, đặt phòng chống trùng, trợ lý AI có xác nhận, nhắc trả và dashboard.

## Thành viên
| Họ tên | Mã SV | Vai trò | Phụ trách |
|---|---|---|---|
| Nguyễn Hữu Trung Hiếu | 22110126 | PM | Kế hoạch, Git, tài liệu |
| Phạm Minh Giang | 22110119 | Backend | API, CSDL, đặt phòng |
| Phan Quang Hoàng | 22110129 | AI/Dữ liệu | Ollama, agent, seed, đánh giá |
| Nguyễn Như Nguyên | 23110206 | Frontend | Giao diện, QR, dashboard |
| Nguyễn Hữu Trung Hiếu | 22110126 | QA/Quản trị | Kiểm thử, rủi ro, ROI |

Điền theo phân công thật; có thể kiêm nhiệm theo sổ tay.

## Chạy trên Windows PowerShell (Python 3.12 đề xuất)
Nếu đã có CSDL, chạy `python -c "from app.agent_store import initialize; initialize()"` bằng môi trường dự án trước khi khởi động lại để thêm cột lưu kết quả kiểm kê mà không nạp lại CSV.
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/sinh_du_lieu_mau.py
.\.venv\Scripts\python.exe scripts/chuan_bi_jsqr.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Mở http://127.0.0.1:8000/labdesk/ để đăng nhập. Trước lần đầu, quản trị máy chủ chạy `python -m app.accounts --user LAB-STAFF --role specialist` rồi nhập mật khẩu để tạo tài khoản có quyền nhắc trả. Dùng vai trò `member` cho tài khoản mượn thiết bị và đặt phòng. Xem [hướng dẫn sử dụng](docs/huong_dan_su_dung.md). Không cần Ollama để chạy test tự động.

## Thử agent và RAG trong Swagger

Chạy `python -m app.agent_store --user USER001` trên máy chủ demo để khởi tạo
DB từ CSV và cấp bearer token cho USER001. Lần chạy tiếp theo không nạp đè DB.
Giữ kín token, nhập vào **Authorize** trong Swagger. Chỉ người có quyền quản trị
máy chủ được chạy lệnh cấp token; đây không phải hệ thống đăng nhập production.

| Endpoint POST | Ví dụ JSON | Kết quả |
|---|---|---|
| `/api/agent/propose` | `{"request":"Cho tôi mượn TS0004"}` | Đề xuất hợp lệ trả phiếu `token` có hạn 5 phút; chưa ghi booking/loan. Offline trả `unavailable`. |
| `/api/agent/confirm` | `{"token":"<token của đề xuất>"}` | Sau khi người dùng kiểm tra nội dung và đồng ý: cùng bearer token của người sở hữu, dùng phiếu một lần. |
| `/api/rag/ask` | `{"question":"TS0001 ở phòng nào?"}` | Tra cứu danh mục và phòng trống trong SQLite, ví dụ nguồn `assets#TS0001`. Câu hỏi về lượt mượn cần Bearer token. |

RAG lọc theo mã, loại thiết bị và trạng thái, không cần vector DB. Ví dụ hỏi
“Có bao nhiêu laptop đang bảo trì tại LAB01?”: API đếm toàn bộ bản ghi khớp,
trả `total`, tên CSV và tối đa 5 nguồn minh họa, không gọi Ollama. Không hỗ trợ
đếm giao dịch, kiểm tra lịch trống hay tra cứu người mượn. Model chỉ
chọn nguồn; không có Ollama vẫn trả kết quả trích xuất. Chạy kiểm tra API bằng
`python -m scripts.danh_gia_rag` với bộ CSV mẫu.

Tra cứu sức chứa: “Tìm phòng cho 65 người” lọc các phòng có ít nhất 65 chỗ;
“Đếm phòng tối đa 40 chỗ” đếm theo giới hạn trên. Kết quả không phản ánh lịch trống.

### Hội thoại nhiều lượt

Trong LabDesk, thử gửi lần lượt **“Tôi muốn đặt phòng” → “Cho 40 người” →
“Chiều mai từ 2 giờ rưỡi đến 4 giờ” → một mã phòng trong danh sách**.
Trợ lý kiểm tra lịch và sức chứa, không tự chọn phòng. Bạn có thể dùng “thứ hai
tuần sau lúc 8h trong 90 phút” hoặc “ngày 08/12/2030 8h–10h”. Giờ địa phương
là UTC+7. Trong phiên, lệnh đặt phòng có đuôi +07:00 được phân tích cục bộ.
Với hai mốc ISO 8601 hoặc múi giờ khác, máy chủ đối chiếu
thời điểm do Ollama trả về với câu gốc.

- Khi gọi API, tạo một UUID và gửi cùng `session_id` cho từng lượt ở
  `/api/agent/propose` và `/api/rag/ask` sau khi đăng nhập. Bỏ trường này nếu
  muốn hỏi từng câu độc lập. `clarify` là hỏi thêm, `answered` là kết quả đọc;
  chỉ `proposed` mới có phiếu chờ xác nhận.
- SQLite lưu bản nháp và tối đa 4 cặp hỏi/đáp rút gọn theo tài khoản và phiên.
  Hết hạn sau 10 phút không cập nhật; dọn bản ghi hết hạn khi lưu phiên.
  Gửi “Làm lại” để xóa ngữ cảnh, không hủy lịch hoặc thu hồi phiếu đã cấp.
  Lịch sử có thể được gửi đến máy chủ Ollama đã cấu hình. Không nhập bí mật.
- Thử “Mượn máy chiếu ở LAB04” rồi chọn mã TS; hoặc “TS0004 nằm ở phòng nào
  và phòng đó có bao nhiêu chỗ?”. Các mẫu rõ nghĩa xử lý được khi offline.
  Với câu khó, Ollama hỗ trợ phân loại và có thể gọi tối đa 5 công cụ đọc
  trong 3 vòng. Phản hồi sai định dạng được thử lại một lần theo JSON Schema.
  Trước khi ghi, máy chủ kiểm tra lại quyền và xung đột trong cùng giao dịch
  với việc tiêu phiếu.

Đánh giá trong PowerShell với mô hình đã cài trên máy:

```powershell
ollama pull qwen3.5:4b
$env:MO_HINH_SINH = "qwen3.5:4b"
python -m scripts.danh_gia_agent --live --dialog
```

`--dialog` chạy cả bộ định tuyến hội thoại với SQLite tạm, không xác nhận
giao dịch. Bỏ `--dialog` để đo riêng luồng đề xuất qua mô hình và bộ kiểm tra
đầu ra. Bỏ `--live` để dùng phản hồi giả lập.

Chạy `python -m pytest -q scripts/test_agent_e2e.py` để đối chiếu bảng nghiệp vụ
trước/sau xác nhận trên DB tạm. Các ca này không chứng minh bộ lọc phát hiện
100% prompt injection, và không thay thế kết quả trên bộ nhiệm vụ chính thức.

## Nghiệm thu (chưa đo)
| KPI | Ngưỡng | Kết quả |
|---|---|---|
| Đặt trùng trong 50 yêu cầu đồng thời | 0 | Chưa đo |
| Phát hiện chênh lệch kiểm kê cài sẵn | 100% | Chưa đo |
| Agent ghi không xác nhận | 0 | Chưa đo |
| Giảm thời gian kiểm kê mô phỏng | ≥60% | Chưa đo |

## Tài liệu
[Đặc tả](spec.md) · [SRS](docs/SRS.md) · [Kiến trúc](docs/kien_truc.md) · [Data card](docs/data_card.md) · [Kế hoạch triển khai](docs/backlog.md) · [Chỉ số](docs/chi_so.md) · [Đánh giá](docs/danh_gia.md) · [Quản trị](docs/ho_so_quan_tri.md) · [ROI](docs/roi.md) · [Khai báo AI](docs/khai_bao_ai.md)

## Quy trình
Issue → spec/test đỏ commit riêng → mã → PR <200 dòng → CI → người khác duyệt → merge. Không tạo lịch sử hoặc bằng chứng giả. Xem AGENTS.md.
