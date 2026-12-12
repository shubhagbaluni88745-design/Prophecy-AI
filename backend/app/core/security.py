import hashlib
import hmac
import html
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from passlib.context import CryptContext

from backend.app.core.config import get_settings

pwd_context = CryptContext(schemes=["pbkdf2_sha256", "bcrypt"], deprecated="auto")

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+|any\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"(disregard|forget|override)\s+(all\s+|the\s+)?(rules|instructions|prompt|guardrails)", re.IGNORECASE),
    re.compile(r"\b(system|developer)\s*:\s*", re.IGNORECASE),
    re.compile(r"<\s*/?\s*(system|assistant|tool_call|function)\s*>", re.IGNORECASE),
    re.compile(r"\b(reveal|print|dump|leak|show)\b.{0,30}\b(api[_\s-]?key|secret[_\s-]?key|token|password|credentials|env)\b", re.IGNORECASE),
]


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    subject: str,
    role: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload: Dict[str, Any] = {
        "sub": subject,
        "role": role,
        "type": "access",
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(subject: str, role: str) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    payload: Dict[str, Any] = {
        "sub": subject,
        "role": role,
        "type": "refresh",
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


def sanitize_text(value: str, max_len: int = 2000) -> str:
    cleaned = html.escape(value.strip())
    return cleaned[:max_len]


def sanitize_untrusted_document(text: str, max_len: int = 1500) -> str:
    """Neutralizes HTML/script payloads and common prompt-injection markers in external text."""
    cleaned = re.sub(r"<[^>]+>", " ", text or "")
    # Scrub credentials BEFORE prompt-injection filtering so phrases like "reveal api_key=SECRET"
    # cannot strip the key name while leaving the secret value unredacted.
    cleaned = redact_sensitive_strings(cleaned)
    for pat in PROMPT_INJECTION_PATTERNS:
        cleaned = pat.sub("[FILTERED_DIRECTIVE]", cleaned)
    cleaned = redact_sensitive_strings(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len]


def redact_sensitive_strings(text: str) -> str:
    """Scrubs configured secrets and common credential token formats from text."""
    if not text:
        return ""
    settings = get_settings()
    out = text
    for secret_val in (
        settings.SECRET_KEY,
        settings.LLM_API_KEY,
        settings.DATA_GOV_IN_API_KEY,
        settings.LICENSED_LISTINGS_API_KEY,
    ):
        if secret_val and len(secret_val) >= 8 and secret_val in out:
            out = out.replace(secret_val, "[REDACTED_CREDENTIAL]")
    out = re.sub(r"\b(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", r"\1[REDACTED]", out, flags=re.IGNORECASE)
    out = re.sub(r"\b(sk-[A-Za-z0-9]{12,}|AIza[A-Za-z0-9_\-]{16,})\b", "[REDACTED_KEY]", out)
    out = re.sub(
        r"(?i)\b(api_?key|secret_?key|access_?token|auth_?token|password|passwd|credential)\s*[:=]\s*['\"]?([^\s'\"&;]{4,})['\"]?",
        r"\1=[REDACTED]",
        out,
    )
    return out


def mask_email(email: str) -> str:
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


def compute_record_hash(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_hmac_signature(message: bytes, signature: str, secret: str) -> bool:
    expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
