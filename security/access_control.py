import os


def normalize_email(value) -> str:
    return str(value or "").strip().lower()


def _env_enabled(name: str) -> bool:
    return normalize_email(os.getenv(name)) in {"1", "true", "yes", "y", "on"}


def get_admin_emails() -> set[str]:
    raw_value = os.getenv("OPENDOOR_ADMIN_EMAILS", "")
    pieces = raw_value.replace(";", ",").replace("\n", ",").split(",")
    return {normalize_email(piece) for piece in pieces if normalize_email(piece)}


def is_admin_user(user_email) -> bool:
    email = normalize_email(user_email)

    if not email:
        return False

    if _env_enabled("OPENDOOR_LOCAL_ADMIN"):
        return True

    return email in get_admin_emails()


def can_view_profile(requesting_email, profile_owner_email) -> bool:
    requester = normalize_email(requesting_email)
    owner = normalize_email(profile_owner_email)

    if not requester or not owner:
        return is_admin_user(requester)

    return requester == owner or is_admin_user(requester)


def can_view_admin_page(requesting_email) -> bool:
    return is_admin_user(requesting_email)


def can_view_debug_panel(requesting_email) -> bool:
    return is_admin_user(requesting_email)


def can_manage_upload(requesting_email, upload_owner_email) -> bool:
    requester = normalize_email(requesting_email)
    owner = normalize_email(upload_owner_email)

    if not requester or not owner:
        return is_admin_user(requester)

    return requester == owner or is_admin_user(requester)


def require_admin_or_raise(user_email) -> None:
    if not is_admin_user(user_email):
        raise PermissionError("Admin access required.")


def require_profile_access_or_raise(requesting_email, owner_email) -> None:
    if not can_view_profile(requesting_email, owner_email):
        raise PermissionError("Profile access denied.")
