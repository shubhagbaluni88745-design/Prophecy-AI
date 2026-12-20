from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user, record_audit_log
from backend.app.core.config import get_settings
from backend.app.core.rate_limit import limiter
from backend.app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    mask_email,
    verify_password,
)
from backend.app.db.models import User
from backend.app.db.session import get_db
from backend.app.schemas.api import RefreshTokenRequest, TokenResponse, UserLoginRequest, UserRegisterRequest

router = APIRouter(prefix="/auth", tags=["Authentication"])
_settings = get_settings()


def _auth_rate_limit() -> str:
    return "1000/minute" if _settings.APP_ENV.strip().lower() in {"test", "testing"} else _settings.RATE_LIMIT_AUTH


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(_auth_rate_limit)
def register(payload: UserRegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Invalid email address format.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role="viewer",  # Least privilege default
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    record_audit_log(db, request, action="register", resource="/auth/register", user=user, status_code=201, details=mask_email(email))
    return TokenResponse(
        access_token=create_access_token(user.email, user.role),
        refresh_token=create_refresh_token(user.email, user.role),
        user={"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
    )


@router.post("/login", response_model=TokenResponse)
@limiter.limit(_auth_rate_limit)
def login(payload: UserLoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        record_audit_log(db, request, action="login_failed", resource="/auth/login", status_code=401, details=mask_email(email))
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled.")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    record_audit_log(db, request, action="login_success", resource="/auth/login", user=user, status_code=200)
    return TokenResponse(
        access_token=create_access_token(user.email, user.role),
        refresh_token=create_refresh_token(user.email, user.role),
        user={"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
    )


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit(_auth_rate_limit)
def refresh_token(payload: RefreshTokenRequest, request: Request, db: Session = Depends(get_db)):
    try:
        data = decode_token(payload.refresh_token)
        if data.get("type") != "refresh":
            record_audit_log(db, request, action="refresh_failed", resource="/auth/refresh", status_code=401, details="wrong token type")
            raise HTTPException(status_code=401, detail="Invalid refresh token.")
        user = db.query(User).filter(User.email == data.get("sub"), User.is_active.is_(True)).first()
        if not user:
            raise HTTPException(status_code=401, detail="User not found.")
        record_audit_log(db, request, action="refresh_success", resource="/auth/refresh", user=user, status_code=200)
        return TokenResponse(
            access_token=create_access_token(user.email, user.role),
            refresh_token=create_refresh_token(user.email, user.role),
            user={"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token.")


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "is_active": current_user.is_active,
        "last_login_at": current_user.last_login_at.isoformat() if current_user.last_login_at else None,
    }
