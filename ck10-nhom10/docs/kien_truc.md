# Kiến trúc hệ thống

## Sơ đồ thành phần (Mermaid — GitHub tự vẽ)
```mermaid
flowchart LR
  ND([Người dùng]) --> UI[Giao diện web]
  UI -- HTTP/JSON --> API[FastAPI]
  API --> NV[Nghiệp vụ + ràng buộc]
  NV --> DB[(Cơ sở dữ liệu)]
  API --> AI[Mô-đun AI: RAG / agent / phát hiện bất thường]
  AI -. nếu có .-> OL[Ollama cục bộ]
```

## Luồng chính (sequenceDiagram) — mỗi mũi tên khớp một dòng mã
## Danh mục API (phương thức, đường dẫn, chức năng, mã trả về)
## Lược đồ dữ liệu và ràng buộc (UNIQUE, PRIMARY KEY, CHECK)
## Quyết định kiến trúc (ADR): bối cảnh → lựa chọn → lý do → hệ quả
