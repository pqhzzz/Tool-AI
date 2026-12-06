# Quy tắc chung cho người và agent trong kho mã này

## Cấu trúc
- app/: máy chủ FastAPI; web/: giao diện; data/: dữ liệu (chỉ người phụ trách dữ liệu sửa); scripts/; tests/; docs/

## Chạy test
python -m pytest -q   (không cần Ollama; LLM_MODE=offline trong tests/conftest.py)

## Không được sửa
- tests/ và spec.md khi đang làm tính năng (chỉ sửa trong PR riêng có người duyệt)
- .github/ (cổng CI)
- data/ (trừ người phụ trách dữ liệu)

## Xong việc nghĩa là
- pytest xanh trên CI; PR < 200 dòng, một ý, mô tả 5 mục; có test cho hành vi mới
- SQL chỉ dùng tham số ?; không ghi bí mật vào mã; thao tác ghi do AI đề nghị phải qua xác nhận trong mã
