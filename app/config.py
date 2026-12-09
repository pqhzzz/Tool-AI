"""Cấu hình đọc từ biến môi trường (.env). Không ghi bí mật trong mã nguồn."""
import os
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
DATA = Path(os.getenv("DATA_DIR", GOC / "data"))
OUT = Path(os.getenv("OUT_DIR", GOC / "out"))
OUT.mkdir(parents=True, exist_ok=True)
DB_PATH = os.getenv("DB_PATH", str(OUT / "app.db"))

LLM_MODE = os.getenv("LLM_MODE", "auto")            # auto | ollama | offline
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MO_HINH_SINH = os.getenv("MO_HINH_SINH", "qwen2.5:3b")
MO_HINH_NHUNG = os.getenv("MO_HINH_NHUNG", "bge-m3")
ADMIN_KEY = os.getenv("ADMIN_KEY", "")
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:5173"
    ).split(",")
    if origin.strip()
]
if "*" in ALLOWED_ORIGINS:
    raise ValueError(
        "ALLOWED_ORIGINS must list explicit origins; wildcard '*' is not allowed."
    )
