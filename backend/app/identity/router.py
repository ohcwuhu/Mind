"""认证与账号路由：注册登录、令牌刷新、资料、数据导出、账号注销。"""

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.service import record_audit
from app.content.schemas import ArticleListOut
from app.content.service import article_to_out, list_my_favorites
from app.growth.schemas import BadgeOut
from app.growth.service import my_badges
from app.identity.deletion import delete_account_data
from app.identity.export import (
    create_data_export,
    export_path,
    get_export_or_404,
    list_data_exports,
)
from app.identity.models import User
from app.identity.schemas import (
    AuthOut,
    ChangePasswordIn,
    DeleteAccountIn,
    EmailBindIn,
    EmailCodeIn,
    EmailLoginIn,
    LoginIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    UserPatchIn,
)
from app.identity.service import (
    REFRESH_COOKIE,
    authenticate_user,
    bind_email,
    change_password,
    deactivate_account,
    email_login,
    issue_refresh_token,
    register_user,
    reset_password,
    revoke_refresh_token,
    rotate_refresh_token,
    send_verification_code,
    to_user_out,
)
from app.identity.deps import get_current_user
from app.platform.api import ok, paginated
from app.platform.cache import rate_limit
from app.platform.clock import to_iso, utcnow_naive
from app.platform.config import settings
from app.platform.deps import get_async_db
from app.platform.errors import AppError
from app.platform.security import blacklist_access_token, create_access_token, verify_password

auth_router = APIRouter(prefix="/auth", tags=["auth"])
users_router = APIRouter(prefix="/users", tags=["users"])


def set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=token,
        max_age=settings.refresh_token_expire_days * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api/v1/auth",
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")


def get_refresh_token(request: Request) -> str:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise AppError(401, "UNAUTHORIZED", "登录状态已失效，请重新登录")
    return token


@auth_router.post("/register", status_code=201)
async def register(
    body: RegisterIn,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_async_db),
    _limiter: None = Depends(rate_limit("register", 5, 60)),
) -> dict:
    user = await register_user(
        db,
        body.phone,
        body.password,
        body.nickname,
        body.privacy_agreed,
        body.service_agreed,
        body.gender,
    )
    access_token, expires_in = create_access_token(user.id, user.role)
    refresh_token = await issue_refresh_token(db, user)
    set_refresh_cookie(response, refresh_token)
    payload = AuthOut(accessToken=access_token, expiresIn=expires_in, user=to_user_out(user))
    return ok(payload.model_dump(by_alias=True), trace_id=request.state.trace_id)


@auth_router.post("/login")
async def login(
    body: LoginIn,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_async_db),
    _limiter: None = Depends(rate_limit("login", 10, 60)),
) -> dict:
    user = await authenticate_user(db, body.phone, body.password)
    user.last_login_at = utcnow_naive()
    await db.commit()
    access_token, expires_in = create_access_token(user.id, user.role)
    refresh_token = await issue_refresh_token(db, user)
    set_refresh_cookie(response, refresh_token)
    payload = AuthOut(accessToken=access_token, expiresIn=expires_in, user=to_user_out(user))
    return ok(payload.model_dump(by_alias=True), trace_id=request.state.trace_id)


@auth_router.post("/refresh")
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_async_db),
    _limiter: None = Depends(rate_limit("refresh", 20, 60)),
) -> dict:
    raw_token = get_refresh_token(request)
    new_token, user = await rotate_refresh_token(db, raw_token)
    access_token, expires_in = create_access_token(user.id, user.role)
    set_refresh_cookie(response, new_token)
    payload = TokenOut(accessToken=access_token, expiresIn=expires_in)
    return ok(payload.model_dump(by_alias=True), trace_id=request.state.trace_id)


@auth_router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: AsyncSession = Depends(get_async_db),
) -> Response:
    raw_token = request.cookies.get(REFRESH_COOKIE)
    if raw_token:
        await revoke_refresh_token(db, raw_token)
    if authorization and authorization.lower().startswith("bearer "):
        blacklist_access_token(authorization[7:])
    clear_refresh_cookie(response)
    return Response(status_code=204)


@auth_router.post("/email-code")
async def request_email_code(
    body: EmailCodeIn,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    _limiter: None = Depends(rate_limit("email_code", 10, 300)),
) -> dict:
    await send_verification_code(db, body.email, body.purpose)
    return ok({"message": "验证码已发送"}, trace_id=request.state.trace_id)


@auth_router.post("/email-login")
async def login_by_email(
    body: EmailLoginIn,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_async_db),
    _limiter: None = Depends(rate_limit("email_login", 10, 300)),
) -> dict:
    user = await email_login(db, body.email, body.code)
    access_token, expires_in = create_access_token(user.id, user.role)
    refresh_token = await issue_refresh_token(db, user)
    set_refresh_cookie(response, refresh_token)
    payload = AuthOut(accessToken=access_token, expiresIn=expires_in, user=to_user_out(user))
    return ok(payload.model_dump(by_alias=True), trace_id=request.state.trace_id)


@auth_router.post("/reset-password")
async def reset_password_endpoint(
    body: ResetPasswordIn,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    _limiter: None = Depends(rate_limit("reset_password", 10, 300)),
) -> dict:
    await reset_password(db, body.email, body.code, body.new_password)
    return ok({"message": "密码已重置，请重新登录"}, trace_id=request.state.trace_id)


def _bearer_token(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:]
    return None


@users_router.get("/me")
async def get_me(request: Request, user: User = Depends(get_current_user)) -> dict:
    return ok(to_user_out(user).model_dump(by_alias=True), trace_id=request.state.trace_id)


@users_router.patch("/me")
async def patch_me(
    body: UserPatchIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    data = body.model_dump(exclude_unset=True)
    if "nickname" in data:
        user.nickname = data["nickname"]
    if "avatarUrl" in data:
        user.avatar_url = data["avatarUrl"]
    if "gender" in data:
        user.gender = data["gender"]
    await db.commit()
    await db.refresh(user)
    return ok(to_user_out(user).model_dump(by_alias=True), trace_id=request.state.trace_id)


@users_router.post("/me/email")
async def bind_my_email(
    body: EmailBindIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    updated = await bind_email(db, user, body.email, body.code)
    return ok(to_user_out(updated).model_dump(by_alias=True), trace_id=request.state.trace_id)


@users_router.get("/me/favorites")
async def my_favorites(
    request: Request,
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    rows, total = await list_my_favorites(db, user.id, page, pageSize)
    items = [ArticleListOut(**article_to_out(a, set([a.id]))).model_dump(by_alias=True) for a in rows]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@users_router.post("/me/password")
async def change_my_password(
    body: ChangePasswordIn,
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    await change_password(db, user, body.old_password, body.new_password)
    token = _bearer_token(authorization)
    if token:
        blacklist_access_token(token)
    return ok({"message": "密码已修改"}, trace_id=request.state.trace_id)


@users_router.post("/me/deactivate")
async def deactivate_me(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    await deactivate_account(db, user)
    token = _bearer_token(authorization)
    if token:
        blacklist_access_token(token)
    return ok({"message": "账号已注销"}, trace_id=request.state.trace_id)


@users_router.post("/me/delete")
async def delete_me(
    body: DeleteAccountIn,
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    """注销删除（被遗忘权）：删除/匿名化个人数据，财务与履约记录保留。"""
    if not verify_password(body.password, user.password_hash):
        raise AppError(401, "CREDENTIAL_INVALID", "密码错误")
    await delete_account_data(db, user, ip=request.client.host if request.client else None)
    token = _bearer_token(authorization)
    if token:
        blacklist_access_token(token)
    return ok({"message": "账号已删除，个人数据已清除"}, trace_id=request.state.trace_id)


@users_router.post("/me/data-export", status_code=201)
async def create_my_data_export(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
    _limiter: None = Depends(rate_limit("data_export", 3, 3600)),
) -> dict:
    record = await create_data_export(db, user)
    await record_audit(
        db,
        actor_user_id=user.id,
        actor_role="USER",
        action="USER_DATA_EXPORT",
        target_type="USER",
        target_id=user.id,
        ip=request.client.host if request.client else None,
    )
    await db.commit()
    return ok(
        {
            "id": record.id,
            "status": record.status,
            "format": record.format,
            "expiresAt": to_iso(record.expires_at),
        },
        trace_id=request.state.trace_id,
    )


@users_router.get("/me/data-exports")
async def my_data_exports(
    request: Request,
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    items, total = await list_data_exports(db, user.id, page, pageSize)
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@users_router.get("/me/data-exports/{export_id}/download")
async def download_my_data_export(
    export_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> FileResponse:
    record = await get_export_or_404(db, user.id, export_id)
    path = export_path(record)
    return FileResponse(
        path,
        media_type="application/json",
        filename=f"mindbasic-data-export-{record.id}.json",
    )


@users_router.get("/me/badges")
async def my_badges_endpoint(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    items = [BadgeOut(**b).model_dump(by_alias=True) for b in await my_badges(db, user.id)]
    return ok({"items": items}, trace_id=request.state.trace_id)