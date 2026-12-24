import hashlib
import json
import secrets
import time
import uuid
from datetime import datetime, timedelta
from typing import Any, NewType

import ua_parser
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.enums import EnvironmentEnum
from app.config.setting import settings
from app.core.base_schema import AuthSchema, JWTOutSchema, JWTPayloadSchema
from app.core.database import async_db_session
from app.core.exceptions import CustomException
from app.core.logger import logger
from app.core.permission import collect_role_permissions
from app.core.security import (
    CustomOAuth2PasswordRequestForm,
    create_access_token,
    decode_access_token,
)
from app.modules.system.auth.captcha_puzzle import build_puzzle
from app.modules.system.auth.session_store import SessionStore
from app.modules.system.auth.state_store import AuthStateStore
from app.modules.system.log.crud import LoginLogCRUD
from app.modules.system.log.schema import LoginLogCreateSchema
from app.modules.system.user.crud import UserCRUD
from app.modules.system.user.model import UserModel
from app.utils.common_util import get_random_character
from app.utils.ip_local_util import IpLocalUtil, get_client_fingerprint, get_client_ip
from app.utils.password_util import PwdUtil

from .schema import (
    CaptchaOutSchema,
    LoginOutSchema,
)

CaptchaKey = NewType("CaptchaKey", str)
CaptchaBase64 = NewType("CaptchaBase64", str)


async def _write_login_log(
    username: str,
    status: int,
    login_ip: str | None = None,
    login_location: str | None = None,
    request_os: str | None = None,
    request_browser: str | None = None,
    msg: str | None = None,
) -> int | None:
    """写入登录日志；失败不影响登录主流程，返回 None。"""
    try:
        async with async_db_session() as session, session.begin():
            _auth = AuthSchema()
            obj = await LoginLogCRUD(_auth, session).create(
                data=LoginLogCreateSchema(
                    username=username,
                    status=status,
                    login_ip=login_ip,
                    login_location=login_location,
                    request_os=request_os,
                    request_browser=request_browser,
                    msg=msg,
                ),
            )
            return obj.id if obj else None
    except Exception:
        # 登录日志失败不影响主流程，但静默吞会丢失审计线索——至少留应用日志
        logger.warning(f"登录审计日志写入失败: username={username}, msg={msg}", exc_info=True)
        return None


class LoginService:
    """登录认证服务"""

    def __init__(self, auth: AuthSchema, db: AsyncSession) -> None:
        self.auth = auth
        self.db = db

    @staticmethod
    def _collect_permissions(user: UserModel) -> tuple[list[str], list[int]]:
        """兼容旧调用：权限收集逻辑统一在 core.permission.collect_role_permissions。"""
        return collect_role_permissions(user)

    @staticmethod
    async def _check_login_rate_limit(request_ip: str | None) -> None:
        """登录限流（SQLite 固定窗口）：防账号密码无限爆破。

        爆破类攻击必须高频请求，窗口阈值取正常用户不可能达到的次数，
        误伤概率极低；状态库异常时放行（认证主流程优先），与全局限流策略一致。
        """
        if not request_ip or request_ip in ("unknown", "127.0.0.1", "localhost"):
            return
        try:
            count = await AuthStateStore.increment("login_rate_limit", request_ip, settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS)
            if count > settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS:
                raise CustomException(msg="登录尝试过于频繁，请稍后再试")
        except CustomException:
            raise
        except Exception as e:
            logger.warning(f"登录限流检查异常（已放行）: {e}")

    @classmethod
    async def authenticate_user(
        cls,
        request: Request,
        login_form: CustomOAuth2PasswordRequestForm,
        db: AsyncSession,
    ) -> LoginOutSchema:
        """用户认证"""
        ua_result = ua_parser.parse(request.headers.get("user-agent") or "")
        request_ip = get_client_ip(request)
        await cls._check_login_rate_limit(request_ip=request_ip)
        login_location = await IpLocalUtil.resolve_location(request_ip)
        _login_os = ua_result.os.family if ua_result.os else "Unknown"
        _login_browser = ua_result.user_agent.family if ua_result.user_agent else "Unknown"
        _login_username = login_form.username

        referer = request.headers.get("referer", "")
        # docs 豁免仅限非生产环境：Referer 完全由客户端控制，不能作为生产环境的安全边界
        request_from_docs = settings.ENVIRONMENT != EnvironmentEnum.PROD and referer.endswith(("docs", "redoc"))

        if settings.CAPTCHA_ENABLE and not request_from_docs:
            if not login_form.captcha_key:
                raise CustomException(msg="验证码不能为空")
            # 滑块模式：slider_complete 已验证身份，此处仅校验状态
            await CaptchaService.check_captcha(
                request=request,
                key=login_form.captcha_key,
            )

        auth = AuthSchema()
        user = await UserCRUD(auth, db).get(username=login_form.username, preload=["roles", "roles.menus"])

        if not user:
            await _write_login_log(
                username=_login_username,
                status=2,
                login_ip=request_ip,
                login_location=login_location,
                request_os=_login_os,
                request_browser=_login_browser,
                msg="用户不存在",
            )
            raise CustomException(msg="用户不存在")

        if not await PwdUtil.averify_password(plain_password=login_form.password, password_hash=user.password):
            await _write_login_log(
                username=_login_username,
                status=2,
                login_ip=request_ip,
                login_location=login_location,
                request_os=_login_os,
                request_browser=_login_browser,
                msg="账号或密码错误",
            )
            raise CustomException(msg="账号或密码错误")
        if user.status == 1:
            await _write_login_log(
                username=_login_username,
                status=2,
                login_ip=request_ip,
                login_location=login_location,
                request_os=_login_os,
                request_browser=_login_browser,
                msg="用户已被停用",
            )
            raise CustomException(msg="用户已被停用")

        user = await cls.prepare_user_for_login(db=db, user=user)
        if not login_form.login_type:
            raise CustomException(msg="登录类型不能为空")

        token = await cls.create_token(
            request=request,
            user=user,
            login_type=login_form.login_type,
            login_location=login_location,
        )

        await _write_login_log(
            username=user.username,
            status=1,
            login_ip=request_ip,
            login_location=login_location,
            request_os=_login_os,
            request_browser=_login_browser,
            msg="登录成功",
        )

        return cls.build_login_out(token=token, user=user)

    @staticmethod
    async def prepare_user_for_login(db: AsyncSession, user: UserModel) -> UserModel:
        """登录前可用性校验并刷新最后登录时间。"""
        if user.status == 1:
            raise CustomException(msg="用户已被停用")
        refreshed = await UserCRUD(AuthSchema(), db).get(id=user.id, preload=["roles", "roles.menus"])
        if not refreshed:
            raise CustomException(msg="用户不存在")
        refreshed.last_login = datetime.now()
        await db.flush()
        # SQLite：提交短事务释放写锁，避免后续独立登录日志事务等满 busy_timeout
        await db.commit()
        return refreshed

    @staticmethod
    def build_login_out(token: JWTOutSchema, user: UserModel) -> LoginOutSchema:
        """组装登录响应：令牌 + 用户基础信息。"""
        user_info: dict[str, Any] = {
            "id": user.id,
            "username": user.username,
            "name": user.name,
            "avatar": user.avatar,
            "is_superuser": user.is_superuser,
        }
        return LoginOutSchema(
            access_token=token.access_token,
            refresh_token=token.refresh_token,
            expires_in=token.expires_in,
            token_type=token.token_type,
            user_info=user_info,
        )

    @staticmethod
    def _refresh_fingerprint(token: str) -> str:
        """refresh token 只存不可逆指纹，避免数据库泄露后可直接使用。"""
        return hashlib.sha256(token.encode()).hexdigest()

    @staticmethod
    def single_session_enforced(demo_enabled: bool = False) -> bool:
        """演示环境允许多人共用账号；非演示环境才执行单会话策略。"""
        return settings.MAX_SESSIONS_PER_USER == 1 and not (demo_enabled and settings.SINGLE_SESSION_BYPASS_DEMO)

    @staticmethod
    async def _revoke_user_sessions(user_id: int) -> None:
        """单会话策略：撤销该用户所有旧会话及其 refresh token。"""
        revoked = await SessionStore.revoke_user_sessions(user_id)
        if revoked:
            logger.info(f"单会话策略：用户 {user_id} 已撤销 {revoked} 个旧会话")

    @classmethod
    async def create_token(
        cls,
        request: Request,
        user: UserModel,
        login_type: str,
        login_location: str | None = None,
    ) -> JWTOutSchema:
        """创建访问令牌和刷新令牌。

        login_location 由调用方在登录前置流程中已解析时直接透传（账号密码登录），
        避免同一 IP 重复解析；为 None 时在此解析。
        """
        session_id = str(uuid.uuid4())
        request_ip = get_client_ip(request)

        if login_location is None:
            login_location = await IpLocalUtil.resolve_location(request_ip)

        access_expires = timedelta(seconds=settings.ACCESS_TOKEN_EXPIRE_SECONDS)
        refresh_expires = timedelta(seconds=settings.REFRESH_TOKEN_EXPIRE_SECONDS)

        now = datetime.now()

        # 单会话策略：演示环境允许多人共用账号；非演示环境先撤销旧会话
        if LoginService.single_session_enforced(settings.DEMO_ENABLE):
            await LoginService._revoke_user_sessions(user.id)

        access_token = create_access_token(
            payload=JWTPayloadSchema(
                sub=session_id,
                is_refresh=False,
                exp=now + access_expires,
                jti=uuid.uuid4().hex,
            ),
        )
        refresh_token = create_access_token(
            payload=JWTPayloadSchema(
                sub=session_id,
                is_refresh=True,
                exp=now + refresh_expires,
                jti=uuid.uuid4().hex,
            ),
        )

        await SessionStore.create(
            session_id=session_id,
            user_id=user.id,
            password_fingerprint=hashlib.sha256(user.password.encode()).hexdigest(),
            refresh_token_hash=LoginService._refresh_fingerprint(refresh_token),
            ttl_seconds=int(refresh_expires.total_seconds()),
        )

        return JWTOutSchema(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=int(access_expires.total_seconds()),
            token_type=settings.TOKEN_TYPE,
        )

    @classmethod
    async def refresh_token(
        cls,
        db: AsyncSession,
        refresh_token: str,
    ) -> JWTOutSchema:
        """刷新访问令牌"""
        token_payload: JWTPayloadSchema = decode_access_token(token=refresh_token)
        if not token_payload.is_refresh:
            raise CustomException(msg="非法凭证，请传入刷新令牌")

        session_id = token_payload.sub
        session = await SessionStore.get(session_id)
        if not session:
            raise CustomException(msg="会话已过期，请重新登录")

        # refresh token family：
        # - current 匹配：正常轮换
        # - previous 在宽限期内：视为并发标签页重试，允许再轮换
        # - 其他情况：判定重放，撤销整个会话
        if session.created_at + settings.SESSION_MAX_LIFETIME_SECONDS < int(time.time()):
            await SessionStore.revoke(session_id)
            raise CustomException(msg="登录已超过最长有效期，请重新登录")

        incoming_fingerprint = LoginService._refresh_fingerprint(refresh_token)
        current = session.refresh_token_hash
        previous = session.previous_refresh_token_hash
        is_current = bool(current and secrets.compare_digest(current, incoming_fingerprint))
        rotated_at = session.rotated_at
        is_previous_grace = bool(
            previous
            and secrets.compare_digest(previous, incoming_fingerprint)
            and rotated_at > 0
            and int(time.time()) - rotated_at <= settings.REFRESH_TOKEN_REUSE_GRACE_SECONDS
        )
        if not (is_current or is_previous_grace):
            await SessionStore.revoke(session_id)
            logger.warning(f"检测到疑似 refresh token 重放，已撤销会话: {session_id}")
            raise CustomException(msg="刷新凭证已失效，请重新登录")

        user_id = session.user_id

        if not session_id or not user_id:
            raise CustomException(msg="非法凭证,无法获取会话编号或用户ID")

        auth = AuthSchema()
        user = await UserCRUD(auth, db).get(id=user_id)
        if not user:
            raise CustomException(msg="刷新token失败，用户不存在")
        if user.status == 1:
            raise CustomException(msg="用户已被停用")

        access_expires = timedelta(seconds=settings.ACCESS_TOKEN_EXPIRE_SECONDS)
        refresh_expires = timedelta(seconds=settings.REFRESH_TOKEN_EXPIRE_SECONDS)
        now = datetime.now()

        access_token = create_access_token(
            payload=JWTPayloadSchema(
                sub=session_id,
                is_refresh=False,
                exp=now + access_expires,
                jti=uuid.uuid4().hex,
            ),
        )
        refresh_token_new = create_access_token(
            payload=JWTPayloadSchema(
                sub=session_id,
                is_refresh=True,
                exp=now + refresh_expires,
                jti=uuid.uuid4().hex,
            ),
        )

        await SessionStore.rotate_refresh(
            session_id=session_id,
            refresh_token_hash=LoginService._refresh_fingerprint(refresh_token_new),
            previous_refresh_token_hash=current,
            rotated_at=int(time.time()),
            ttl_seconds=int(refresh_expires.total_seconds()),
        )

        return JWTOutSchema(
            access_token=access_token,
            refresh_token=refresh_token_new,
            token_type=settings.TOKEN_TYPE,
            expires_in=int(access_expires.total_seconds()),
        )

    @staticmethod
    async def logout(token: str) -> bool:
        """退出登录"""
        payload: JWTPayloadSchema = decode_access_token(token=token)
        session_id = payload.sub

        if not session_id:
            raise CustomException(msg="非法凭证,无法获取会话编号")

        await SessionStore.revoke(session_id)

        logger.info(f"用户退出登录成功,会话编号:{session_id}")

        return True


class CaptchaService:
    """验证码服务 — 滑块拖动模式

    滑块是纯前端交互，服务端拿不到任何可信的人机证据（拖动轨迹可以伪造），
    因此这里只能把「一次验证码」的可用范围收窄到签发它的那个来源：
    - 来源指纹绑定（IP + UA）：key 无法被批量预取后投毒给其它请求；
    - 最小驻留时长：签发后立刻回交 complete 的脚本会被拒；
    - 一次性消费：校验通过即删除，杜绝重放。
    需要真正的防机器能力，应改为服务端出题的图形/行为验证码（需前端配合）。
    """

    PENDING = "pending"
    VERIFIED = "verified"

    @staticmethod
    async def _read_state(captcha_key: str) -> dict:
        """读取持久化的验证码状态。"""
        raw = await AuthStateStore.get("captcha", captcha_key)
        if not raw:
            raise CustomException(msg="验证码已过期，请刷新")
        if isinstance(raw, bytes):
            raw = raw.decode()
        try:
            state = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return {"status": raw, "fingerprint": "", "issued_at": 0.0, "target_x": None}
        if not isinstance(state, dict):
            return {"status": "", "fingerprint": "", "issued_at": 0.0, "target_x": None}
        return {
            "status": state.get("status", ""),
            "fingerprint": state.get("fingerprint", ""),
            "issued_at": float(state.get("issued_at") or 0.0),
            "target_x": state.get("target_x"),
        }

    @staticmethod
    async def _write_state(
        captcha_key: str,
        status: str,
        fingerprint: str,
        issued_at: float,
        target_x: int | None = None,
    ) -> None:
        await AuthStateStore.set(
            "captcha",
            captcha_key,
            json.dumps(
                {
                    "status": status,
                    "fingerprint": fingerprint,
                    "issued_at": issued_at,
                    "target_x": target_x,
                }
            ),
            settings.CAPTCHA_EXPIRE_SECONDS,
        )

    @staticmethod
    def _matches(state: dict, request: Request) -> bool:
        """来源是否与签发时一致（历史无指纹状态一律放行）。"""
        return not state["fingerprint"] or state["fingerprint"] == get_client_fingerprint(request)

    @staticmethod
    async def get_captcha(request: Request) -> CaptchaOutSchema:
        """获取拼图验证码：服务端出题，缺口横坐标只保存在服务端。"""
        if not settings.CAPTCHA_ENABLE:
            return CaptchaOutSchema(enable=False)

        captcha_key = get_random_character()
        puzzle = build_puzzle(captcha_key)
        await CaptchaService._write_state(
            captcha_key=captcha_key,
            status=CaptchaService.PENDING,
            fingerprint=get_client_fingerprint(request),
            issued_at=time.time(),
            target_x=puzzle["target_x"],
        )

        return CaptchaOutSchema(
            enable=settings.CAPTCHA_ENABLE,
            key=CaptchaKey(captcha_key),
            img_base=CaptchaBase64(puzzle["img_base"]),
            piece_base=CaptchaBase64(puzzle["piece_base"]),
            piece_y=puzzle["piece_y"],
            piece_width=puzzle["piece_width"],
            piece_height=puzzle["piece_height"],
            bg_width=puzzle["bg_width"],
            bg_height=puzzle["bg_height"],
        )

    @staticmethod
    async def slider_complete(
        request: Request,
        captcha_key: str,
        position: int | None = None,
    ) -> dict:
        """校验拼图位置并标记验证通过"""
        if not captcha_key:
            raise CustomException(msg="验证码标识不能为空")

        state = await CaptchaService._read_state(captcha_key=captcha_key)
        if state["status"] == CaptchaService.VERIFIED:
            raise CustomException(msg="验证码已使用")
        if state["status"] != CaptchaService.PENDING:
            raise CustomException(msg="验证码状态异常，请刷新重试")
        if not CaptchaService._matches(state, request):
            logger.warning("滑块验证来源与签发来源不一致，已拒绝: key={}", captcha_key)
            raise CustomException(msg="验证码无效，请刷新重试")
        # 签发与完成可能落在不同进程/不同主机，只能用墙钟；出现负值说明时钟回拨，放行以免误伤
        target_x = state.get("target_x")
        if target_x is not None:
            if position is None:
                raise CustomException(msg="请拖动滑块完成拼图")
            if abs(int(position) - int(target_x)) > 8:
                raise CustomException(msg="拼图位置不正确，请重试")

        elapsed = time.time() - state["issued_at"]
        if 0 <= elapsed < settings.CAPTCHA_MIN_VERIFY_SECONDS:
            raise CustomException(msg="验证过于频繁，请完成滑块后重试")

        # 标记为已验证（保留签发时间与指纹，供登录时二次确认来源）
        await CaptchaService._write_state(
            captcha_key=captcha_key,
            status=CaptchaService.VERIFIED,
            fingerprint=state["fingerprint"] or get_client_fingerprint(request),
            issued_at=state["issued_at"],
            target_x=target_x,
        )

        return {"captcha_key": captcha_key, "verified": True}

    @staticmethod
    async def check_captcha(request: Request, key: str) -> bool:
        """校验滑块验证码：检查 key 状态是否为 verified 并确认来源一致，通过后立即消费。"""
        state = await CaptchaService._read_state(captcha_key=key)
        if state["status"] != CaptchaService.VERIFIED:
            raise CustomException(msg="请先完成滑块验证")
        await AuthStateStore.delete("captcha", key)
        if not CaptchaService._matches(state, request):
            logger.warning("登录使用的验证码与签发来源不一致: key={}", key)
            raise CustomException(msg="验证码无效，请刷新重试")
        return True
