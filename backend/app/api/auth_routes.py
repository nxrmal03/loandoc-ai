import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import settings
from app.core.dependencies import (
    failed_login_limiter,
    get_auth_service,
    get_current_user,
    get_token,
    signup_limiter,
)
from app.models.schemas import (
    AuthConfigResponse,
    LoginRequest,
    RegisterRequest,
    SessionResponse,
    UserResponse,
)
from app.services.auth_service import AuthService, EmailTakenError, User, normalise_email

router = APIRouter(prefix="/auth")
Auth = Annotated[AuthService, Depends(get_auth_service)]


def _new_session(auth: AuthService, user: User) -> SessionResponse:
    return SessionResponse(token=auth.create_session(user), user=UserResponse(email=user.email))


@router.get("/config", response_model=AuthConfigResponse)
def auth_config() -> AuthConfigResponse:
    return AuthConfigResponse(signup_code_required=bool(settings.signup_code))


@router.post("/register", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, auth: Auth) -> SessionResponse:
    if not signup_limiter.allow("all"):
        raise HTTPException(status_code=429, detail="Too many sign-ups. Please try again later.")
    if settings.signup_code and not hmac.compare_digest(
        body.signup_code.encode(), settings.signup_code.encode()
    ):
        raise HTTPException(status_code=403, detail="That sign-up code is not correct.")
    try:
        user = auth.register(body.email, body.password)
    except EmailTakenError as exc:
        raise HTTPException(
            status_code=409, detail="An account with this email already exists."
        ) from exc
    return _new_session(auth, user)


@router.post("/login", response_model=SessionResponse)
def login(body: LoginRequest, auth: Auth) -> SessionResponse:
    key = normalise_email(body.email)
    # Counted before the password is checked, so that parallel guesses cannot pass the limit.
    if not failed_login_limiter.allow(key):
        raise HTTPException(
            status_code=429, detail="Too many failed attempts. Please wait 15 minutes."
        )
    user = auth.authenticate(body.email, body.password)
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
