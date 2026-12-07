# Giao diện CK10

Từ thư mục gốc của repo, chạy lệnh chuẩn bị bộ đọc QR được đóng kèm:

    python scripts/chuan_bi_jsqr.py

Mở web/index.html trong trình duyệt để chạy bản TV4 với dữ liệu mô phỏng. Giao diện gồm đặt phòng, tài sản và kiểm kê, trợ lý, nhắc trả và báo cáo. Bản này dùng dữ liệu lưu trong trình duyệt. API của nhóm sẽ được ghép sau.

Dùng HTTPS để thử camera trên điện thoại. Bạn cũng có thể chọn ảnh QR hoặc nhập mã trên tem. Gói jsQR 1.4.0 lấy từ [npm](https://www.npmjs.com/package/jsqr/v/1.4.0). Gói có giấy phép Apache-2.0 và được giải nén cục bộ bằng lệnh trên.
