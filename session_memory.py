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


def save_snapshot(snapshot: LearningSessionSnapshot) -> Path:
    session_dir = get_session_dir()
    path = session_dir / f"{snapshot.session_id}.json"
    path.write_text(json.dumps(asdict(snapshot), indent=2), encoding="utf-8")
    return path


def load_latest_snapshot() -> Optional[LearningSessionSnapshot]:
    session_dir = get_session_dir()
    files = sorted(session_dir.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)

    if not files:
        return None

    payload = json.loads(files[0].read_text(encoding="utf-8"))
    return LearningSessionSnapshot(**payload)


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
