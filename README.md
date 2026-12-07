# CK10 · Quản lý tài sản, thiết bị và đặt phòng thí nghiệm

CSE3051 – Các công cụ trong AI | Trường Đại học Việt Nhật

**Trạng thái:** bộ khung khởi tạo, chưa phải sản phẩm v1.0. Chỉ có API sức khỏe và dữ liệu mô phỏng; F1–F5 chưa triển khai. Không dùng dữ liệu thật.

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
Mở http://127.0.0.1:8000/docs hoặc /api/suc-khoe. Chưa có giao diện nghiệp vụ. Không cần Ollama để chạy test mẫu.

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
