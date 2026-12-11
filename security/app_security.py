from __future__ import annotations

import os
import re
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any, Deque, Dict, Iterable, Mapping, Optional

from fastapi import HTTPException, Request
from starlette.responses import Response


LOCAL_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


@dataclass(frozen=True)
class ApiSecurityConfig:
    allowed_origins: tuple[str, ...]
    api_key: str
    require_api_key: bool
    rate_limit_per_minute: int
    max_request_bytes: int
    max_text_chars: int
    max_history_items: int
    max_metadata_items: int


def _split_csv(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()

    return tuple(item.strip() for item in value.split(",") if item.strip())


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)

    if value is None:
        return default

    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)

    if value is None:
        return default

    try:
        return int(value)
    except ValueError:
        return default


def get_api_security_config() -> ApiSecurityConfig:
    configured_origins = _split_csv(os.getenv("OPENDOOR_ALLOWED_ORIGINS"))
    allowed_origins = configured_origins or LOCAL_ORIGINS
    api_key = os.getenv("OPENDOOR_API_KEY", "").strip()

    return ApiSecurityConfig(
        allowed_origins=allowed_origins,
        api_key=api_key,
        require_api_key=_env_bool("OPENDOOR_REQUIRE_API_KEY", default=False),
        rate_limit_per_minute=max(1, _env_int("OPENDOOR_RATE_LIMIT_PER_MINUTE", 60)),
        max_request_bytes=max(1024, _env_int("OPENDOOR_MAX_REQUEST_BYTES", 250_000)),
        max_text_chars=max(100, _env_int("OPENDOOR_MAX_API_TEXT_CHARS", 7_000)),
        max_history_items=max(0, _env_int("OPENDOOR_MAX_HISTORY_ITEMS", 20)),
        max_metadata_items=max(0, _env_int("OPENDOOR_MAX_METADATA_ITEMS", 30)),
    )


class InMemoryRateLimiter:
    def __init__(self) -> None:
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket = self._hits[key]

        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        if len(bucket) >= limit:
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Wait a moment and try again.",
            )

        bucket.append(now)


rate_limiter = InMemoryRateLimiter()


def client_key(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for", "")
    first_forwarded = forwarded_for.split(",", 1)[0].strip()
    host = first_forwarded or (request.client.host if request.client else "unknown")
    return f"{host}:{request.url.path}"


def apply_security_headers(response: Response) -> None:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-site")
    response.headers.setdefault("Cache-Control", "no-store")
    # HSTS only matters once this is actually served over HTTPS (Render/
    # production). It's harmless locally over HTTP since browsers ignore
    # Strict-Transport-Security on non-HTTPS responses.
    response.headers.setdefault(
        "Strict-Transport-Security", "max-age=63072000; includeSubDomains"
    )


def enforce_content_length(request: Request, config: ApiSecurityConfig) -> None:
    raw_length = request.headers.get("content-length")

    if not raw_length:
        return

    try:
        content_length = int(raw_length)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid Content-Length header.")

    if content_length > config.max_request_bytes:
        raise HTTPException(status_code=413, detail="Request body is too large.")


def enforce_api_key(request: Request, config: ApiSecurityConfig) -> None:
    if not config.require_api_key:
        return

    if request.method.upper() == "OPTIONS":
        return

    if request.url.path in {"/api/health"}:
        return

    if not config.api_key:
        raise HTTPException(
            status_code=503,
            detail="API key enforcement is enabled but OPENDOOR_API_KEY is not configured.",
        )

    provided = request.headers.get("x-opendoor-api-key", "").strip()

    if not secrets.compare_digest(provided, config.api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")


def enforce_rate_limit(request: Request, config: ApiSecurityConfig) -> None:
    if request.method.upper() == "OPTIONS":
        return

    rate_limiter.check(client_key(request), limit=config.rate_limit_per_minute)


EMAIL_PATTERN = re.compile(r"^[^@\s]{1,128}@[^@\s]{1,190}$")


def normalize_user_email(value: Optional[str]) -> str:
    cleaned = " ".join(str(value or "local_beta_user@example.local").strip().split()).lower()

    if not cleaned:
        return "local_beta_user@example.local"

    if len(cleaned) > 254 or any(ord(char) < 32 for char in cleaned):
        raise HTTPException(status_code=400, detail="Invalid user email.")

    if "@" in cleaned and not EMAIL_PATTERN.match(cleaned):
        raise HTTPException(status_code=400, detail="Invalid user email.")

    return cleaned


def validate_text_field(
    name: str,
    value: Any,
    *,
    max_chars: int,
    required: bool = True,
) -> str:
    text = str(value or "").strip()

    if required and not text:
        raise HTTPException(status_code=400, detail=f"{name} is required.")

    if len(text) > max_chars:
        raise HTTPException(
            status_code=413,
            detail=f"{name} is too long. Limit it to {max_chars} characters.",
        )

    if any(ord(char) < 9 for char in text):
        raise HTTPException(status_code=400, detail=f"{name} contains unsupported control characters.")

    return text


def trim_history(history: Iterable[Mapping[str, Any]], *, max_items: int, max_chars: int) -> list[dict[str, str]]:
    cleaned_history: list[dict[str, str]] = []

    for item in list(history or [])[-max_items:]:
        role = validate_text_field("history role", item.get("role", ""), max_chars=32, required=False)
        content = validate_text_field("history content", item.get("content", ""), max_chars=max_chars, required=False)

        if role and content:
            cleaned_history.append({"role": role, "content": content})

    return cleaned_history


def validate_metadata(metadata: Mapping[str, Any], *, max_items: int, max_value_chars: int) -> dict[str, Any]:
    clean: dict[str, Any] = {}

    for index, (key, value) in enumerate((metadata or {}).items()):
        if index >= max_items:
            break

        clean_key = validate_text_field("metadata key", key, max_chars=80, required=False)
        if not clean_key:
            continue

        if isinstance(value, (str, int, float, bool)) or value is None:
            clean[clean_key] = validate_text_field(
                f"metadata {clean_key}",
                "" if value is None else value,
                max_chars=max_value_chars,
                required=False,
            )
        else:
            clean[clean_key] = validate_text_field(
                f"metadata {clean_key}",
                repr(value),
                max_chars=max_value_chars,
                required=False,
            )

    return clean
