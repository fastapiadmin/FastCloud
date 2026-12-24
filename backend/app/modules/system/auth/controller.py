from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.response import ErrorResponse, ResponseSchema, SuccessResponse
from app.config.setting import settings
from app.core.base_schema import JWTOutSchema
from app.core.dependencies import db_getter, get_current_user
from app.core.logger import logger
from app.core.router_class import OperationLogRoute
from app.core.security import CustomOAuth2PasswordRequestForm

from .schema import (
    CaptchaOutSchema,
    LoginOutSchema,
    SliderCompleteOutSchema,
    SliderCompleteSchema,
)
from .service import (
    CaptchaService,
    LoginService,
)

AuthRouter = APIRouter(route_class=OperationLogRoute, prefix="/auth", tags=["认证授权"])


def _refresh_cookie_secure() -> bool:
    """Cookie Secure：显式配置优先；未配置时生产默认 true。"""
    if settings.REFRESH_COOKIE_SECURE is not None:
        return settings.REFRESH_COOKIE_SECURE
    return settings.ENVIRONMENT.value == "prod"


def _set_refresh_cookie(response: JSONResponse, refresh_token: str, *, remember: bool = True) -> None:
    """Web 端 refresh token 只写 HttpOnly Cookie；body 仍返回给 H5 兼容。"""
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_SECONDS if remember else None,
        httponly=True,
        secure=_refresh_cookie_secure(),
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        domain=settings.REFRESH_COOKIE_DOMAIN or None,
        path=settings.REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: JSONResponse) -> None:
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        secure=_refresh_cookie_secure(),
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        domain=settings.REFRESH_COOKIE_DOMAIN or None,
    )


@AuthRouter.post("/login", summary="登录", response_model=LoginOutSchema)
async def login_for_access_token_controller(
    request: Request,
    db: Annotated[AsyncSession, Depends(db_getter)],
    login_form: Annotated[CustomOAuth2PasswordRequestForm, Depends()],
) -> JSONResponse | LoginOutSchema:
    login_result: LoginOutSchema = await LoginService.authenticate_user(request=request, login_form=login_form, db=db)

    logger.info(f"用户{login_form.username}登录成功")

    if settings.DOCS_URL in request.headers.get("referer", ""):
        return login_result
    refresh_token = login_result.refresh_token
    response_data = login_result
    if request.headers.get("X-Auth-Client") == "web":
        # Web 只通过 HttpOnly Cookie 持有 refresh token，JSON 不回传
        response_data = login_result.model_copy(update={"refresh_token": ""})
    response = SuccessResponse(data=response_data, msg="登录成功")
    _set_refresh_cookie(response, refresh_token, remember=login_form.remember)
    return response


@AuthRouter.post("/token/refresh", summary="刷新token", response_model=ResponseSchema[JWTOutSchema])
async def get_new_token_controller(
    request: Request,
    db: Annotated[AsyncSession, Depends(db_getter)],
    payload: Annotated[str | None, Body(description="刷新token参数（H5 兼容；Web 使用 HttpOnly Cookie）")] = None,
) -> JSONResponse:
    refresh_token = payload or request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not refresh_token:
        from app.core.exceptions import CustomException

        raise CustomException(msg="刷新凭证不存在，请重新登录")
    new_token: JWTOutSchema = await LoginService.refresh_token(db=db, refresh_token=refresh_token)
    response_data = new_token
    if request.headers.get("X-Auth-Client") == "web":
        response_data = new_token.model_copy(update={"refresh_token": ""})
    response = SuccessResponse(data=response_data, msg="刷新成功")
    _set_refresh_cookie(response, new_token.refresh_token, remember=True)
    return response


@AuthRouter.get("/captcha/get", summary="获取验证码", response_model=ResponseSchema[CaptchaOutSchema])
async def get_captcha_for_login_controller(
    request: Request,
) -> JSONResponse:
    captcha: CaptchaOutSchema = await CaptchaService.get_captcha(request=request)
    return SuccessResponse(data=captcha, msg="获取验证码成功")


@AuthRouter.post("/captcha/slider/complete", summary="滑块验证完成", response_model=ResponseSchema[SliderCompleteOutSchema])
async def slider_complete_controller(
    request: Request,
    body: Annotated[SliderCompleteSchema, Body(description="滑块验证参数")],
) -> JSONResponse:
    result: dict[str, Any] = await CaptchaService.slider_complete(request=request, captcha_key=body.captcha_key, position=body.position)
    return SuccessResponse(data=result, msg="滑块验证成功")


@AuthRouter.post("/logout", summary="退出登录", response_model=ResponseSchema[None], dependencies=[Depends(get_current_user)])
async def logout_controller(
    request: Request,
    payload: Annotated[str | None, Body(description="退出登录参数（H5 兼容）")] = None,
) -> JSONResponse:
    token = payload or request.cookies.get(settings.REFRESH_COOKIE_NAME) or request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if token and await LoginService.logout(token=token):
        logger.info("退出成功")
        response = SuccessResponse(msg="退出成功")
        _clear_refresh_cookie(response)
        return response
    response = ErrorResponse(msg="退出失败")
    _clear_refresh_cookie(response)
    return response
