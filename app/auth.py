"""Shared authentication dependency for API routers."""
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import agent_store, db

_bearer = HTTPBearer(auto_error=False)


def current_owner(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(_bearer),
    ],
):
    if credentials is None:
        raise HTTPException(
            401,
            "Cần bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return agent_store.authenticate(credentials.credentials)



def current_staff(
    owner: Annotated[str, Depends(current_owner)],
):
    """Allow only specialists and administrators."""
    with db.connection() as conn:
        row = conn.execute(
            "SELECT role FROM users WHERE user_id=?",
            (owner,),
        ).fetchone()

    if not row or row["role"] not in {"specialist", "admin"}:
        raise HTTPException(
            403,
            "Chức năng này chỉ dành cho chuyên viên hoặc quản trị viên.",
        )

    return owner


def current_admin(owner: Annotated[str, Depends(current_owner)]):
    with db.connection() as conn:
        if not conn.execute("SELECT 1 FROM users WHERE user_id=? AND role='admin'", (owner,)).fetchone():
            raise HTTPException(403, "Chỉ quản trị viên được thực hiện thao tác này.")
    return owner
