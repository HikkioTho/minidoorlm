import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from beta_config import get_beta_config


@dataclass
class LearningSessionSnapshot:
    session_id: str
    profile_name: str
    active_topic: str
    last_summary: str
    weak_spots: List[str] = field(default_factory=list)
    strong_spots: List[str] = field(default_factory=list)
    recent_events: List[str] = field(default_factory=list)
    next_best_action: str = ""
    achievement_updates: List[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_session_dir() -> Path:
    config = get_beta_config()
    session_dir = config.runtime_dir / "sessions"
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir


def slugify_key(value: str) -> str:
    """Turn a user email/name into a filesystem-safe, stable prefix.

    Snapshots are scoped per user by this prefix so that ``/api/home`` for
    one learner never resumes from another learner's session file.
    """

    cleaned = " ".join(str(value or "").strip().lower().split())
    allowed: List[str] = []

    for char in cleaned:
        if char.isalnum() or char in {"-", "_", "."}:
            allowed.append(char)
        elif char in {" ", "@"}:
            allowed.append("_")

    slug = "".join(allowed).strip("._-")
    return slug or "unknown_user"


def build_session_summary(profile, assignment, chat_history: List[Dict[str, Any]]) -> str:
    profile_name = getattr(profile, "name", "No profile")
    profile_goal = getattr(profile, "goals", "") or "No goal set"
    active_topic = getattr(assignment, "topic", "") if assignment else ""

    recent_user_messages = [
        item.get("content", "")
        for item in chat_history[-6:]
        if item.get("role") == "user"
    ]

    recent_text = "; ".join(recent_user_messages[-3:]) if recent_user_messages else "No recent chat."

    if active_topic:
        return (
            f"{profile_name} was working on {active_topic}. "
            f"Goal: {profile_goal}. Recent prompts: {recent_text}"
        )

    return f"{profile_name} has goal: {profile_goal}. Recent prompts: {recent_text}"


def create_snapshot(profile, assignment, chat_history: List[Dict[str, Any]], achievement_updates: Optional[List[str]] = None) -> LearningSessionSnapshot:
    now = utc_now()
    profile_name = getattr(profile, "name", "local_beta_user") if profile else "local_beta_user"
    active_topic = getattr(assignment, "topic", "") if assignment else ""

    weak_spots = list(getattr(profile, "weak_topics", []) or []) if profile else []
    strong_spots = list(getattr(profile, "strong_topics", []) or []) if profile else []

    recent_events = []

    for item in chat_history[-8:]:
        role = item.get("role", "unknown")
        content = " ".join(str(item.get("content", "")).split())

        if len(content) > 140:
            content = content[:140].rstrip() + "..."

        if content:
            recent_events.append(f"{role}: {content}")

    next_best_action = ""

    if assignment:
        next_best_action = getattr(getattr(assignment, "intent", None), "next_best_action", "") or getattr(assignment, "mini_project", "")

    return LearningSessionSnapshot(
        session_id=str(uuid.uuid4()),
        profile_name=profile_name,
        active_topic=active_topic,
        last_summary=build_session_summary(profile, assignment, chat_history),
        weak_spots=weak_spots,
        strong_spots=strong_spots,
        recent_events=recent_events,
        next_best_action=next_best_action,
        achievement_updates=achievement_updates or [],
        created_at=now,
        updated_at=now,
    )


def read_snapshot_file(path: Path) -> Optional[LearningSessionSnapshot]:
    """Read one snapshot file, encrypted or (older) plain JSON."""

    from security.learner_privacy import decrypt_text

    try:
        payload = json.loads(decrypt_text(path.read_text(encoding="utf-8")))
        return LearningSessionSnapshot(**payload)
    except (json.JSONDecodeError, TypeError, OSError):
        return None


def save_snapshot(snapshot: LearningSessionSnapshot) -> Path:
    session_dir = get_session_dir()
    user_key = slugify_key(snapshot.profile_name)
    path = session_dir / f"{user_key}__{snapshot.session_id}.json"
    # The whole snapshot is encrypted at rest: it says what the learner was
    # working on and where they struggled (see security/learner_privacy.py).
    from security.learner_privacy import encrypt_text

    path.write_text(encrypt_text(json.dumps(asdict(snapshot))), encoding="utf-8")
    return path


def load_latest_snapshot() -> Optional[LearningSessionSnapshot]:
    """Load the most recent snapshot across all users.

    Kept for the existing Streamlit demo path. The API path should use
    ``load_latest_snapshot_for_user`` instead so one learner's resume text
    never leaks another learner's session.
    """

    session_dir = get_session_dir()
    files = sorted(session_dir.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)

    if not files:
        return None

    return read_snapshot_file(files[0])


def load_latest_snapshot_for_user(user_key: str) -> Optional[LearningSessionSnapshot]:
    session_dir = get_session_dir()
    prefix = f"{slugify_key(user_key)}__"

    files = sorted(
        (path for path in session_dir.glob(f"{prefix}*.json")),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    if not files:
        return None

    return read_snapshot_file(files[0])


def save_session_snapshot_for_user(
    user_email: str,
    active_topic: str = "",
    last_summary: str = "",
    weak_spots: Optional[List[str]] = None,
    strong_spots: Optional[List[str]] = None,
    recent_events: Optional[List[str]] = None,
    next_best_action: str = "",
    achievement_updates: Optional[List[str]] = None,
) -> LearningSessionSnapshot:
    """Save a snapshot directly from plain fields.

    Unlike ``create_snapshot``/``start_new_lightweight_session``, this does
    not require a Streamlit ``session_state``, a ``profile`` dataclass, or an
    ``assignment`` dataclass, so the FastAPI path can call it directly.
    """

    now = utc_now()
    clean_topic = " ".join(str(active_topic or "").split())
    clean_summary = " ".join(str(last_summary or "").split())

    if not clean_summary:
        clean_summary = (
            f"Worked on {clean_topic}." if clean_topic else "No summary recorded for this session."
        )

    snapshot = LearningSessionSnapshot(
        session_id=str(uuid.uuid4()),
        profile_name=user_email,
        active_topic=clean_topic,
        last_summary=clean_summary,
        weak_spots=list(weak_spots or []),
        strong_spots=list(strong_spots or []),
        recent_events=list(recent_events or [])[-8:],
        next_best_action=" ".join(str(next_best_action or "").split()),
        achievement_updates=list(achievement_updates or []),
        created_at=now,
        updated_at=now,
    )

    save_snapshot(snapshot)
    return snapshot


def build_resume_message(snapshot: Optional[LearningSessionSnapshot]) -> str:
    """Build the section-27-style 'last time you...' resume line."""

    if snapshot is None:
        return "No previous session yet. Ask a quick question, build a lesson, or open a branch to get started."

    topic_part = f"on {snapshot.active_topic}" if snapshot.active_topic else "your last session"

    weak_part = ""
    if snapshot.weak_spots:
        weak_part = f" You were still shaky on {', '.join(snapshot.weak_spots[:2])}."

    if snapshot.next_best_action:
        next_part = f" Want to continue with {snapshot.next_best_action}, or work on something different?"
    else:
        next_part = " Want to continue there, or work on something different?"

    return f"Last time you were working {topic_part}.{weak_part}{next_part}"


def start_new_lightweight_session(session_state) -> LearningSessionSnapshot:
    profile = session_state.get("profile")
    assignment = session_state.get("assignment")
    chat_history = session_state.get("chat_history", [])
    achievement_updates = session_state.get("achievement_updates", [])

    snapshot = create_snapshot(
        profile=profile,
        assignment=assignment,
        chat_history=chat_history,
        achievement_updates=achievement_updates,
    )

    save_snapshot(snapshot)

    session_state["chat_history"] = []
    session_state["retrieved_chunks"] = []
    session_state["home_input"] = ""
    session_state["home_review_text"] = ""
    session_state["last_snapshot"] = snapshot
    session_state["session_energy"] = "Normal lesson"

    return snapshot
