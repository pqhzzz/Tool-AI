# Khai báo sử dụng AI
| Ngày | Công cụ | Việc hỗ trợ | Kiểm tra của nhóm |
|---|---|---|---|
| 06/12/2026 | ChatGPT | Điều chỉnh bộ khung, dự thảo README, SRS, spec, kiến trúc, backlog và script dữ liệu CK10 | Nhóm chưa rà soát; phải đọc diff, chạy test và xác nhận trước commit |
| 07/12/2026 | ChatGPT | Phác thảo lớp đề xuất agent offline-safe trong `app/agent.py` và kiểm tra dữ liệu mô phỏng | Chưa rà soát; cần kiểm tra diff, kiểm thử prompt injection và xác nhận trước commit |
| 07/12/2026 | Codex | Tích hợp API đề xuất, RAG trích xuất có nguồn và script đánh giá HTTP | Chưa có rà soát của thành viên nhóm |
Bổ sung khai báo theo từng PR, nêu phần AI viết và phần người viết lại. Không khẳng định thành viên đã làm hoặc đã kiểm thử nếu chưa thực hiện.

## Nguyễn Như Nguyên · TV4

| Thời gian | Công cụ | Phần hỗ trợ giữ lại | Kiểm chứng |
|---|---|---|---|
| 06–09/12/2026 | Codex | Hỗ trợ dựng UI theo yêu cầu của TV4, nối các API vào LabDesk và cập nhật hướng dẫn sử dụng. | Codex chạy thử trên Chrome với SQLite riêng. Nguyễn Như Nguyên trực tiếp quét được tem mẫu TS001 bằng trình quét QR của điện thoại. |
| 15/12/2026 | Codex | Đồng bộ tài sản dư giữa kiểm kê và lịch sử, hoàn thiện giao diện xem và in phiếu trả trên Labspace. | Codex thực hiện kiểm thử kỹ thuật. |
| 15/12/2026 | Codex | Viết API thống kê F5, kết nối biểu đồ và tính đề xuất điều chuyển. | Codex đối chiếu lịch và lượt mượn với CSV, thử phân quyền và đổi ngày trên Chrome. |
