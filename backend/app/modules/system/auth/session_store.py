"""SQLite 登录会话存储。

替换原先依赖缓存的会话：保存会话绝对创建时间、密码指纹和 refresh token
轮换状态，支持退出登录、异常密码失效、刷新令牌重放撤销和单会话互斥。
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from sqlalchemy import delete, select, update

from app.core.database import async_db_session
from app.modules.system.auth.model import UserSessionModel


@dataclass(slots=True)
class SessionRecord:
    session_id: str
    user_id: int
    password_fingerprint: str
    refresh_token_hash: str
    previous_refresh_token_hash: str
    rotated_at: int
    created_at: int
    expires_at: int


def _to_record(row: UserSessionModel) -> SessionRecord:
    return SessionRecord(
        session_id=row.session_id,
        user_id=row.user_id,
        password_fingerprint=row.password_fingerprint,
        refresh_token_hash=row.refresh_token_hash,
        previous_refresh_token_hash=row.previous_refresh_token_hash,
        rotated_at=row.rotated_at,
        created_at=row.created_at,
        expires_at=row.expires_at,
    )


class SessionStore:
    """登录会话的直接数据库读写（不经过任何缓存）。"""

    @staticmethod
    async def create(
        session_id: str,
        user_id: int,
        password_fingerprint: str,
        refresh_token_hash: str,
        ttl_seconds: int,
    ) -> None:
        now = int(time.time())
        async with async_db_session() as db:
            await db.execute(delete(UserSessionModel).where(UserSessionModel.expires_at <= now))
            db.add(
                UserSessionModel(
                    session_id=session_id,
                    user_id=user_id,
                    password_fingerprint=password_fingerprint,
                    refresh_token_hash=refresh_token_hash,
                    previous_refresh_token_hash="",
                    rotated_at=now,
                    created_at=now,
                    expires_at=now + max(1, int(ttl_seconds)),
                )
            )
            await db.commit()

    @staticmethod
    async def get(session_id: str) -> SessionRecord | None:
        async with async_db_session() as db:
            row = (await db.execute(select(UserSessionModel).where(UserSessionModel.session_id == session_id))).scalar_one_or_none()
            if row is None:
                return None
            if row.expires_at <= int(time.time()):
                await db.delete(row)
                await db.commit()
                return None
            return _to_record(row)

    @staticmethod
    async def revoke(session_id: str) -> bool:
        async with async_db_session() as db:
            result = await db.execute(delete(UserSessionModel).where(UserSessionModel.session_id == session_id))
            await db.commit()
            return bool(result.rowcount)

    @staticmethod
    async def revoke_user_sessions(user_id: int) -> int:
        async with async_db_session() as db:
            result = await db.execute(delete(UserSessionModel).where(UserSessionModel.user_id == user_id))
            await db.commit()
            return result.rowcount or 0

    @staticmethod
    async def extend(session_id: str, ttl_seconds: int) -> None:
        async with async_db_session() as db:
            await db.execute(
                update(UserSessionModel)
                .where(UserSessionModel.session_id == session_id)
                .values(expires_at=int(time.time()) + max(1, int(ttl_seconds)))
            )
            await db.commit()

    @staticmethod
    async def rotate_refresh(
        session_id: str,
        refresh_token_hash: str,
        previous_refresh_token_hash: str,
        rotated_at: int,
        ttl_seconds: int,
    ) -> None:
        async with async_db_session() as db:
            await db.execute(
                update(UserSessionModel)
                .where(UserSessionModel.session_id == session_id)
                .values(
                    refresh_token_hash=refresh_token_hash,
                    previous_refresh_token_hash=previous_refresh_token_hash,
                    rotated_at=rotated_at,
                    expires_at=int(time.time()) + max(1, int(ttl_seconds)),
                )
            )
            await db.commit()
