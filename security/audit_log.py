import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from beta_config import get_beta_config


HONEST_FIX_STATUSES = {
    "planned",
    "scaffolded",
    "applied",
    "verified",
    "failed",
    "skipped",
    "blocked",
}

SENSITIVE_KEY_PARTS = {
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "password",
    "private_note",
    "raw_note",
    "secret",
    "token",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_audit_log_path() -> Path:
    log_dir = get_beta_config().runtime_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / "security_audit.jsonl"


def _is_sensitive_key(key: Any) -> bool:
    normalized = str(key or "").strip().lower()
    return any(part in normalized for part in SENSITIVE_KEY_PARTS)


def _sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned = {}

        for key, item in value.items():
            cleaned[str(key)] = "[redacted]" if _is_sensitive_key(key) else _sanitize(item)

        return cleaned

    if isinstance(value, list):
        return [_sanitize(item) for item in value]

    if isinstance(value, tuple):
        return [_sanitize(item) for item in value]

    return value


def write_audit_event(event_type, actor, status, message, metadata=None) -> Path:
    path = get_audit_log_path()
    event = {
        "timestamp": utc_now(),
        "event_type": str(event_type or "unknown_event"),
        "actor": str(actor or "unknown_actor"),
        "status": str(status or "unknown"),
        "message": str(message or ""),
        "metadata": _sanitize(metadata or {}),
    }
    # Emails never reach the log: each becomes its pseudonymous learner id.
    from security.learner_privacy import scrub_emails

    event = scrub_emails(event)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, sort_keys=True) + "\n")
    return path


def log_profile_access(actor, owner, allowed) -> Path:
    status = "allowed" if allowed else "denied"
    return write_audit_event(
        event_type="profile_access",
        actor=actor,
        status=status,
        message=f"Profile access {status}.",
        metadata={"owner": owner},
    )


def log_admin_access(actor, page, allowed) -> Path:
    status = "allowed" if allowed else "denied"
    return write_audit_event(
        event_type="admin_access",
        actor=actor,
        status=status,
        message=f"Admin page access {status}.",
        metadata={"page": page},
    )


def log_fix_event(change_id, title, status, files_touched, problem, fix, verification, follow_up) -> Path:
    clean_status = str(status or "").strip().lower()

    if clean_status not in HONEST_FIX_STATUSES:
        raise ValueError(f"Unsupported fix status: {status}")

    return write_audit_event(
        event_type="fix_event",
        actor="system",
        status=clean_status,
        message=str(title or change_id or "Fix event"),
        metadata={
            "change_id": change_id,
            "title": title,
            "files_touched": files_touched or [],
            "problem": problem,
            "fix": fix,
            "verification": verification,
            "follow_up": follow_up,
        },
    )
