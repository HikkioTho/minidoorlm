"""Achievements earned from what a learner has actually done.

Privacy: OpenDoor keeps only *counts* here (how many questions, lessons,
reviews and saved sessions), never what was asked. Counts are kept only for
learners who turned on "Remember my progress", are keyed by the
pseudonymous learner id, and are included in export, erase and retention
purges like the rest of their learning data (security/learner_privacy.py).

Achievements that depend on growth (bloom, mastery) read the existing
growth engine state; nothing extra is stored for them.
"""

from __future__ import annotations

import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import growth_engine

DEFAULT_DB_PATH = growth_engine.DEFAULT_DB_PATH

ACTIVITY_KINDS = ("question", "lesson", "homework_review", "session_saved")

CREATE_SQL = """
CREATE TABLE IF NOT EXISTS activity_counts (
    user_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    first_at TEXT NOT NULL,
    last_at TEXT NOT NULL,
    PRIMARY KEY (user_id, kind)
);
"""


@dataclass(frozen=True)
class AchievementDefinition:
    achievement_id: str
    title: str
    description: str
    icon: str
    kind: Optional[str] = None  # activity kind it counts, or None for growth-based
    target: int = 1


DEFINITIONS: List[AchievementDefinition] = [
    AchievementDefinition("spark", "Spark", "Ask your first question.", "sparkles", "question", 1),
    AchievementDefinition("first_door", "First Door Opened", "Build your first lesson.", "trophy", "lesson", 1),
    AchievementDefinition("show_your_work", "Show Your Work", "Get your first homework review.", "pencil", "homework_review", 1),
    AchievementDefinition(
        "fresh_torch", "Fresh Torch", "Finish a session so OpenDoor can pick up where you left off.", "route", "session_saved", 1
    ),
    AchievementDefinition("curious_mind", "Curious Mind", "Ask 10 questions.", "sparkles", "question", 10),
    AchievementDefinition("first_bloom", "First Bloom", "Grow a concept to flower through homework reviews.", "flower"),
    AchievementDefinition("deep_roots", "Deep Roots", "Master a concept: steady, correct, applied answers.", "tree"),
]


@dataclass
class Achievement:
    achievement_id: str
    title: str
    description: str
    icon: str
    unlocked: bool
    progress: int
    target: int


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute(CREATE_SQL)
    return connection


def record_activity(user_id: str, kind: str, db_path: Path = DEFAULT_DB_PATH) -> None:
    """Add one to a learner's count for ``kind``. Callers must only call this
    for learners who turned on progress saving."""

    if kind not in ACTIVITY_KINDS:
        raise ValueError(f"Unknown activity kind: {kind}")

    now = _now()
    with connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO activity_counts (user_id, kind, count, first_at, last_at)
            VALUES (?, ?, 1, ?, ?)
            ON CONFLICT(user_id, kind) DO UPDATE SET count = count + 1, last_at = excluded.last_at;
            """,
            (user_id, kind, now, now),
        )
        connection.commit()


def activity_counts(user_id: str, db_path: Path = DEFAULT_DB_PATH) -> Dict[str, int]:
    counts = {kind: 0 for kind in ACTIVITY_KINDS}
    with connect(db_path) as connection:
        for row in connection.execute("SELECT kind, count FROM activity_counts WHERE user_id = ?;", (user_id,)):
            counts[row["kind"]] = int(row["count"])
    return counts


def list_achievements(user_id: Optional[str], db_path: Path = DEFAULT_DB_PATH) -> List[Dict]:
    """Every achievement with its real state. ``user_id`` None (progress
    saving off) means everything is shown locked at zero."""

    counts = activity_counts(user_id, db_path) if user_id else {kind: 0 for kind in ACTIVITY_KINDS}
    states = growth_engine.list_growth_state(user_id, db_path) if user_id else []

    bloomed = sum(1 for state in states if state.stage in {growth_engine.GrowthStage.FLOWER, growth_engine.GrowthStage.FRUIT})
    mastered = sum(1 for state in states if state.mastery_score >= 0.85 and state.retention_score >= 0.5)

    results = []
    for definition in DEFINITIONS:
        if definition.kind:
            progress = counts[definition.kind]
        elif definition.achievement_id == "first_bloom":
            progress = bloomed
        else:
            progress = mastered

        results.append(
            asdict(
                Achievement(
                    achievement_id=definition.achievement_id,
                    title=definition.title,
                    description=definition.description,
                    icon=definition.icon,
                    unlocked=progress >= definition.target,
                    progress=min(progress, definition.target),
                    target=definition.target,
                )
            )
        )

    return results
