from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base_model import MappedBase


class UserSessionModel(MappedBase):
    """登录会话。

    会话必须跨请求保存（退出登录、刷新令牌轮换、单会话互斥），因此直接持久化到
    SQLite；它不属于缓存，服务重启后依然有效。
    """

    __tablename__: str = "sys_user_session"

    session_id: Mapped[str] = mapped_column(String(36), primary_key=True, comment="会话ID（JWT sub）")
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True, comment="用户ID")
    password_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, comment="签发时会话对应密码指纹")
    refresh_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, comment="当前 refresh token 指纹")
    previous_refresh_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="", comment="上一个 refresh token 指纹")
    rotated_at: Mapped[int] = mapped_column(Integer, nullable=False, default=0, comment="最近一次 refresh 轮换时间")
    created_at: Mapped[int] = mapped_column(Integer, nullable=False, comment="会话创建时间")
    expires_at: Mapped[int] = mapped_column(Integer, nullable=False, index=True, comment="会话过期时间")


class AuthStateModel(MappedBase):
    """认证流程中的短期状态：验证码与会话限流。

    这些是一次性业务状态，不是可淘汰、可重建的缓存，故直接落 SQLite。
    """

    __tablename__: str = "sys_auth_state"

    namespace: Mapped[str] = mapped_column(String(32), primary_key=True, comment="状态类别")
    state_key: Mapped[str] = mapped_column(String(128), primary_key=True, comment="状态键")
    payload: Mapped[str] = mapped_column(Text, nullable=False, comment="状态内容")
    expires_at: Mapped[int] = mapped_column(Integer, nullable=False, index=True, comment="过期时间戳")
