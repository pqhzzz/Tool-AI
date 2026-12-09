# Giao diện CK10

Từ thư mục gốc của repo, chạy lệnh chuẩn bị bộ đọc QR được đóng kèm:

    python scripts/chuan_bi_jsqr.py

Khi FastAPI đang chạy, mở `http://127.0.0.1:8000/labdesk/` để dùng API. Nhập Bearer token demo theo [hướng dẫn sử dụng](../docs/huong_dan_su_dung.md). Báo cáo vẫn dùng số liệu mẫu trong lúc chờ API báo cáo.

Mở trực tiếp `web/index.html` để xem bản mô phỏng dùng dữ liệu lưu trong trình duyệt.

Dùng HTTPS để thử camera trên điện thoại. Bạn cũng có thể chọn ảnh QR hoặc nhập mã trên tem. Gói jsQR 1.4.0 lấy từ [npm](https://www.npmjs.com/package/jsqr/v/1.4.0). Gói có giấy phép Apache-2.0 và được giải nén cục bộ bằng lệnh trên.
