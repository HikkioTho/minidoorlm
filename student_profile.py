import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from beta_config import get_beta_config


@dataclass
class StudentProfile:
    name: str
    level: str
    goals: str
    analogy_preferences: str
    owner_email: str = ""
    weak_topics: List[str] = field(default_factory=list)
    strong_topics: List[str] = field(default_factory=list)
    current_streak: int = 0
    last_review_date: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def get_profile_dir() -> Path:
    return get_beta_config().profile_dir


def clean_topic_list(raw_value: str) -> List[str]:
    if not raw_value:
        return []

    pieces = raw_value.replace("\n", ",").split(",")
    cleaned = []

    for piece in pieces:
        topic = piece.strip()

        if topic:
            cleaned.append(topic)

    return cleaned


def legacy_profile_file_path(name: str) -> Path:
    """Where profiles were saved before encryption (readable name in the
    file name). Only read, so older profiles still open; never written."""

    safe_name = "".join(
        char.lower() if char.isalnum() else "_"
        for char in name.strip()
    ).strip("_")

    return get_profile_dir() / f"{safe_name or 'student'}.json"


def profile_file_path(name: str) -> Path:
    """Profile files are named by a keyed hash of the profile name, so the
    folder listing doesn't reveal who has a profile, and their contents
    (goals, weak topics, owner email) are encrypted at rest."""

    from security.learner_privacy import learner_id

    profile_dir = get_profile_dir()
    profile_dir.mkdir(parents=True, exist_ok=True)

    return profile_dir / f"{learner_id('profile:' + name.strip().lower())}.json"


def _read_profile_payload(path: Path) -> dict:
    from security.learner_privacy import decrypt_text

    return json.loads(decrypt_text(path.read_text(encoding="utf-8")))


def save_profile(profile: StudentProfile) -> Path:
    profile.updated_at = datetime.now(timezone.utc).isoformat()

    from security.learner_privacy import encrypt_text

    path = profile_file_path(profile.name)
    path.write_text(encrypt_text(json.dumps(asdict(profile))), encoding="utf-8")

    # Saving re-encrypts a profile that still sits in the old plain file.
    legacy_path = legacy_profile_file_path(profile.name)
    if legacy_path.exists() and legacy_path != path:
        legacy_path.unlink()

    return path


def load_profile(name: str) -> StudentProfile:
    path = profile_file_path(name)

    if not path.exists():
        path = legacy_profile_file_path(name)

    if not path.exists():
        raise FileNotFoundError("Profile not found.")

    return StudentProfile(**_read_profile_payload(path))


def list_profiles() -> List[str]:
    profile_dir = get_profile_dir()
    profile_dir.mkdir(parents=True, exist_ok=True)

    names = []

    for path in profile_dir.glob("*.json"):
        try:
            payload = _read_profile_payload(path)
            names.append(payload.get("name", path.stem))
        except json.JSONDecodeError:
            continue

    return sorted(names)


def build_profile(
    name: str,
    level: str,
    goals: str,
    analogy_preferences: str,
    weak_topics_raw: str,
    strong_topics_raw: str,
    current_streak: int = 0,
    last_review_date: Optional[str] = None,
    owner_email: str = "",
) -> StudentProfile:
    return StudentProfile(
        name=name.strip(),
        level=level.strip(),
        goals=goals.strip(),
        analogy_preferences=analogy_preferences.strip(),
        owner_email=owner_email.strip(),
        weak_topics=clean_topic_list(weak_topics_raw),
        strong_topics=clean_topic_list(strong_topics_raw),
        current_streak=max(0, int(current_streak)),
        last_review_date=last_review_date,
    )