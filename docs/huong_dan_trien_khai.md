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

Mức tham khảo cho máy demo: CPU 4 nhân, RAM 8 GB, SSD còn trống 10 GB để chạy backend và SQLite ở chế độ offline. Khi bật Ollama, cần bổ sung tài nguyên RAM/VRAM và dung lượng lưu trữ tùy mô hình được tải. Đây là cấu hình đề xuất ban đầu, chưa phải kết quả benchmark hoặc yêu cầu production.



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



Lệnh khởi tạo CSDL tự động bảo đảm tài khoản quản trị mặc định:

- Tên đăng nhập: `LAB-ADMIN`
- Mật khẩu mặc định: `123456789az`
- Vai trò: `admin`

Mật khẩu được băm bằng `scrypt` trước khi lưu vào CSDL. Nếu tài khoản đã tồn tại, khởi tạo lại không đặt lại mật khẩu và không xóa phiên đăng nhập.

Để đổi mật khẩu quản trị, chạy lệnh sau và nhập mật khẩu mới theo lời nhắc:

```powershell
.\.venv\Scripts\python.exe -m app.accounts --user LAB-ADMIN --role admin
```

Tài khoản demo được tạo qua `--user` vẫn có vai trò mặc định `member`. Mật khẩu mặc định dành cho môi trường demo của nhóm; cần đổi trước khi sử dụng trong môi trường thực tế.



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

### 9.1. Cấu hình tác vụ định kỳ bằng Windows Task Scheduler

Task Scheduler chỉ tự động gọi API tạo nhắc hạn. Backend không tự khởi chạy scheduler.

**Điều kiện trước khi cấu hình:**

- Backend phải đang chạy tại `http://127.0.0.1:8000` vào thời điểm tác vụ thực thi.
- Cần Bearer token của tài khoản có vai trò `specialist` hoặc `admin`. Token `member` sẽ nhận HTTP 403.
- CLI hiện tại chỉ tạo tài khoản mới với vai trò `member`; chưa có CLI an toàn để cấp quyền `specialist` hoặc `admin`.

**Bước 1 – Lưu token bằng Windows DPAPI:**

Chạy PowerShell dưới đúng tài khoản Windows sẽ chạy tác vụ:

```powershell
$credentialPath = Join-Path $env:USERPROFILE ".ck10-reminder-credential.xml"
$credential = Get-Credential -UserName "CK10 API" -Message "Nhap Bearer token vao o Password"
$credential | Export-Clixml -LiteralPath $credentialPath
```

Nhập Bearer token vào ô Password. File credential được lưu ngoài repository. Trên Windows, `Export-Clixml` bảo vệ thông tin xác thực bằng DPAPI; chỉ cùng tài khoản Windows trên cùng máy có thể giải mã file này. Không đưa file vào Git hoặc chia sẻ công khai.

**Bước 2 – Tạo script gọi API:**

Mở Notepad để tạo file trong hồ sơ người dùng:

```powershell
notepad (Join-Path $env:USERPROFILE "run-ck10-reminders.ps1")
```

Chép nội dung sau vào file và lưu lại:

```powershell
$ErrorActionPreference = "Stop"
$credentialPath = Join-Path $env:USERPROFILE ".ck10-reminder-credential.xml"
$credential = Import-Clixml -LiteralPath $credentialPath
$token = $credential.GetNetworkCredential().Password

if ([string]::IsNullOrWhiteSpace($token)) {
    throw "Bearer token rong."
}

$body = @{ as_of = (Get-Date -Format "yyyy-MM-dd") } | ConvertTo-Json -Compress

Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/reminders/run" `
    -Method Post `
    -Headers @{ Authorization = "Bearer $token" } `
    -ContentType "application/json" `
    -Body $body
```

Script sử dụng ngày hiện tại của máy để tạo nhắc hạn. Nếu backend chạy ở địa chỉ hoặc cổng khác, cập nhật URL trong script.

**Bước 3 – Tạo lịch chạy:**

1. Mở `taskschd.msc`, chọn Create Task.
2. Trong General, chọn đúng tài khoản Windows đã lưu credential và chọn Run only when user is logged on.
3. Trong Triggers, tạo lịch Daily và chọn giờ chạy.
4. Trong Actions, chọn Start a program:
   - Program/script: `powershell.exe`
   - Add arguments: `-NoProfile -File "C:\Users\<user>\run-ck10-reminders.ps1"`
   - Thay `<user>` bằng tên thư mục hồ sơ Windows thực tế.
5. Lưu tác vụ. Bảo đảm backend đang hoạt động trước giờ chạy.

Không dùng tài khoản `SYSTEM` hoặc tài khoản Windows khác với tài khoản đã tạo file credential. Không truyền token qua tham số dòng lệnh và không dùng `ExecutionPolicy Bypass` để vượt chính sách bảo mật của máy.

**Giới hạn:** Tác vụ chỉ gọi `POST /api/reminders/run` để tạo nhắc hạn và ngoại lệ. Nó không gửi email/SMS, không tự xử lý `GET /api/reminders/pending` và không tự đánh dấu đã gửi. Chỉ gọi `POST /api/reminders/{reminder_id}/sent` sau khi thông báo bên ngoài thực sự được gửi thành công.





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



### 10.3. Sao lưu định kỳ khi backend đang chạy

Mục 10.1 hướng dẫn sao lưu thủ công sau khi dừng server. Khi cần sao lưu định kỳ mà không dừng backend, sử dụng SQLite Backup API thông qua thư viện `sqlite3` có sẵn trong Python. Không dùng `Copy-Item` trực tiếp đối với file CSDL đang được ứng dụng mở.

**Bước 1 – Tạo script sao lưu bên ngoài repository:**

```powershell
notepad (Join-Path $env:USERPROFILE "backup-ck10.ps1")
```

Lưu nội dung sau vào file. Thay đường dẫn dự án mẫu bằng đường dẫn thực tế trên máy triển khai:

```powershell
$projectRoot = "C:\Users\<user>\Tool-AI"
Set-Location -LiteralPath $projectRoot

& ".\.venv\Scripts\python.exe" -c 'import datetime, pathlib, sqlite3; from app.config import DB_PATH; source=pathlib.Path(DB_PATH); assert source.is_file(), "Database not found: " + str(source); folder=pathlib.Path.home() / "CK10-Backups"; folder.mkdir(parents=True, exist_ok=True); target=folder / (source.name + ".backup-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")); src=sqlite3.connect(source); dst=sqlite3.connect(target); src.backup(dst); dst.close(); src.close(); check=sqlite3.connect(target); result=check.execute("PRAGMA integrity_check").fetchone()[0]; check.close(); print("Backup:", target, "integrity_check:", result); assert result == "ok"'
if ($LASTEXITCODE -ne 0) { throw "Backup failed." }
```

Script tạo thư mục `%USERPROFILE%\CK10-Backups`, sao lưu CSDL đang được cấu hình bởi `DB_PATH` và kiểm tra bản sao bằng `PRAGMA integrity_check`. Kết quả hợp lệ phải là `ok`. Bản backup nằm ngoài repository nên không bị đưa vào Git.

**Lưu ý về cấu hình:** Nếu `DB_PATH` chỉ được đặt tạm trong cửa sổ PowerShell chạy backend, tác vụ định kỳ sẽ không tự nhận biến đó. Khi dùng đường dẫn CSDL tùy chỉnh, đặt `$env:DB_PATH = "đường-dẫn-CSDL-thực-tế"` trong script backup trước lệnh Python, hoặc cấu hình biến môi trường cho tài khoản Windows chạy tác vụ. Với cấu hình mặc định, script sử dụng `out\app.db` của dự án.

**Bước 2 – Chạy thử:**

```powershell
& (Join-Path $env:USERPROFILE "backup-ck10.ps1")
Get-ChildItem (Join-Path $env:USERPROFILE "CK10-Backups")
```

Kiểm tra script kết thúc thành công, có file mới và kết quả `integrity_check` là `ok`. Không xóa backup cũ tự động nếu chưa có chính sách lưu giữ được phê duyệt.

**Bước 3 – Lập lịch:**

1. Mở `taskschd.msc`, chọn Create Task.
2. Trong General, chọn tài khoản Windows có quyền đọc CSDL và ghi vào thư mục backup.
3. Trong Triggers, tạo lịch Daily theo chính sách sao lưu của nhóm.
4. Trong Actions, chọn Start a program:
   - Program/script: `powershell.exe`
   - Add arguments: `-NoProfile -File "C:\Users\<user>\backup-ck10.ps1"`
   - Thay `<user>` bằng tên thư mục hồ sơ Windows thực tế.
5. Lưu tác vụ, chạy thử bằng Run và kiểm tra lịch sử thực thi.

Task Scheduler có thể tạo snapshot khi backend vẫn hoạt động. Cần định kỳ kiểm tra file backup, kết quả integrity check và khả năng khôi phục. Nên lưu thêm một bản sao ở vị trí khác máy chạy ứng dụng, có kiểm soát quyền truy cập.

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
