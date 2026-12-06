# Kiến trúc dự kiến
```mermaid
flowchart LR
 U[Web/mobile browser] --> API[FastAPI]
 API --> AUTH[Phân quyền]
 AUTH --> CORE[Đặt phòng, tài sản, mượn trả]
 AUTH --> AI[Agent đề xuất]
 AI --> LLM[Ollama]
 AI --> GATE[Cổng xác nhận]
 GATE --> CORE
 CORE --> DB[(SQLite)]
 JOB[Nhắc hạn theo lịch] --> DB
 DB --> REPORT[Dashboard]
```
## Bảng dự kiến
users, rooms, assets (mã QR UNIQUE, owner FK), bookings (start < end, kiểm tra overlap khi ghi trong transaction BEGIN IMMEDIATE; bổ sung trigger), loans (partial UNIQUE cho lượt chưa trả), inventory_sessions, inventory_scans (UNIQUE phiên+mã), confirmations (gắn người dùng, hết hạn, dùng một lần), reminders (UNIQUE khóa nghiệp vụ), exceptions, audit_log (append-only qua quyền/trigger). Mọi câu SQL dùng tham số.
## API dự kiến
GET /api/rooms, GET/POST /api/bookings, GET /api/assets, GET /api/assets/{id}/qr, POST /api/inventory, POST /api/loans, POST /api/loans/{id}/return, POST /api/agent/propose, POST /api/agent/confirm, GET /api/exceptions, GET /api/reports. Hiện chỉ /api/suc-khoe hoạt động.
