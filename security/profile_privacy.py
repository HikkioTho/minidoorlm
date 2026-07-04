from dataclasses import asdict, is_dataclass
from typing import Any

from .access_control import can_view_profile, normalize_email


PUBLIC_ALLOWED_FIELDS = {
    "name",
    "level",
    "current_streak",
    "created_at",
    "updated_at",
}

PRIVATE_FIELDS = {
    "goals",
    "weak_topics",
    "strong_topics",
    "analogy_preferences",
    "raw_notes",
    "notes",
    "file_paths",
    "uploaded_source_names",
    "uploaded_sources",
    "source_paths",
}


def _to_dict(profile: Any) -> dict:
    if profile is None:
        return {}

    if isinstance(profile, dict):
        return dict(profile)

    if is_dataclass(profile):
        return asdict(profile)

    return {
        key: value
        for key, value in vars(profile).items()
        if not key.startswith("_")
    }


def get_profile_owner_email(profile: Any) -> str:
    payload = _to_dict(profile)
    owner = (
        payload.get("owner_email")
        or payload.get("profile_owner_email")
        or payload.get("user_email")
        or payload.get("email")
        or ""
    )
    return normalize_email(owner)


def redact_profile_for_public(profile) -> dict:
    payload = _to_dict(profile)
    redacted = {}

    for key, value in payload.items():
        if key in PUBLIC_ALLOWED_FIELDS:
            redacted[key] = value
        elif key in PRIVATE_FIELDS or "path" in key.lower() or "note" in key.lower():
            redacted[key] = "[private]"

    redacted.setdefault("visibility", "redacted_public_shell")
    return redacted


def profile_to_owner_view(profile) -> dict:
    payload = _to_dict(profile)
    payload.pop("file_paths", None)
    payload.pop("source_paths", None)
    return payload


def profile_to_admin_view(profile) -> dict:
    payload = _to_dict(profile)
    payload["visibility"] = "admin_full_view"
    return payload


def can_render_profile(profile, requesting_email) -> bool:
    owner = get_profile_owner_email(profile)
    return can_view_profile(requesting_email, owner)
