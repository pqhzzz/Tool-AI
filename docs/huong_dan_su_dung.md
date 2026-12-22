# Hướng dẫn sử dụng (cho người dùng cuối)

## Mở LabDesk

Sau khi cài thư viện và sinh dữ liệu theo README, chạy hai lệnh từ thư mục dự án:

```powershell
python scripts/chuan_bi_jsqr.py
python -m app.accounts --user USER001 --role member
python -m app.accounts --user LAB-STAFF --role specialist
```

Người quản trị máy chủ chạy lệnh cấp tài khoản và nhập mật khẩu riêng theo lời nhắc. Chạy lại cùng mã để đặt mật khẩu và vai trò mới; các phiên đăng nhập bằng mật khẩu của tài khoản đó bị thu hồi. Vai trò hợp lệ: member, specialist, admin.

Chạy FastAPI và mở http://127.0.0.1:8000/labdesk/. Đăng nhập bằng tài khoản vừa cấp hoặc chọn **Dùng token đã cấp** để kết nối theo cách cũ. Quyền do máy chủ cấp, không chọn được trên giao diện thật. Phiên mật khẩu có hạn 8 giờ; tải lại trang cần đăng nhập lại. **Đăng xuất** thu hồi phiên mật khẩu hiện tại. Mở HTML trực tiếp chỉ chạy bản mô phỏng.

## Đặt phòng

Mở **Đặt phòng** để xem lịch bận chung theo ngày hoặc tuần, theo giờ Việt Nam. Lịch chỉ hiển thị phòng và khung giờ đã có người đặt. Chọn phòng và ngày để xem các khung nguyên giờ còn trống trong khoảng 08:00–18:00. Bạn cũng có thể nhập giờ trực tiếp rồi bấm **Đặt phòng**. Máy chủ kiểm tra trùng tại thời điểm đặt và giữ giờ đã nhập để bạn sửa nếu có xung đột.

![Đặt phòng qua backend](anh-giao-dien/dat-phong.png)

## Tài sản, kiểm kê và mượn trả

1. Mở **Tài sản & kiểm kê**. Tìm theo mã, loại thiết bị hoặc lọc theo phòng và tình trạng. Chọn **Xem QR** để lấy tem PNG từ máy chủ.
2. Chọn phòng kiểm kê. Dùng **Mở camera**, **Chọn ảnh QR** hoặc nhập mã. Trên điện thoại cần mở LabDesk qua HTTPS và cho phép dùng camera.
3. Bấm **Đối chiếu**. Thiết bị chưa quét có phiếu mượn đã bắt đầu và chưa trả được xếp vào **Đang cho mượn**, không tính là thiếu. Kết quả được chốt khi lưu phiên. Thiết bị đăng ký ở phòng khác nhưng được quét ở đây hiện trong nhóm **Tài sản dư**. Mã chưa có trong hệ thống nằm ở nhóm **Ngoài danh mục**. Lịch sử lưu số lượng tài sản dư của mỗi phiên.
4. Bấm **Lưu kết quả kiểm kê** để hoàn tất phiên trên máy chủ. Chọn **Phiên kiểm kê mới** khi muốn đổi lượt. Bảng lịch sử hiển thị các phiên đã hoàn tất của tài khoản, kể cả sau khi tải lại trang và kết nối lại. Bấm **Tải thêm** để xem các phiên cũ hơn.
5. Trong **Phiếu mượn của tôi**, nhập mã tài sản, ngày mượn và hạn trả để tạo phiếu. Đây là phiếu nhận thiết bị, không phải đặt trước: ngày mượn không được sau hôm nay (giờ Việt Nam) và hạn trả không được trước ngày mượn. Chọn **Trả thiết bị** để ghi nhận và mở phiếu trả. Bạn có thể **Xem phiếu trả** và **In phiếu trả** từ lượt mượn đã hoàn tất.

**Mượn / trả bằng QR**: chọn nút cạnh **Danh mục tài sản**, mở camera, chọn ảnh QR hoặc nhập mã trên tem. Bạn cũng có thể chọn **Xem QR → Mượn / trả thiết bị**. Kiểm tra mã và phòng. Nếu thiết bị sẵn sàng, chỉnh hạn trả (mặc định 7 ngày) rồi bấm **Xác nhận mượn**. Quét lại tem khi trả, đối chiếu số phiếu, bấm **Xác nhận trả** để xem hoặc in biên nhận. Quét, đóng hoặc quét lại không tạo giao dịch. Khi mất kết nối, kiểm tra **Phiếu mượn của tôi** trước khi thử lại.

Nếu camera chưa mở được, dùng **Chọn ảnh QR** hoặc nhập mã. Nếu mất kết nối sau khi gửi một phần phiên kiểm kê, bấm **Đối chiếu** lại để gửi tiếp phần còn thiếu.

![Danh mục tài sản và kiểm kê](anh-giao-dien/tai-san.png)

## Trợ lý phòng lab

Ở chế độ mặc định **Tự nhận biết yêu cầu**, có thể hỏi “TS0004 đang ở phòng nào?” hoặc yêu cầu “Bạn cho mình mượn chiếc máy có mã TS0004 nhé”. Tra cứu đọc danh mục SQLite; yêu cầu mượn cần một mã thiết bị rõ ràng. Chọn **Chỉ tra cứu** nếu không muốn lập đề xuất.

Trong chế độ **Tự nhận biết yêu cầu**, thử các câu sau:

- **Gợi ý phòng cho 40 người có máy chiếu ngày mai từ 8h đến 10h.** Trợ lý ưu tiên đúng giờ và ít chỗ dư. Nếu phòng bận, có thể chọn phòng khác hoặc đổi giờ trong ngày (08:00–18:00). Bấm phương án hoặc gửi “Chọn phương án 2” để kiểm tra lại. Thiết bị chỉ được kiểm tra tại lúc hỏi, không tự động giữ kèm phòng.
- Sau khi có danh sách, hỏi **“So sánh phương án 1 và 2”**, **“Vì sao chọn phương án 1?”** hoặc **“Nếu tăng lên 55 người thì sao?”**. Trợ lý giữ ngày, giờ và loại thiết bị khi tính lại. Nếu một phòng không đủ chỗ, trợ lý tìm cặp phòng trống cùng giờ để chia nhóm, không tự đặt cả hai.
- **Tôi nên trả thiết bị nào trước?** Xem tối đa ba phiếu của bạn theo hạn trả, kể cả phiếu quá hạn. Có thể dùng QR khi bàn giao.
- **Tuần này phòng nào được sử dụng nhiều nhất?** Chuyên viên và quản trị viên có thể so sánh số phút đã đặt trong khung 08:00–18:00 theo ngày, tuần hoặc tháng. Đây không phải số phút có người thực sự trong phòng.
- **Đề xuất điều chuyển thiết bị sang LAB03 ngày 08/12/2026.** Với quyền xem báo cáo, so sánh số lượt mượn trên mỗi máy cùng loại trong 30 ngày kết thúc vào ngày chọn. Bỏ “sang LAB03” để so sánh toàn bộ phòng. Trợ lý không tự điều chuyển.

Kiểm tra chi tiết thẻ rồi bấm **Xác nhận** hoặc **Hủy**. Với Ollama ngoại tuyến, tra cứu danh mục vẫn hoạt động. Để gửi thao tác trong lúc trợ lý ngoại tuyến, dùng trực tiếp màn hình đặt phòng hoặc mượn/trả.

Phiếu mượn do trợ lý tạo có hạn trả sau 7 ngày kể từ ngày xác nhận. Nếu cần hạn khác, tạo phiếu từ **Phiếu mượn của tôi** và nhập hạn trả.

![Tra cứu có nguồn và thẻ xác nhận](anh-giao-dien/tro-ly.png)

## Nhắc trả và ngoại lệ

Phần này dùng tài khoản `specialist` hoặc `admin`. Chọn **Tạo nhắc trả** để kiểm tra các phiếu chưa trả có hạn trước hôm nay (giờ Việt Nam). Kết quả hiện ngay dưới nút kèm giờ kiểm tra. Nếu phiếu đã có nhắc, chạy lại không tạo thêm. Bấm **Xem nhắc chờ gửi** để mở danh sách, tách biệt với hàng đợi ngoại lệ. **Nhật ký nghiệp vụ** hiển thị các sự kiện máy chủ đã ghi. Việc gửi email hoặc SMS cần một dịch vụ riêng.

![Hàng đợi nhắc trả và ngoại lệ](anh-giao-dien/ngoai-le.png)

## Báo cáo sử dụng

Đăng nhập bằng tài khoản chuyên viên hoặc quản trị viên, mở **Báo cáo sử dụng** và chọn ngày. Biểu đồ phòng tính số phút đã đặt từ 08:00 đến 18:00 theo giờ Việt Nam. Biểu đồ thiết bị hiển thị tối đa 10 thiết bị có nhiều lượt mượn nhất trong 30 ngày kết thúc vào ngày đã chọn.

Bảng điều chuyển so sánh số lượt mượn bình quân của thiết bị cùng loại giữa phòng hiện tại và phòng đề xuất. Mỗi dòng là một phương án để chuyên viên xem xét. Hệ thống không tự chuyển thiết bị.

![Báo cáo sử dụng từ SQLite](anh-giao-dien/bao-cao.png)
