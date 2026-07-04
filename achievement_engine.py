import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from beta_config import get_beta_config


@dataclass
class Achievement:
    id: str
    title: str
    description: str
    category: str
    unlocked: bool = False
    progress: int = 0
    target: int = 1
    unlocked_at: str = ""


DEFAULT_ACHIEVEMENTS: List[Achievement] = [
    Achievement(
        id="first_door_opened",
        title="First Door Opened",
        description="Build your first OpenDoor lesson.",
        category="doors",
        target=1,
    ),
    Achievement(
        id="profile_created",
        title="Name on the Door",
        description="Create or load a learner profile.",
        category="profile",
        target=1,
    ),
    Achievement(
        id="first_quick_answer",
        title="Spark",
        description="Ask your first quick question.",
        category="chat",
        target=1,
    ),
    Achievement(
        id="feynman_started",
        title="Say It Plain",
        description="Submit a Feynman-style explanation or homework response.",
        category="homework",
        target=1,
    ),
    Achievement(
        id="weak_spot_named",
        title="Marked the Weak Spot",
        description="Add at least one weak topic to your profile.",
        category="profile",
        target=1,
    ),
    Achievement(
        id="project_seed_seen",
        title="Builder Path",
        description="Open a lesson that includes a mini project or practice path.",
        category="projects",
        target=1,
    ),
    Achievement(
        id="new_session_started",
        title="Fresh Torch",
        description="Start a new lightweight session while keeping learning memory.",
        category="sessions",
        target=1,
    ),
    Achievement(
        id="five_questions_asked",
        title="Five Sparks",
        description="Ask five quick questions.",
        category="chat",
        target=5,
    ),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_achievement_path(profile_name: str = "local_beta_user") -> Path:
    config = get_beta_config()
    achievement_dir = config.runtime_dir / "achievements"
    achievement_dir.mkdir(parents=True, exist_ok=True)

    safe_name = "".join(char for char in profile_name if char.isalnum() or char in {"_", "-"}).strip() or "local_beta_user"
    return achievement_dir / f"{safe_name}.json"


def achievement_to_dict(item: Achievement) -> Dict:
    return asdict(item)


def achievement_from_dict(payload: Dict) -> Achievement:
    return Achievement(**payload)


def default_achievement_map() -> Dict[str, Achievement]:
    return {item.id: item for item in DEFAULT_ACHIEVEMENTS}


def load_achievements(profile_name: str = "local_beta_user") -> Dict[str, Achievement]:
    path = get_achievement_path(profile_name)
    base = default_achievement_map()

    if not path.exists():
        return base

    payload = json.loads(path.read_text(encoding="utf-8"))

    for item in payload.get("achievements", []):
        achievement = achievement_from_dict(item)

        if achievement.id in base:
            base[achievement.id] = achievement

    return base


def save_achievements(achievements: Dict[str, Achievement], profile_name: str = "local_beta_user") -> None:
    path = get_achievement_path(profile_name)
    payload = {
        "profile_name": profile_name,
        "achievements": [achievement_to_dict(item) for item in achievements.values()],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def increment_achievement(
    achievement_id: str,
    amount: int = 1,
    profile_name: str = "local_beta_user",
) -> Achievement:
    achievements = load_achievements(profile_name)
    achievement = achievements.get(achievement_id)

    if not achievement:
        achievement = Achievement(
            id=achievement_id,
            title=achievement_id.replace("_", " ").title(),
            description="Custom achievement.",
            category="custom",
            target=1,
        )
        achievements[achievement_id] = achievement

    was_unlocked = achievement.unlocked

    if not achievement.unlocked:
        achievement.progress = min(achievement.target, achievement.progress + amount)

        if achievement.progress >= achievement.target:
            achievement.unlocked = True
            achievement.unlocked_at = utc_now()

    save_achievements(achievements, profile_name)

    if was_unlocked:
        achievement.metadata_already_unlocked = True

    return achievement


def evaluate_basic_achievements(event_type: str, profile=None, assignment=None) -> List[Achievement]:
    profile_name = getattr(profile, "name", "local_beta_user") if profile else "local_beta_user"
    updates: List[Achievement] = []

    if event_type == "profile_saved":
        updates.append(increment_achievement("profile_created", profile_name=profile_name))

        weak_topics = getattr(profile, "weak_topics", []) or []

        if weak_topics:
            updates.append(increment_achievement("weak_spot_named", profile_name=profile_name))

    if event_type == "quick_answer":
        updates.append(increment_achievement("first_quick_answer", profile_name=profile_name))
        updates.append(increment_achievement("five_questions_asked", profile_name=profile_name))

    if event_type == "lesson_built":
        updates.append(increment_achievement("first_door_opened", profile_name=profile_name))

        if getattr(assignment, "mini_project", ""):
            updates.append(increment_achievement("project_seed_seen", profile_name=profile_name))

    if event_type == "homework_reviewed":
        updates.append(increment_achievement("feynman_started", profile_name=profile_name))

    if event_type == "new_session_started":
        updates.append(increment_achievement("new_session_started", profile_name=profile_name))

    return updates
