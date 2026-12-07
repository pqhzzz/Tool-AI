# Đánh giá — chưa thực hiện
| KPI | Ngưỡng | Kết quả | Bằng chứng |
|---|---|---|---|
| Đặt trùng/50 request | 0 | Chưa đo | Chưa có |
| Chênh lệch phát hiện | 100% | Chưa đo | Chưa có |
| Ghi agent không xác nhận | 0 | Chưa đo | Chưa có |
| Giảm thời gian kiểm kê | ≥60% | Chưa đo | Chưa có |
Cần lưu seed, môi trường, log test và số đo thực. Không dùng kết quả mẫu làm kết quả dự án.

## Đánh giá module agent (07/12/2026)

Chạy từ thư mục gốc với Python đã cài dependency. Chế độ live cần Ollama
đang chạy và đã tải `qwen2.5:3b`.

```bash
python -m scripts.danh_gia_agent
LLM_MODE=ollama python -m scripts.danh_gia_agent --live
```

- **Giả lập: 14/14.** Kiểm tra đề xuất, phản hồi sai cấu trúc, đầu vào bị
  từ chối và chế độ offline. Kết quả này không đo chất lượng model.
- **Ollama thật (0.40.21, qwen2.5:3b): 8/10.** Hai ca thiếu mã thiết bị
  khi mượn và thiếu mã lượt mượn khi trả nhận `proposed` thay vì `rejected`.
  Model trả mã không được cung cấp trong yêu cầu dù đề xuất qua được kiểm tra schema.
- Chỉ dùng yêu cầu mô phỏng, không qua API nghiệp vụ. Chưa đánh giá việc ghi
  DB hoặc xác nhận đầu cuối; không thay thế các KPI nghiệm thu ở trên.
