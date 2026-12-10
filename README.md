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
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/sinh_du_lieu_mau.py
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

Ví dụ đặt phòng: “Đặt LAB01 từ 08:00 đến 10:00 ngày 08/12/2027, múi giờ +07:00.”
Hoặc nêu hai thời điểm ISO 8601 có offset. Thiếu ngày/giờ/múi giờ hoặc giờ
model đề xuất không khớp thì không cấp phiếu. Ba công cụ Ollama chỉ đọc phòng,
tài sản và lượt mượn của chính người dùng. Trước khi ghi, máy chủ kiểm tra lại
quyền và xung đột trong cùng transaction với việc tiêu phiếu.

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
