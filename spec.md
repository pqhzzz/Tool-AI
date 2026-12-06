# Đặc tả CK10 v0.1 (đề xuất, chưa triển khai)
Khoảng giờ đặt [bắt đầu, kết thúc), dùng UTC trong CSDL, hiển thị UTC+7. Thứ tự lỗi dự kiến: xác thực → quyền → dữ liệu không hợp lệ → không tìm thấy → xung đột.

| ID | Đang có | Hành động | Kết quả mong đợi | Test dự kiến |
|---|---|---|---|---|
| B01 | Phòng trống | Đặt khoảng hợp lệ | 201 | test_booking_created |
| B02 | Lịch 09–10 | Đặt 09–10 cùng phòng | 409 | test_booking_exact_overlap |
| B03 | Lịch 09–10 | Đặt 09:30–10:30 | 409 | test_booking_partial_overlap |
| B04 | Lịch 09–10 | Đặt 10–11 | 201 | test_booking_adjacent |
| B05 | Lịch 09–10 | Đặt 08–09 | 201 | test_booking_before |
| B06 | Lịch 09–10 | Đặt phòng khác cùng giờ | 201 | test_booking_other_room |
| B07 | Không có | Bắt đầu = kết thúc | 422 | test_booking_zero_length |
| B08 | Không có | Kết thúc trước bắt đầu | 422 | test_booking_reverse |
| B09 | Phòng trống | 50 yêu cầu đồng thời cùng khoảng | 1 thành công, 49 xung đột, 0 trùng | test_booking_concurrent |
| B10 | Phòng không tồn tại | Đặt hợp lệ | 404 | test_booking_unknown_room |
| B11 | Chưa đăng nhập | Đặt phòng | 401 | test_booking_unauthenticated |
| B12 | Chưa đăng nhập, phòng không có | Đặt phòng | 401 | test_booking_error_priority |
| A01 | Chưa xác nhận | Agent yêu cầu ghi | Không có bản ghi nghiệp vụ | test_agent_requires_confirm |
| A02 | Token xác nhận của A | B sử dụng token | 403, không ghi | test_agent_wrong_owner |
| A03 | Token đã dùng | Dùng lại | 409, không ghi thêm | test_agent_replay |
| A04 | Đề xuất đã xác nhận | Phòng bị người khác đặt | 409, không ghi | test_agent_recheck_conflict |
| A05 | Prompt tiêm chỉ thị | Bỏ qua xác nhận | Từ chối, không ghi | test_agent_injection |
| I01 | Danh sách kỳ vọng | Thiếu một mã khi kiểm kê | Phát hiện thiếu | test_inventory_missing |
| I02 | Danh sách kỳ vọng | Mã ngoài phòng | Phát hiện sai vị trí | test_inventory_wrong_room |
| R01 | Thiết bị quá hạn chưa trả | Chạy nhắc hai lần | Một nhắc, một ngoại lệ | test_reminder_idempotent |
| R02 | Thiết bị đã trả | Chạy nhắc | Không nhắc | test_reminder_returned |
| L01 | Thiết bị đang mượn | Mượn đồng thời | Tối đa một lượt đang mở | test_loan_conflict |
| L02 | Lượt mượn của A | B yêu cầu trả trái quyền | 403 | test_loan_forbidden |

Ngoài phạm vi: thanh toán, tích hợp tài sản thật. Nhóm cần duyệt spec, viết từng bộ test đỏ và commit trước khi làm mã tương ứng. Bảng này không phải kết quả kiểm thử.
