
# Kiến trúc hệ thống CK10 – Lab Asset Management

## 1. Tổng quan kiến trúc

Hệ thống sử dụng FastAPI làm backend, SQLite làm cơ sở dữ liệu,
CSV làm nguồn dữ liệu mô phỏng và Ollama làm mô hình AI chạy cục bộ.

### Sơ đồ kiến trúc

```mermaid
flowchart TD
    USER[Web / Mobile Browser] --> API[FastAPI]

    API --> PUBLIC[Public APIs]
    PUBLIC --> HEALTH[Health Check]
    PUBLIC --> ROOMS[Danh sách phòng]
    PUBLIC --> RAG[RAG tra cứu M7]
    RAG --> CSV[CSV Dataset]
    RAG -. Ollama nếu khả dụng .-> OLLAMA[Ollama - Local LLM]

    API --> AUTH[Bearer Authentication]
    AUTH --> OWNER[Người dùng đã xác thực]

    OWNER --> BOOKING[Đặt phòng F2]
    OWNER --> ASSET[Quản lý tài sản F1]
    OWNER --> INVENTORY[Kiểm kê QR F1]
    OWNER --> AGENT[Agent đề xuất F3]

    OWNER --> ROLE{specialist hoặc admin?}
    ROLE -->|Có| REMINDER[Nhắc hạn và ngoại lệ F4]
    ROLE -->|Có| AUDIT[Audit API]
    ROLE -->|Không| DENIED[403 Forbidden]

    AGENT --> OLLAMA
    AGENT --> GATE[Cổng xác nhận]
    GATE --> BOOKING
    GATE --> ASSET

    BOOKING --> DB[(SQLite)]
    ASSET --> DB
    INVENTORY --> DB
    REMINDER --> DB
    AUDIT --> DB
    GATE --> DB

    DB --> AUDITLOG[Audit Log - Append Only]
    DB -. dữ liệu cho báo cáo .-> REPORT[Dashboard F5 - Chưa có Reports API]
```

## 2. Các thành phần chính

| Thành phần | Module | Trách nhiệm |
|---|---|---|
| API khởi tạo | `app/main.py` | Tạo FastAPI, đăng ký router và xử lý lỗi |
| Kết nối CSDL | `app/db.py` | SQLite connection, migration, trigger và index |
| Nghiệp vụ CSDL | `app/db_ops.py` | CRUD tài sản, booking, loan, kiểm kê, nhắc hạn |
| Đặt phòng | `app/dat_phong.py` | API phòng và đặt phòng F2 |
| Tài sản | `app/tai_san.py` | Danh mục, QR, mượn và trả thiết bị |
| Kiểm kê | `app/kiem_ke.py` | Tạo phiên, quét QR, đối chiếu và hoàn tất |
| Tự động hóa | `app/tu_dong.py` | Nhắc trả, danh sách và xử lý ngoại lệ |
| Xác thực | `app/auth.py` | Bearer authentication và phân quyền nhân viên |
| Agent | `app/agent.py`, `app/agent_store.py` | Đề xuất và xác nhận thao tác ghi |
| Audit | `app/audit_ops.py` | Ghi và đọc nhật ký append-only |
| RAG | `app/rag.py` | Tra cứu CSV và sử dụng Ollama nếu khả dụng |
| LLM | `app/llm.py` | Kết nối Ollama, kiểm tra trạng thái online/offline |

## 3. Cơ sở dữ liệu SQLite

### 3.1. Các bảng

| Bảng | Khóa chính | Chức năng |
|---|---|---|
| `users` | `user_id` | Tài khoản và vai trò |
| `rooms` | `id` | Phòng thí nghiệm, sức chứa |
| `assets` | `id` | Danh mục tài sản, phòng, trạng thái, QR |
| `bookings` | `id` | Lịch đặt phòng |
| `loans` | `id` | Phiếu mượn và trả thiết bị |
| `inventory_sessions` | `session_id` | Phiên kiểm kê |
| `inventory_scans` | `(session_id, asset_id)` | Chi tiết mã tài sản đã quét |
| `confirmations` | `hash` | Phiếu chờ xác nhận của Agent |
| `agent_credentials` | `hash` | Thông tin xác thực Agent |
| `reminders` | `id` | Nhắc trả quá hạn |
| `exceptions` | `id` | Hàng đợi ngoại lệ |
| `audit_log` | `id` | Nhật ký kiểm toán |
| `schema_migrations` | `version` | Theo dõi phiên bản migration |
| `agent_schema_v1` | Không có PK | Metadata schema Agent cũ |

### 3.2. Quan hệ khóa ngoại

- `assets.room` tham chiếu `rooms.id`.
- `bookings.room` tham chiếu `rooms.id`.
- `loans.asset` tham chiếu `assets.id`.
- `inventory_sessions.room_id` tham chiếu `rooms.id`.
- `inventory_sessions.created_by` tham chiếu `users.user_id`.
- `inventory_scans.session_id` tham chiếu `inventory_sessions.session_id`.
- `inventory_scans.asset_id` tham chiếu `assets.id`.
- `inventory_scans.scanned_room` tham chiếu `rooms.id`.
- `reminders.loan_id` tham chiếu `loans.id`.
- `exceptions.loan_id` tham chiếu `loans.id`.
- `audit_log.actor_id` tham chiếu `users.user_id`.

Các trường `owner` trong `bookings`, `loans`, `confirmations` và `agent_credentials` hiện chưa có khóa ngoại đến `users`.

### 3.3. Ràng buộc và tính toàn vẹn

| Ràng buộc | Mục đích |
|---|---|
| PRIMARY KEY | Định danh duy nhất |
| CHECK `bookings.start < bookings.end` | Thời điểm bắt đầu phải trước thời điểm kết thúc |
| CHECK `exceptions.status IN ('open', 'resolved')` | Giới hạn trạng thái ngoại lệ |
| CHECK `inventory_sessions.status IN ('open', 'completed', 'cancelled')` | Giới hạn trạng thái phiên kiểm kê |
| CHECK `reminders.status IN ('pending', 'sent', 'failed')` | Giới hạn trạng thái nhắc trả |
| UNIQUE index `assets_qr_code_uq` | Không trùng mã QR |
| UNIQUE index `active_loan` | Một tài sản không có hai lượt mượn chưa trả |
| UNIQUE `reminders.idempotency_key` | Không tạo nhắc trả trùng |
| UNIQUE `exceptions.idempotency_key` | Không tạo ngoại lệ trùng |
| PRIMARY KEY `(session_id, asset_id)` | Không quét trùng tài sản trong cùng phiên |
| Booking overlap triggers | Ngăn đặt trùng lịch |
| Asset status triggers | Chỉ chấp nhận trạng thái tài sản hợp lệ |
| Audit triggers | Ngăn UPDATE và DELETE nhật ký |

Các thao tác ghi sử dụng transaction SQLite và câu SQL có tham số `?`.

### 3.4. Cơ chế Agent và audit

- Token Agent được lưu dưới dạng hash.
- Phiếu xác nhận có người sở hữu và thời hạn.
- Token chỉ sử dụng một lần.
- Thao tác ghi chỉ được thực hiện sau khi người dùng xác nhận.
- Audit của thao tác xác nhận được ghi trong cùng transaction với nghiệp vụ.
- `audit_log` sử dụng trigger ngăn sửa và xóa.

## 4. API hiện thực

### 4.1. Kiểm tra và danh mục phòng

| Method | Endpoint | Chức năng |
|---|---|---|
| GET | `/api/suc-khoe` | Kiểm tra trạng thái máy chủ và LLM |
| GET | `/api/rooms` | Danh sách phòng |
| GET | `/api/rooms/busy` | Khung giờ bận theo khoảng ngày, không hiển thị người đặt |

### 4.2. Đặt phòng F2

| Method | Endpoint | Chức năng |
|---|---|---|
| GET | `/api/bookings` | Danh sách lịch đặt của người dùng |
| POST | `/api/bookings` | Tạo lịch đặt |

### 4.3. Quản lý tài sản và mượn trả F1

| Method | Endpoint | Chức năng |
|---|---|---|
| GET | `/api/assets` | Danh sách, lọc tài sản |
| GET | `/api/assets/{asset_id}/qr` | Sinh mã QR PNG |
| GET | `/api/loans` | Danh sách phiếu mượn |
| POST | `/api/loans` | Tạo phiếu mượn |
| POST | `/api/loans/{loan_id}/return` | Trả thiết bị |

### 4.4. Kiểm kê QR F1

| Method | Endpoint | Chức năng |
|---|---|---|
| GET | `/api/inventory` | Danh sách phiên kiểm kê đã hoàn tất của người dùng đăng nhập |
| POST | `/api/inventory` | Tạo phiên kiểm kê |
| POST | `/api/inventory/{session_id}/scans` | Ghi nhận quét QR |
| GET | `/api/inventory/{session_id}` | Xem kết quả đối chiếu |
| POST | `/api/inventory/{session_id}/complete` | Hoàn tất kiểm kê |

`missing_asset_ids`: tài sản thuộc danh mục phòng đang kiểm kê nhưng không được quét; `extra_asset_ids`: tài sản thuộc phòng khác nhưng được quét tại phòng đang kiểm kê; `wrong_room`: tài sản thuộc phòng đang kiểm kê nhưng được quét ở phòng khác. Ba nhóm phân loại các trường hợp riêng biệt, không chồng lấn.

### 4.5. Tự động hóa F4 / M9

| Method | Endpoint | Chức năng |
|---|---|---|
| POST | `/api/reminders/run` | Tạo nhắc trả quá hạn |
| GET | `/api/reminders/pending` | Danh sách nhắc chờ gửi |
| POST | `/api/reminders/{reminder_id}/sent` | Đánh dấu đã gửi |
| GET | `/api/exceptions` | Danh sách ngoại lệ |
| POST | `/api/exceptions/{exception_id}/resolve` | Xử lý ngoại lệ |

Job nhắc trả hiện được kích hoạt qua API. Lịch chạy định kỳ cần được cấu hình bằng cron hoặc Task Scheduler khi triển khai.

### 4.6. Agent F3 / M8 và RAG M7

| Method | Endpoint | Chức năng |
|---|---|---|
| POST | `/api/agent/propose` | Tạo đề xuất |
| POST | `/api/agent/confirm` | Xác nhận đề xuất |
| POST | `/api/rag/ask` | Tra cứu nội quy và danh mục |

### 4.7. Audit và phân quyền

| Method | Endpoint | Quyền |
|---|---|---|
| GET | `/api/audit` | `specialist`, `admin` |

API audit hỗ trợ lọc theo người thực hiện, loại đối tượng, mã đối tượng và giới hạn số bản ghi.

## 5. Xác thực và bảo mật

- Xác thực API bằng Bearer token.
- `current_owner` kiểm tra thông tin xác thực.
- `current_staff` chỉ chấp nhận vai trò `specialist` hoặc `admin`.
- Người dùng mới được cấp vai trò mặc định `member`.
- Không tự động nâng quyền người dùng.
- CORS mặc định chỉ cho phép `http://localhost:5173`.
- Không sử dụng CORS wildcard `*`.
- Không ghi token thật, mật khẩu hoặc secret vào audit.


### 5.1. Phạm vi xác thực theo API

| Phạm vi | API | Điều kiện |
|---|---|---|
| Công khai | `GET /api/suc-khoe`, `GET /api/rooms`, `POST /api/rag/ask` | Không yêu cầu Bearer token |
| Người dùng đã xác thực | Booking, tài sản, QR, mượn/trả, kiểm kê, Agent | Bearer token hợp lệ |
| Nhân viên chuyên trách | Nhắc trả, ngoại lệ, audit | Bearer token hợp lệ và vai trò `specialist` hoặc `admin` |

Các API Agent sử dụng `current_owner` trong `main.py`; các router nghiệp vụ dùng `current_owner` trong `auth.py`. Cả hai cùng xác thực token qua `agent_store.authenticate()`.

## 6. Chế độ Ollama và offline

- `LLM_MODE=auto`: thử kết nối Ollama; khi không khả dụng, Agent chuyển sang `unavailable`, RAG sử dụng chế độ extractive.
- `LLM_MODE=offline`: không sử dụng mô hình; các nghiệp vụ CSDL vẫn hoạt động.
- `LLM_MODE=ollama`: yêu cầu Ollama khả dụng và có mô hình đã cấu hình.

Các API đặt phòng, tài sản, kiểm kê và nhắc trả được xử lý trực tiếp qua CSDL, không phụ thuộc Ollama.

## 7. Những phần chưa triển khai trong mã nguồn hiện tại

- Chưa có endpoint thống kê `/api/reports`.
- Chưa có bảng trạng thái hủy booking.
- Bảng `rooms` chưa có giờ mở cửa.
- Chưa có bảng lịch sử bảo trì thiết bị.
- Chưa có SSO thực tế; xác thực hiện tại dùng Bearer token.
- Chưa có bộ lập lịch nhắc trả tích hợp trong ứng dụng.
- Dashboard F5 cần tích hợp API thống kê do TV3 cung cấp.

Các hạn chế này phải được xử lý theo đúng phân công và hợp đồng chỉ số của nhóm.
