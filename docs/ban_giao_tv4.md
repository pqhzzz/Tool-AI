# Bàn giao giao diện TV4

## Bản nối API ngày 09/12/2026

Chạy thử trên Chrome với FastAPI và SQLite thử nghiệm từ bộ CSV của nhóm. Các thao tác ghi dùng tài khoản thử nghiệm và không thay đổi dữ liệu của nhóm.

| Luồng | Kết quả đã kiểm chứng |
|---|---|
| Đặt phòng | Xác thực token, đọc 8 phòng, lưu lượt đặt theo múi giờ Việt Nam. Máy chủ trả lỗi khi khung giờ đã có lượt đặt của tài khoản khác. [Ảnh lỗi trùng lịch](bang-chung-tv4/trung-lich-api.png) |
| Tài sản và kiểm kê | Tải danh mục 1.500 tài sản, lấy PNG có xác thực, gửi mã quét vào phiên, đọc chênh lệch và hoàn tất phiên trên SQLite. |
| Mượn và trả | Tạo phiếu có ngày mượn và hạn trả, xem phiếu của mình, trả thiết bị. |
| Trợ lý | RAG trả nội dung và nguồn CSV. Khi chạy offline, agent báo chưa khả dụng. Đã thử đặt phòng và mượn với Ollama Qwen2.5 thật. Mỗi thao tác chỉ ghi sau khi xác nhận. Ca Hủy được thử riêng với đề xuất cố định trên máy chủ kiểm thử. |
| Nhắc trả và ngoại lệ | Chuyên viên tạo nhắc quá hạn, chạy lại không tạo trùng, xem và xử lý ngoại lệ. Tài khoản thường nhận HTTP 403. |
| Báo cáo | Biểu đồ và cỡ mẫu vẫn lấy từ dữ liệu minh họa. Giao diện có ghi chú chờ API tổng hợp. |

Xem [hướng dẫn sử dụng](huong_dan_su_dung.md) để mở giao diện, cấp token demo và thao tác theo các vai trò.

## Giới hạn cần xử lý khi bàn giao chung

- Backend chỉ trả lượt đặt của tài khoản hiện tại. Cần API lịch bận theo phòng để gợi ý giờ trống cho toàn bộ người dùng.
- API tạo lịch chưa có trường mục đích. Chế độ nối API ẩn ô mục đích.
- Backend chưa có API liệt kê tất cả phiên kiểm kê. Giao diện hiện giữ danh sách các phiên hoàn tất trong lần mở trang.
- API không lưu mã tài sản ngoài danh mục vào phiên. Giao diện báo riêng các mã này khi đối chiếu.
- Danh sách nhắc trả mới là hàng đợi. Phải có xác nhận gửi từ dịch vụ ngoài trước khi đánh dấu đã gửi.
- Agent chưa lưu hạn trả khi tạo phiếu mượn. Thử trả qua Ollama nhận lỗi đề xuất sai schema. Luồng tạo phiếu có hạn và trả qua biểu mẫu trực tiếp đã chạy được.
- Cần API báo cáo toàn hệ thống cho F5, token chuyên viên của môi trường nhóm và kiểm tra luồng camera LabDesk trên điện thoại thật.

## Bằng chứng bản mô phỏng trước khi nối API

- [Báo trùng lịch](bang-chung-tv4/01-trung-lich.png) và [giữ lại form khi lỗi mạng mô phỏng](bang-chung-tv4/02-loi-mang-giu-form.png).
- [Gửi lại thành công](bang-chung-tv4/03-gui-lai-thanh-cong.png), [kết quả chênh lệch kiểm kê](bang-chung-tv4/04-doi-chieu-kiem-ke.png) và [hủy thao tác trợ lý](bang-chung-tv4/05-huy-thao-tac-tro-ly.png).
