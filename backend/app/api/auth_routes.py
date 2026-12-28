import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.client_ip import client_ip
from app.core.config import settings
from app.core.dependencies import (
    failed_login_limiter,
    get_auth_service,
    get_current_user,
    get_token,
    ip_bad_code_limiter,
    ip_login_limiter,
    ip_signup_limiter,
    signup_limiter,
)
from app.models.schemas import (
    AuthConfigResponse,
    LoginRequest,
    RegisterRequest,
    SessionResponse,
    UserResponse,
)
from app.services.auth_service import (
    AuthService,
    EmailTakenError,
    ServerBusyError,
    User,
    normalise_email,
)

router = APIRouter(prefix="/auth")
Auth = Annotated[AuthService, Depends(get_auth_service)]


def _busy() -> HTTPException:
    return HTTPException(
        status_code=503,
        detail="The server is busy. Please try again in a moment.",
        headers={"Retry-After": "5"},
    )


def _too_many_sign_ups() -> HTTPException:
    return HTTPException(status_code=429, detail="Too many sign-ups. Please try again later.")


def _check_signup_code(code: str, ip: str | None) -> None:
    if not settings.signup_code:
        return
    # Counted before the comparison, so that parallel guesses cannot pass the limit.
    if ip and not ip_bad_code_limiter.allow(ip):
        raise HTTPException(status_code=429, detail="Too many wrong codes. Please try again later.")
    if not hmac.compare_digest(code.encode(), settings.signup_code.encode()):
        raise HTTPException(status_code=403, detail="That sign-up code is not correct.")
    if ip:
        ip_bad_code_limiter.refund(ip)


def _new_session(auth: AuthService, user: User) -> SessionResponse:
    return SessionResponse(token=auth.create_session(user), user=UserResponse(email=user.email))


@router.get("/config", response_model=AuthConfigResponse)
def auth_config() -> AuthConfigResponse:
    return AuthConfigResponse(signup_code_required=bool(settings.signup_code))


@router.post("/register", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, request: Request, auth: Auth) -> SessionResponse:
    ip = client_ip(request)
    # The code first: wrong guesses must not use up everyone's sign-ups.
    _check_signup_code(body.signup_code, ip)
    if ip and not ip_signup_limiter.allow(ip):
        raise _too_many_sign_ups()
    if not signup_limiter.allow("all"):
        raise _too_many_sign_ups()
    try:
        user = auth.register(body.email, body.password)
    except ServerBusyError as exc:
        signup_limiter.refund("all")
        raise _busy() from exc
    except EmailTakenError as exc:
        raise HTTPException(
            status_code=409, detail="An account with this email already exists."
        ) from exc
    return _new_session(auth, user)


@router.post("/login", response_model=SessionResponse)
def login(body: LoginRequest, request: Request, auth: Auth) -> SessionResponse:
    ip = client_ip(request)
    # First, so that one address cannot use up other people's limits.
    if ip and not ip_login_limiter.allow(ip):
        raise HTTPException(
            status_code=429, detail="Too many sign-in attempts. Please wait a few minutes."
        )
    key = normalise_email(body.email)
    # Counted before the password is checked, so that parallel guesses cannot pass the limit.
    if not failed_login_limiter.allow(key):
        raise HTTPException(
            status_code=429, detail="Too many failed attempts. Please wait 15 minutes."
        )
    try:
        user = auth.authenticate(body.email, body.password)
    except ServerBusyError as exc:
        failed_login_limiter.refund(key)
        raise _busy() from exc
    if user is None:
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    failed_login_limiter.forget(key)
    return _new_session(auth, user)


@router.get("/me", response_model=UserResponse)
def me(user: Annotated[User, Depends(get_current_user)]) -> UserResponse:
    return UserResponse(email=user.email)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(token: Annotated[str, Depends(get_token)], auth: Auth) -> None:
    auth.end_session(token)
