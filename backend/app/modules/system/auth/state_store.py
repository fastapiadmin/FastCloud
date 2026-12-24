"""基于 SQLite 的认证短期状态存储。

认证验证码等状态都需要在请求异常回滚时仍然保留（例如验证码校验
后密码错误），因此每次状态操作使用独立短事务，直接提交到 SQLite。
"""

from __future__ import annotations

import time

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError

from app.core.database import async_db_session
from app.modules.system.auth.model import AuthStateModel


class AuthStateStore:
    """认证流程一次性状态的持久化读写。"""

    @staticmethod
    async def get(namespace: str, key: str) -> str | None:
        now = int(time.time())
        async with async_db_session() as db:
            row = await db.get(AuthStateModel, {"namespace": namespace, "state_key": key})
            if row is None:
                return None
            if row.expires_at <= now:
                await db.delete(row)
                await db.commit()
                return None
            return row.payload

    @staticmethod
    async def set(namespace: str, key: str, payload: str, ttl_seconds: int) -> None:
        """写入或覆盖状态并刷新有效期。"""
        expires_at = int(time.time()) + max(1, int(ttl_seconds))
        async with async_db_session() as db:
            row = await db.get(AuthStateModel, {"namespace": namespace, "state_key": key})
            if row is None:
                db.add(AuthStateModel(namespace=namespace, state_key=key, payload=payload, expires_at=expires_at))
            else:
                row.payload = payload
                row.expires_at = expires_at
            await db.commit()

    @staticmethod
    async def set_if_absent(namespace: str, key: str, payload: str, ttl_seconds: int) -> bool:
        """仅当不存在（或已过期）时写入，用于发送间隔。"""
        now = int(time.time())
        expires_at = now + max(1, int(ttl_seconds))
        async with async_db_session() as db:
            row = await db.get(AuthStateModel, {"namespace": namespace, "state_key": key})
            if row is not None and row.expires_at > now:
                return False
            if row is None:
                db.add(AuthStateModel(namespace=namespace, state_key=key, payload=payload, expires_at=expires_at))
            else:
                row.payload = payload
                row.expires_at = expires_at
            try:
                await db.commit()
            except IntegrityError:
                await db.rollback()
                return False
            return True

    @staticmethod
    async def increment(namespace: str, key: str, ttl_seconds: int) -> int:
        """固定窗口计数：不存在/已过期时以 1 开始，否则加一并保持原过期时间。"""
        now = int(time.time())
        async with async_db_session() as db:
            row = await db.get(AuthStateModel, {"namespace": namespace, "state_key": key})
            if row is None or row.expires_at <= now:
                if row is None:
                    db.add(
                        AuthStateModel(
                            namespace=namespace,
                            state_key=key,
                            payload="1",
                            expires_at=now + max(1, int(ttl_seconds)),
                        )
                    )
                else:
                    row.payload = "1"
                    row.expires_at = now + max(1, int(ttl_seconds))
                count = 1
            else:
                try:
                    count = int(row.payload) + 1
                except (TypeError, ValueError):
                    count = 1
                row.payload = str(count)
            await db.commit()
            return count

    @staticmethod
    async def delete(namespace: str, key: str) -> None:
        async with async_db_session() as db:
            await db.execute(delete(AuthStateModel).where(AuthStateModel.namespace == namespace, AuthStateModel.state_key == key))
            await db.commit()

    @staticmethod
    async def cleanup_expired() -> int:
        async with async_db_session() as db:
            result = await db.execute(delete(AuthStateModel).where(AuthStateModel.expires_at <= int(time.time())))
            await db.commit()
            return result.rowcount or 0
