# Hướng dẫn triển khai CK10 – Lab Asset Management



## 1. Phạm vi



Tài liệu hướng dẫn cài đặt và chạy phiên bản demo CK10 trên Windows bằng PowerShell, Python 3.12, FastAPI và SQLite.



Hệ thống sử dụng dữ liệu mô phỏng, có thể hoạt động khi Ollama offline đối với các chức năng nghiệp vụ không phụ thuộc AI.



Đây là hướng dẫn triển khai demo và kiểm thử, chưa phải quy trình triển khai production.



## 2. Yêu cầu môi trường



| Thành phần | Yêu cầu |

|---|---|

| Hệ điều hành | Windows 10/11 |

| Python | Python 3.12 |

| Cơ sở dữ liệu | SQLite |

| Backend | FastAPI, Uvicorn |

| Mô hình AI | Ollama, không bắt buộc khi chạy offline |

| Trình duyệt | Chrome hoặc trình duyệt tương thích |

| Mã nguồn | Git |



Các thư viện Python được khóa phiên bản trong `requirements.txt`.



## 3. Cài đặt dự án



Mở PowerShell tại thư mục dự án.



Tạo môi trường ảo:



```powershell

python -m venv .venv

```



Cài đặt thư viện:



```powershell

.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt

```



Kiểm tra phiên bản Python:



```powershell

.\\.venv\\Scripts\\python.exe --version

```



Chạy kiểm tra cú pháp và bộ test:



```powershell

.\\.venv\\Scripts\\python.exe -m compileall -q app

.\\.venv\\Scripts\\python.exe -m pytest -q

```



## 4. Cấu hình môi trường



Các cấu hình được đọc thông qua biến môi trường bằng `os.getenv()` trong `app/config.py`.



Các biến hỗ trợ:



| Biến | Mặc định | Ý nghĩa |

|---|---|---|

| `LLM_MODE` | `auto` | Chế độ AI: auto, ollama hoặc offline |

| `OLLAMA_URL` | `http://localhost:11434` | Địa chỉ Ollama |

| `MO_HINH_SINH` | `qwen2.5:3b` | Mô hình sinh |

| `MO_HINH_NHUNG` | `bge-m3` | Mô hình embedding |

| `DB_PATH` | `out/app.db` | Đường dẫn CSDL |

| `DATA_DIR` | `data` | Thư mục dữ liệu CSV |

| `OUT_DIR` | `out` | Thư mục đầu ra |

| `ALLOWED_ORIGINS` | `http://localhost:5173` | Danh sách origin được phép qua CORS |

| `ADMIN_KEY` | Rỗng | Biến cấu hình dự phòng, chưa được sử dụng trong cơ chế cấp quyền hiện tại |



**Lưu ý về `.env`:** File `.env.example` chỉ là mẫu tham khảo. Phiên bản hiện tại chưa tích hợp thư viện tự động đọc `.env`. Khi chạy bằng PowerShell, cần thiết lập biến môi trường trong phiên làm việc trước khi chạy Python.



Ví dụ:



```powershell

$env:LLM_MODE = "auto"

$env:OLLAMA_URL = "http://localhost:11434"

$env:MO_HINH_SINH = "qwen2.5:3b"

$env:MO_HINH_NHUNG = "bge-m3"

$env:ALLOWED_ORIGINS = "http://localhost:5173"

```



Có thể thiết lập đường dẫn CSDL riêng:



```powershell

$env:DB_PATH = (Join-Path (Get-Location) "out\\app.db")

$env:DATA_DIR = (Join-Path (Get-Location) "data")

$env:OUT_DIR = (Join-Path (Get-Location) "out")

```



Không đưa mật khẩu, token hoặc khóa bí mật vào Git.



## 5. Sinh dữ liệu và khởi tạo CSDL



### 5.1. Sinh dữ liệu mô phỏng



Chạy:



```powershell

.\\.venv\\Scripts\\python.exe .\\scripts\\sinh_du_lieu_mau.py

```



Script sử dụng SEED mặc định 2026 và sinh các tệp:



- `rooms.csv`

- `assets.csv`

- `bookings.csv`

- `loans.csv`

- `inventory_scans.csv`

- `inventory_truth.csv`



Dữ liệu bao gồm 8 phòng, 1.500 tài sản, lịch đặt phòng, lượt mượn và lỗi kiểm kê được cài sẵn.



**Cảnh báo:** Script ghi lại các tệp CSV trong thư mục dữ liệu. Chỉ sinh lại dữ liệu khi chủ động tạo bộ dữ liệu demo mới hoặc đã sao lưu dữ liệu cần giữ.



### 5.2. Khởi tạo cơ sở dữ liệu



Khởi tạo CSDL và cấp Bearer token cho tài khoản demo:



```powershell

.\\.venv\\Scripts\\python.exe -m app.agent_store --user USER001

```



Lệnh thực hiện:



1\. Tạo hoặc cập nhật cấu trúc CSDL.

2\. Áp dụng migration.

3\. Nạp dữ liệu CSV nếu đây là CSDL mới.

4\. Tạo thông tin xác thực cho `USER001`.

5\. In Bearer token để sử dụng.



Nếu CSDL đã khởi tạo, chương trình áp dụng migration và giữ lại dữ liệu hiện có, không tự nạp lại snapshot CSV.



Token chỉ hiển thị khi cấp mới. Cần lưu giữ an toàn và không chia sẻ công khai.



Tài khoản mới có vai trò mặc định `member`. Hiện tại chưa có CLI quản trị an toàn để cấp vai trò `specialist` hoặc `admin`.



## 6. Chạy ứng dụng



Khởi động FastAPI:



```powershell

.\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

```



Mở trình duyệt:



- Swagger: `http://127.0.0.1:8000/docs`

- Health check: `http://127.0.0.1:8000/api/suc-khoe`



Nếu cổng 8000 đã được sử dụng:



```powershell

.\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001

```



Dừng server bằng `Ctrl + C`.



## 7. Cấu hình và vận hành Ollama



Nếu sử dụng AI online:



1\. Cài đặt Ollama trên máy chạy backend.

2\. Khởi động Ollama.

3\. Tải mô hình sinh:



```powershell

ollama pull qwen2.5:3b

```



4\. Đặt `LLM_MODE=auto` hoặc `LLM_MODE=ollama`.

5\. Kiểm tra `/api/suc-khoe`.



Mô hình embedding `bge-m3` chỉ cần khi sử dụng chức năng embedding tương ứng; không bắt buộc cho quy trình RAG extractive hiện tại.



### Chế độ offline



Thiết lập:



```powershell

$env:LLM_MODE = "offline"

```



Sau đó khởi động lại backend.



Trong chế độ offline:



- Đặt phòng, quản lý tài sản và kiểm kê QR vẫn hoạt động.

- Nhắc trả và xử lý ngoại lệ vẫn hoạt động.

- Agent không tạo đề xuất ghi và không cấp token xác nhận.

- RAG sử dụng truy xuất extractive từ CSV.

- Health check trả trạng thái `offline`.



## 8. Xác thực và phân quyền



API sử dụng Bearer token:



```http

Authorization: Bearer <TOKEN>

```



Các quy tắc hiện tại:



| Vai trò | Quyền |

|---|---|

| `member` | Các API người dùng được phép |

| `specialist` | API nghiệp vụ dành cho nhân viên và API đọc audit |

| `admin` | API nghiệp vụ dành cho nhân viên và API đọc audit |



`current_staff()` chỉ cho phép `specialist` và `admin` sử dụng các endpoint quản trị được bảo vệ.



Việc cấp tài khoản demo bằng `--user` chỉ tạo vai trò mặc định `member`.



Hệ thống hiện chưa hoàn thiện SSO và quy trình cấp quyền quản trị production.



## 9. Nhắc trả và xử lý ngoại lệ



API chạy nhắc trả:



```http

POST /api/reminders/run

```



Ví dụ JSON:



Trường `as_of` là ngày chốt để xác định các khoản mượn quá hạn.
Hệ thống chỉ chọn khoản chưa trả có ngày đến hạn nhỏ hơn `as_of`; khoản đến hạn đúng ngày này chưa được tính là quá hạn.
Ngày `2026-12-08` trong ví dụ là ngày minh họa cố định. Khi vận hành, truyền ngày cần đối chiếu theo định dạng `YYYY-MM-DD`.

```json

{

  "as_of": "2026-12-08"

}

```



API sử dụng khóa idempotency để tránh tạo nhắc trả và ngoại lệ trùng khi chạy lại.



Danh sách nhắc chờ gửi:



```http

GET /api/reminders/pending

```



Sau khi hệ thống thông báo bên ngoài đã gửi thành công, gọi:



```http

POST /api/reminders/{reminder_id}/sent

```



Hiện backend cung cấp cơ chế tạo và quản lý nhắc hạn; chưa tích hợp nhà cung cấp gửi email hoặc SMS và chưa có scheduler tự động được cấu hình sẵn.



## 10. Sao lưu và khôi phục CSDL



### 10.1. Sao lưu



Dừng server trước khi sao lưu bằng cách nhấn `Ctrl + C`.



Chạy:



```powershell

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"

Copy-Item .\\out\\app.db ".\\out\\app.db.backup-$stamp"

```



Giữ file sao lưu ở vị trí an toàn, không đưa dữ liệu nhạy cảm vào Git.



### 10.2. Khôi phục



Dừng server, sau đó thay đường dẫn file backup thực tế:



```powershell

Copy-Item ".\\out\\app.db.backup-YYYYMMDD-HHMMSS" .\\out\\app.db -Force

```



Khởi động lại server và kiểm tra:



```powershell

.\\.venv\\Scripts\\python.exe -c "from app.main import app; print('IMPORT OK')"

```



Cần bảo đảm backup thuộc cùng phiên bản schema tương thích với mã nguồn.



## 11. Kiểm thử sau triển khai



Chạy toàn bộ test:



```powershell

.\\.venv\\Scripts\\python.exe -m pytest -q

```



Kiểm tra mã nguồn:



```powershell

.\\.venv\\Scripts\\python.exe -m compileall -q app

git diff --check

```



Kiểm tra API trong `/docs`, đặc biệt các trường hợp:



- Thành công: HTTP 200 hoặc 201.

- Xung đột nghiệp vụ: HTTP 409.

- Dữ liệu không hợp lệ: HTTP 422.

- Chưa xác thực: HTTP 401.

- Không đủ quyền: HTTP 403.



## 12. Các giới hạn triển khai hiện tại



- Đây là phiên bản demo sử dụng SQLite và dữ liệu mô phỏng.

- Chưa có quy trình SSO hoàn chỉnh.

- Chưa có CLI cấp quyền `specialist` và `admin` an toàn.

- Chưa có dịch vụ gửi email/SMS thực tế.

- Chưa cấu hình scheduler tự động cho nhắc trả.

- Chưa có API thống kê `/api/reports` riêng.

- Chưa có cấu hình reverse proxy và HTTPS production hoàn chỉnh.

- Cần đánh giá lại yêu cầu bảo mật, sao lưu và phân quyền trước khi đưa dữ liệu thật vào sử dụng.
