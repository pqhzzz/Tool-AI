# Hồ sơ quản trị AI — bản nháp để nhóm duyệt

| Mục | Nội dung kiểm soát |
|---|---|
| Hệ thống, mục đích, người dùng | Trợ lý nội bộ đề xuất đặt phòng/mượn trả và tóm tắt dữ liệu tài sản cho sinh viên, giảng viên, chuyên viên. Không dùng dữ liệu thật trong bản demo. |
| Mức rủi ro | Trung bình: đề xuất sai có thể làm gián đoạn lịch hoặc thất thoát tài sản; mọi thao tác ghi phải có người xác nhận. |
| Quyết định AI không được làm | Tự ghi booking/loan, tự sửa tài sản, tự cấp quyền, tự kết luận vi phạm hoặc bỏ qua xung đột lịch. |
| Dữ liệu và mục đích | Mã giả người dùng, mã phòng/tài sản, trạng thái, thời gian và nội dung yêu cầu; chỉ dùng để đề xuất và audit. Không đưa secret, dữ liệu nhạy cảm hoặc nhãn truth vào prompt. |
| Lưu giữ và truy cập | Bản demo chỉ giữ trong workspace/DB thử nghiệm; chỉ thành viên được phân quyền xem log. Thời hạn dữ liệu thật phải được chủ sở hữu dữ liệu duyệt trước triển khai. |
| Trách nhiệm cuối cùng | Người tạo yêu cầu chịu trách nhiệm xác nhận; Backend chịu trách nhiệm ràng buộc ghi; QA kiểm tra log và tiêu chí; PM phê duyệt phát hành. |
| Công bằng | So sánh tỷ lệ từ chối, lỗi và thời gian phản hồi theo loại yêu cầu/phòng; báo cáo trên cùng một tập kiểm cố định. Chưa có kết quả vì chưa chạy đánh giá. |
| Quyền được biết và khiếu nại | Hiển thị rõ “đề xuất AI”, lý do và trạng thái xác nhận; cung cấp kênh liên hệ quản trị nhóm để sửa dữ liệu hoặc phản ánh quyết định. |
| Sự cố trong 1 giờ đầu | Dấu hiệu: ghi ngoài xác nhận, prompt injection, lộ dữ liệu hoặc đặt trùng → tắt endpoint agent, giữ audit/log, thông báo PM và Backend, khoanh vùng DB, chạy kiểm tra và chỉ mở lại sau khi QA xác nhận. |
| Căn cứ pháp lý | Nhóm phải đối chiếu với quy định hiện hành và yêu cầu của trường trước khi dùng dữ liệu thật; tài liệu này không thay thế tư vấn pháp lý. |

## Cổng phát hành bắt buộc

1. Có test chứng minh agent không ghi khi thiếu confirmation hợp lệ.
2. Có audit append-only và khóa xác nhận dùng một lần, hết hạn.
3. Có log cho prompt, đề xuất, người xác nhận và kết quả; loại bỏ secret trước khi lưu.
4. Có người duyệt thứ hai đối với thay đổi quyền, dữ liệu thật và ngưỡng đánh giá.
