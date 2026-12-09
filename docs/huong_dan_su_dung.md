# Hướng dẫn sử dụng (cho người dùng cuối)

## Mở LabDesk

Sau khi cài thư viện và sinh dữ liệu theo README, chạy hai lệnh từ thư mục dự án:

```powershell
python scripts/chuan_bi_jsqr.py
python -m app.agent_store --user USER001
```

Lệnh thứ hai cấp Bearer token cho tài khoản demo. Giữ token riêng tư. Chạy FastAPI, mở `http://127.0.0.1:8000/labdesk/`, dán token và bấm **Kết nối**. Token chỉ giữ trong phiên trang hiện tại. **Ngắt kết nối** sẽ tải lại trang và bỏ token.

Tùy chọn **Góc nhìn giao diện** dùng để chọn màn hình. Máy chủ vẫn kiểm tra quyền theo tài khoản. Mở tệp `web/index.html` trực tiếp sẽ chạy bản mô phỏng độc lập.

## Đặt phòng

Mở **Đặt phòng** để xem lịch bận chung theo ngày hoặc tuần, theo giờ Việt Nam. Lịch chỉ hiển thị phòng và khung giờ đã có người đặt. Chọn phòng và ngày để xem các khung nguyên giờ còn trống trong khoảng 08:00–18:00. Bạn cũng có thể nhập giờ trực tiếp rồi bấm **Đặt phòng**. Máy chủ kiểm tra trùng tại thời điểm đặt và giữ giờ đã nhập để bạn sửa nếu có xung đột.

![Đặt phòng qua backend](anh-giao-dien/dat-phong.png)

## Tài sản, kiểm kê và mượn trả

1. Mở **Tài sản & kiểm kê**. Tìm theo mã, loại thiết bị hoặc lọc theo phòng và tình trạng. Chọn **Xem QR** để lấy tem PNG từ máy chủ.
2. Chọn phòng kiểm kê. Dùng **Mở camera**, **Chọn ảnh QR** hoặc nhập mã. Trên điện thoại cần mở LabDesk qua HTTPS và cho phép dùng camera.
3. Bấm **Đối chiếu** để gửi các mã lên một phiên kiểm kê. Kết quả hiển thị tài sản đúng vị trí, thiếu và sai vị trí. Mã ngoài danh mục được liệt kê trong giao diện.
4. Bấm **Lưu kết quả kiểm kê** để hoàn tất phiên trên máy chủ. Chọn **Phiên kiểm kê mới** khi muốn đổi lượt. Bảng lịch sử hiển thị các phiên đã hoàn tất của tài khoản, kể cả sau khi tải lại trang và kết nối lại. Bấm **Tải thêm** để xem các phiên cũ hơn.
5. Trong **Phiếu mượn của tôi**, nhập mã tài sản, ngày mượn và hạn trả để tạo phiếu. Chọn **Trả thiết bị** khi đã trả.

Nếu camera chưa mở được, dùng **Chọn ảnh QR** hoặc nhập mã. Nếu mất kết nối sau khi gửi một phần phiên kiểm kê, bấm **Đối chiếu** lại để gửi tiếp phần còn thiếu.

![Danh mục tài sản và kiểm kê](anh-giao-dien/tai-san.png)

## Trợ lý phòng lab

Chọn **Tra cứu phòng và tài sản** để hỏi theo mã phòng, mã thiết bị hoặc nhóm thiết bị. Kết quả có nguồn CSV. Chọn **Đặt phòng, mượn hoặc trả thiết bị** nếu muốn trợ lý chuẩn bị thao tác.

Kiểm tra chi tiết thẻ rồi bấm **Xác nhận** hoặc **Hủy**. Với Ollama ngoại tuyến, tra cứu danh mục vẫn hoạt động. Để gửi thao tác trong lúc trợ lý ngoại tuyến, dùng trực tiếp màn hình đặt phòng hoặc mượn/trả.

Phiếu mượn do trợ lý tạo hiện chưa có hạn trả. Nếu cần theo dõi quá hạn, tạo phiếu từ **Phiếu mượn của tôi** và nhập hạn trả. Nếu trợ lý không tạo được đề xuất trả thiết bị, dùng nút **Trả thiết bị** trên phiếu.

![Tra cứu có nguồn và thẻ xác nhận](anh-giao-dien/tro-ly.png)

## Nhắc trả và ngoại lệ

Phần này dùng tài khoản `specialist` hoặc `admin`. Chọn **Tạo nhắc trả**, xem danh sách chờ gửi và xử lý các ngoại lệ. **Nhật ký nghiệp vụ** hiển thị các sự kiện máy chủ đã ghi. Việc gửi email hoặc SMS cần một dịch vụ riêng.

![Hàng đợi nhắc trả và ngoại lệ](anh-giao-dien/ngoai-le.png)

## Báo cáo sử dụng

Biểu đồ phòng, thiết bị và gợi ý điều chuyển đang dùng số liệu mẫu vì chưa có API thống kê toàn hệ thống. Mở **Báo cáo sử dụng** để xem định nghĩa chỉ số và cỡ mẫu.

![Báo cáo sử dụng với số liệu mẫu](anh-giao-dien/bao-cao.png)
