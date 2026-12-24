import hashlib
import secrets
import time
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import Depends, Request, WebSocket
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.common.enums import RET
from app.config.setting import settings
from app.core.base_schema import AuthSchema, CoreUserSchema
from app.core.database import async_db_session
from app.core.exceptions import CustomException
from app.core.logger import logger
from app.core.permission import collect_role_permissions
from app.core.security import OAuth2Schema, decode_access_token
from app.modules.system.auth.session_store import SessionStore


async def db_getter(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """数据库会话 — 请求级生命周期管理。

    正常的请求事务在第一个 SQL 执行时自动开始，请求正常结束后提交；
    发生异常时回滚本轮事务。这样既保留请求级事务，也允许服务在需要时
    显式 ``commit()`` 释放 SQLite 写锁，然后继续开始下一轮事务。
    会话同时挂到 request.state，供操作日志等请求级收尾逻辑复用同一事务。
    """
    async with async_db_session() as session:
        request.state.db_session = session
        try:
            yield session
            if session.in_transaction():
                await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            request.state.db_session = None


async def get_current_user(
    token: str = Depends(OAuth2Schema),
) -> AuthSchema:
    """获取当前用户。

    认证使用独立的短生命周期数据库会话：请求/慢外部调用（LLM、模型探测等）
    不应因鉴权查询而全程占用连接池连接，也不应让认证事务跨过业务处理。
    需要数据库的端点应自行通过 ``Depends(db_getter)`` 获取请求级会话。
    """
    async with async_db_session() as db:
        return await _authenticate(token, db)


WS_TOKEN_SUBPROTOCOL = "access_token"


def get_websocket_token(websocket: WebSocket) -> tuple[str | None, str | None]:
    """解析 WebSocket 握手携带的令牌。

    优先读取 Sec-WebSocket-Protocol 中的 "access_token.<jwt>"：令牌不出现在 URL 中，
    不会进入网关/服务的 access log。无法自定义请求头的客户端仍可用 ?token= 兜底。

    参数:
    - websocket (WebSocket): WebSocket 连接对象。

    返回:
    - tuple[str | None, str | None]: (令牌, 握手需回显的子协议)；无令牌时返回 (None, None)。
    """
    for proto in websocket.headers.get("sec-websocket-protocol", "").split(","):
        proto = proto.strip()
        if proto.startswith(f"{WS_TOKEN_SUBPROTOCOL}."):
            token = proto[len(f"{WS_TOKEN_SUBPROTOCOL}.") :]
            if token:
                return token, WS_TOKEN_SUBPROTOCOL
    return websocket.query_params.get("token"), None


async def websocket_authenticate(websocket: WebSocket) -> tuple[AuthSchema, str | None]:
    """WebSocket 握手认证：解析令牌并校验，失败抛 CustomException。

    返回:
    - tuple[AuthSchema, str | None]: (认证信息, 握手需回显的子协议)。
    """
    token, subprotocol = get_websocket_token(websocket)
    if not token:
        raise CustomException(msg="未提供认证令牌")
    async with async_db_session() as db:
        auth = await _authenticate(token, db)
    return auth, subprotocol


async def _authenticate(
    token: str,
    db: AsyncSession,
) -> AuthSchema:
    """核心认证逻辑（HTTP 与 WebSocket 共享）"""
    if not token:
        raise CustomException(msg="认证已失效", code=RET.UNAUTHORIZED.code)

    # 处理Bearer token（兼容无空格/无前缀输入，避免 IndexError）
    if token.startswith("Bearer"):
        token = token[len("Bearer") :].strip()
        if not token:
            raise CustomException(msg="认证已失效", code=RET.UNAUTHORIZED.code)

    # Access JWT 始终校验 exp：短有效期由客户端 refresh 续期，数据库会话负责撤销与滑动空闲续期
    payload = decode_access_token(token, verify_exp=True)
    if not payload or payload.is_refresh:
        raise CustomException(msg="非法凭证", code=RET.INVALID_CREDENTIALS.code)

    session_id = payload.sub
    if not session_id:
        raise CustomException(msg="认证已失效", code=RET.UNAUTHORIZED.code)

    session = await SessionStore.get(session_id)
    if not session:
        raise CustomException(msg="认证已失效", code=RET.UNAUTHORIZED.code)

    user_id = session.user_id

    # 滑动过期续期：数据库会话为唯一判据，且受绝对上限约束
    if settings.TOKEN_SLIDING_EXPIRE:
        now = int(time.time())
        session_ttl = session.expires_at - now
        if session_ttl < settings.REFRESH_TOKEN_EXPIRE_SECONDS // 2:
            if now - session.created_at >= settings.SESSION_MAX_LIFETIME_SECONDS:
                await SessionStore.revoke(session_id)
                raise CustomException(msg="会话超过最大存活时长，请重新登录", code=RET.UNAUTHORIZED.code)
            await SessionStore.extend(session_id, settings.REFRESH_TOKEN_EXPIRE_SECONDS)

    # 每请求查库校验用户仍存在且未删除：token 只证明签发时身份，不证明现在。
    from app.modules.system.role.model import RoleModel  # 延迟导入：core 导入期不依赖业务层
    from app.modules.system.user.model import UserModel

    user_stmt = select(UserModel).where(
        UserModel.id == user_id,
        UserModel.is_deleted == False,  # noqa: E712
    ).options(selectinload(UserModel.roles).selectinload(RoleModel.menus))
    user_obj = (await db.execute(user_stmt)).scalars().first()
    if not user_obj:
        raise CustomException(msg="用户不存在", code=RET.UNAUTHORIZED.code)

    # 停用状态以数据库为准，避免旧会话继续使用
    if user_obj.status == 1:
        await SessionStore.revoke(session_id)
        raise CustomException(msg="用户已被停用", code=RET.UNAUTHORIZED.code)

    # 密码变更后旧会话立即失效：比较数据库密码哈希指纹
    pwd_fingerprint = hashlib.sha256(user_obj.password.encode()).hexdigest()
    if not secrets.compare_digest(session.password_fingerprint, pwd_fingerprint):
        await SessionStore.revoke(session_id)
        raise CustomException(msg="密码已变更，请重新登录", code=RET.UNAUTHORIZED.code)

    live_permissions, live_menu_ids = collect_role_permissions(user_obj)

    user = CoreUserSchema.model_validate(user_obj)
    return AuthSchema(
        user=user,
        permissions=live_permissions,
        menu_ids=live_menu_ids,
    )


class AuthPermission:
    """权限验证类"""

    def __init__(
        self,
        permissions: list[str] | None = None,
    ) -> None:
        """初始化权限验证

        参数:
        - permissions (list[str] | None): 权限标识列表。
        """
        self.permissions = permissions or []

    async def __call__(self, auth: AuthSchema = Depends(get_current_user)) -> AuthSchema:
        """调用权限验证

        参数:
        - auth (AuthSchema): 认证信息对象。

        返回:
        - AuthSchema: 已认证的权限信息对象。
        """
        user = auth.user
        if user.id is None or user.is_superuser:
            return auth

        if not self.permissions:
            return auth

        if "*" in self.permissions or "*:*:*" in self.permissions:
            return auth

        user_permissions = set[Any](auth.permissions)

        if not user_permissions:
            raise CustomException(msg="无权限操作", code=RET.FORBIDDEN.code)

        if not any(perm in user_permissions for perm in self.permissions):
            logger.error(f"用户缺少任何所需的权限: {self.permissions}")
            raise CustomException(msg="无权限操作", code=RET.NO_PERMISSION.code)

        return auth
