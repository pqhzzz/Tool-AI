# Đề xuất triển khai và ROI — khung đo, chưa có kết quả

Không điền số giả. Mọi giá trị phải ghi rõ kỳ đo, cỡ mẫu, đơn vị tiền và người
xác nhận nguồn.

| Khoản | Giá trị | Nguồn số liệu |
|---|---|---|
| Công tiết kiệm mỗi tháng (giờ × đơn giá) | Chưa đo | timesheet trước/sau, cùng khối lượng việc |
| Chi phí xây dựng, vận hành mỗi tháng | Chưa có dự toán | log máy chủ, nhân công, mô hình và lưu trữ |
| Số lần sai trong thử bóng | Chưa đo | nhật ký đối chiếu với người duyệt |
| Giá trung bình của một quyết định sai | Chưa định giá | chủ sở hữu quy trình phê duyệt theo loại sự cố |
| ROI sau khi trừ giá sai | Chưa tính | `(lợi ích - chi phí - số lần sai × giá sai) / chi phí` |

## Thang triển khai

1. **Thử bóng:** AI chỉ đề xuất, không được ghi; so sánh với người vận hành.
2. **Hỗ trợ có người duyệt:** người dùng xem lý do và xác nhận từng thao tác ghi.
3. **Tự động một phần:** chỉ tự động các bước đã có ràng buộc và ngưỡng lỗi được duyệt.
4. **Tự động:** chỉ xem xét sau khi có bằng chứng đủ kỳ đo, audit đầy đủ và phê duyệt của chủ sở hữu quy trình.

Điều kiện lên bậc: không có lỗi nghiêm trọng, KPI QA đạt ngưỡng trong ít nhất một
kỳ đo đầy đủ, có phương án rollback và người chịu trách nhiệm trực ca.

## Ba KPI theo dõi đồng thời

- Tỷ lệ đề xuất đúng so với người duyệt.
- Tỷ lệ thao tác bị chặn khi thiếu xác nhận (mục tiêu 100%).
- Thời gian xử lý trung vị và số sự cố trên 100 yêu cầu.

Tiêu chí dừng: có ghi trái phép, rò rỉ dữ liệu, đặt trùng, hoặc tỷ lệ sai vượt
ngưỡng đã duyệt; khi đó quay về thử bóng, giữ audit và phân tích nguyên nhân.
