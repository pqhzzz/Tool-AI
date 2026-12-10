"""Đăng nhập LabDesk; chỉ quản trị máy chủ được cấp tài khoản qua CLI."""
import argparse
import hashlib
import secrets
import time
from getpass import getpass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, SecretStr

from . import agent_store, db
from .auth import _bearer, current_owner

router = APIRouter(prefix="/api/auth", tags=["Tài khoản"])
ROLES = ("member", "specialist", "admin")


DEFAULT_ADMIN_USERNAME = "LAB-ADMIN"
DEFAULT_ADMIN_PASSWORD = "123456789az"


def ensure_default_admin():
    """Create the default admin once without resetting existing credentials."""
    with db.connection(write=True) as conn:
        existing = conn.execute(
            "SELECT 1 FROM account_passwords WHERE owner=?",
            (DEFAULT_ADMIN_USERNAME,),
        ).fetchone()

        conn.execute(
            """INSERT INTO users(user_id, role) VALUES(?, 'admin')
               ON CONFLICT(user_id) DO UPDATE SET role='admin'""",
            (DEFAULT_ADMIN_USERNAME,),
        )

        if existing:
            return False

        salt = secrets.token_bytes(16)
        hashed = password_hash(DEFAULT_ADMIN_PASSWORD, salt)
        conn.execute(
            "INSERT INTO account_passwords(owner, salt, hash) VALUES(?,?,?)",
            (DEFAULT_ADMIN_USERNAME, salt, hashed),
        )
        return True


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def set_account(owner, password, role):
    if not owner.strip() or owner != owner.strip() or len(owner) > 128 or role not in ROLES:
        raise ValueError("Tên tài khoản hoặc vai trò không hợp lệ.")
    if not 10 <= len(password) <= 256:
        raise ValueError("Mật khẩu cần từ 10 đến 256 ký tự.")
    salt = secrets.token_bytes(16)
    hashed = password_hash(password, salt)
    with db.connection(write=True) as conn:
        conn.execute("""INSERT INTO users(user_id,role) VALUES(?,?)
                     ON CONFLICT(user_id) DO UPDATE SET role=excluded.role""", (owner, role))
        conn.execute("INSERT OR REPLACE INTO account_passwords(owner,salt,hash) VALUES(?,?,?)",
                     (owner, salt, hashed))
        conn.execute("DELETE FROM login_sessions WHERE owner=?", (owner,))


class Login(BaseModel, extra="forbid"):
    username: str = Field(min_length=1, max_length=128)
    password: SecretStr = Field(min_length=1, max_length=256)


@router.post("/login")
def login(body: Login, response: Response):
    owner = body.username.strip()
    with agent_store.connection() as conn:
        row = conn.execute("SELECT salt,hash FROM account_passwords WHERE owner=?", (owner,)).fetchone()
    hashed = password_hash(body.password.get_secret_value(), row["salt"] if row else bytes(16))
    if not row or not secrets.compare_digest(hashed, row["hash"]):
        raise HTTPException(401, "Sai tên tài khoản hoặc mật khẩu.")
    token = "session." + secrets.token_urlsafe(32)
    with db.connection(write=True) as conn:
        now = time.time()
        conn.execute("DELETE FROM login_sessions WHERE expires<=?", (now,))
        inserted = conn.execute("""INSERT INTO login_sessions(hash,owner,expires)
            SELECT ?,owner,? FROM account_passwords WHERE owner=? AND hash=?""",
            (agent_store.digest(token), now + 8 * 3600, owner, hashed))
        if not inserted.rowcount:
            raise HTTPException(401, "Thông tin tài khoản đã thay đổi.")
    response.headers["Cache-Control"] = "no-store"
    return {"token": token}


@router.get("/me")
def profile(owner: Annotated[str, Depends(current_owner)]):
    with db.connection() as conn:
        row = conn.execute("SELECT role FROM users WHERE user_id=?", (owner,)).fetchone()
    return {"username": owner, "role": row["role"] if row else "member"}


@router.post("/logout")
def logout(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]):
    if credentials and credentials.credentials.startswith("session."):
        with db.connection(write=True) as conn:
            conn.execute("DELETE FROM login_sessions WHERE hash=?", (agent_store.digest(credentials.credentials),))
    return {"ok": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", required=True)
    parser.add_argument("--role", choices=ROLES, required=True)
    args = parser.parse_args()
    password = getpass("Mật khẩu mới: ")
    if password != getpass("Nhập lại mật khẩu: "):
        parser.error("Mật khẩu không khớp.")
    agent_store.initialize()
    try:
        set_account(args.user, password, args.role)
    except ValueError as exc:
        parser.error(str(exc))
    print("Đã lưu tài khoản.")
