from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from retention_engine import RetentionEngine

# Reuses the same SQLite file learning_object_store.py already writes to,
# per handoff section 11 ("use the existing learning SQLite database where
# possible, avoid creating disconnected duplicate databases").
DEFAULT_DB_PATH = Path("runtime/learning/opendoor_learning.sqlite3")


class GrowthStage(str, Enum):
    SEED = "seed"
    SPROUT = "sprout"
    LEAF = "leaf"
    BUD = "bud"
    FLOWER = "flower"
    FRUIT = "fruit"
    DORMANT = "dormant"


@dataclass(slots=True)
class ConceptState:
    user_id: str
    concept_id: str
    concept_name: str
    domain: str
    mastery_score: float
    retention_score: float
    application_score: float
    successful_recalls: int
    review_count: int
    stage: GrowthStage
    next_review_at: Optional[str]
    last_activity_at: Optional[str]
    confidence_score: Optional[float] = None


CREATE_GROWTH_CONCEPTS_SQL = """
CREATE TABLE IF NOT EXISTS growth_concepts (
    user_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    concept_name TEXT NOT NULL,
    domain TEXT NOT NULL,

    mastery_score REAL NOT NULL DEFAULT 0,
    retention_score REAL NOT NULL DEFAULT 0,
    application_score REAL NOT NULL DEFAULT 0,
    successful_recalls INTEGER NOT NULL DEFAULT 0,
    review_count INTEGER NOT NULL DEFAULT 0,
    stage TEXT NOT NULL DEFAULT 'seed',

    easiness_factor REAL NOT NULL DEFAULT 2.5,
    repetitions INTEGER NOT NULL DEFAULT 0,
    interval_days INTEGER NOT NULL DEFAULT 0,
    next_review_at TEXT,
    last_activity_at TEXT,

    -- Learner self-rated confidence (0-1), separate from measured mastery.
    -- See learner_model.py for why competence and confidence are tracked
    -- as two different axes rather than collapsed into one score.
    confidence_score REAL,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (user_id, concept_id)
);
"""

# Columns added after the table's first release. ensure_schema() adds any
# that are missing from an existing database file rather than assuming a
# fresh CREATE TABLE always ran (a learner's local sqlite file may predate
# a column). Safe to re-run: ALTER TABLE ... ADD COLUMN is skipped once the
# column already exists.
_MIGRATION_COLUMNS = [
    ("confidence_score", "REAL"),
]

CREATE_GROWTH_EVENTS_SQL = """
CREATE TABLE IF NOT EXISTS growth_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    evidence_type TEXT NOT NULL,
    correct INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

CREATE_GROWTH_INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_growth_user ON growth_concepts(user_id);",
    "CREATE INDEX IF NOT EXISTS idx_growth_domain ON growth_concepts(user_id, domain);",
    "CREATE INDEX IF NOT EXISTS idx_growth_events_user ON growth_events(user_id, concept_id);",
]


MASTERY_DELTA_SOLID = 0.15
MASTERY_DELTA_PARTIAL = 0.05
MASTERY_DELTA_MISS = -0.10

# A review gap this long (in days) counts as fully retained. SM-2 gaps grow
# 1 -> 6 -> ~15 -> ~38 days with steady correct answers, so retention rises
# 0.05 -> 0.29 -> 0.71 -> 1.0 instead of falling as the learner improves.
RETENTION_FULL_INTERVAL_DAYS = 21


def retention_from_interval(interval_days: int, recalled: bool) -> float:
    """Retention strength from the SM-2 review gap: a longer gap the learner
    has earned means stronger memory. A miss resets it to zero."""

    if not recalled:
        return 0.0
    return round(max(0.0, min(1.0, interval_days / RETENTION_FULL_INTERVAL_DAYS)), 3)


def _clamp_quality(value: int) -> int:
    return max(0, min(5, int(value)))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def _add_missing_columns(connection: sqlite3.Connection, table: str, columns: list) -> None:
    existing = {row["name"] for row in connection.execute(f"PRAGMA table_info({table});")}

    for column_name, column_type in columns:
        if column_name not in existing:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {column_name} {column_type};")


def ensure_schema(db_path: Path = DEFAULT_DB_PATH) -> None:
    with connect(db_path) as connection:
        connection.execute(CREATE_GROWTH_CONCEPTS_SQL)
        connection.execute(CREATE_GROWTH_EVENTS_SQL)
        _add_missing_columns(connection, "growth_concepts", _MIGRATION_COLUMNS)

        for statement in CREATE_GROWTH_INDEX_SQL:
            connection.execute(statement)

        connection.commit()


def compute_stage(mastery_score: float, application_score: float, is_due_for_review: bool) -> GrowthStage:
    """Map scores to a growth stage. This is a simple, explainable rule set,
    not a model — deliberately, so "why did my tree change" stays answerable.
    """

    if is_due_for_review and mastery_score >= 0.35:
        return GrowthStage.DORMANT

    if application_score >= 0.6:
        return GrowthStage.FRUIT

    if mastery_score >= 0.85:
        return GrowthStage.FLOWER

    if mastery_score >= 0.6:
        return GrowthStage.BUD

    if mastery_score >= 0.35:
        return GrowthStage.LEAF

    if mastery_score >= 0.12:
        return GrowthStage.SPROUT

    return GrowthStage.SEED


def _row_to_state(row: sqlite3.Row) -> ConceptState:
    row_keys = row.keys()
    return ConceptState(
        user_id=row["user_id"],
        concept_id=row["concept_id"],
        concept_name=row["concept_name"],
        domain=row["domain"],
        mastery_score=row["mastery_score"],
        retention_score=row["retention_score"],
        application_score=row["application_score"],
        successful_recalls=row["successful_recalls"],
        review_count=row["review_count"],
        stage=GrowthStage(row["stage"]),
        next_review_at=row["next_review_at"],
        last_activity_at=row["last_activity_at"],
        confidence_score=row["confidence_score"] if "confidence_score" in row_keys else None,
    )


def get_concept_state(user_id: str, concept_id: str, db_path: Path = DEFAULT_DB_PATH) -> Optional[ConceptState]:
    ensure_schema(db_path)

    with connect(db_path) as connection:
        row = connection.execute(
            "SELECT * FROM growth_concepts WHERE user_id = ? AND concept_id = ?;",
            (user_id, concept_id),
        ).fetchone()

    return _row_to_state(row) if row else None


def list_growth_state(user_id: str, db_path: Path = DEFAULT_DB_PATH) -> List[ConceptState]:
    ensure_schema(db_path)

    with connect(db_path) as connection:
        rows = connection.execute(
            "SELECT * FROM growth_concepts WHERE user_id = ? ORDER BY domain, concept_name;",
            (user_id,),
        ).fetchall()

    return [_row_to_state(row) for row in rows]


def record_evidence(
    user_id: str,
    concept_id: str,
    concept_name: str,
    domain: str,
    correct: bool,
    application: bool = False,
    evidence_type: str = "response",
    note: str = "",
    confidence: Optional[float] = None,
    quality: Optional[int] = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> ConceptState:
    """Record one piece of real learning evidence and update growth state.

    ``quality`` (SM-2 scale 0-5) overrides ``correct`` when given: 4-5 is a
    solid answer, 3 is partial credit (small mastery gain, not counted as a
    successful recall), 0-2 is a miss.

    This is deliberately the ONLY way growth state changes. There is no
    manual XP grant anywhere in OpenDoor — handoff section 10 is explicit
    that progress must be tied to real evidence, not fake XP.
    """

    ensure_schema(db_path)
    clean_user_id = str(user_id or "").strip() or "unknown_user"
    clean_concept_id = str(concept_id or "").strip() or "unknown_concept"

    with connect(db_path) as connection:
        existing = connection.execute(
            "SELECT * FROM growth_concepts WHERE user_id = ? AND concept_id = ?;",
            (clean_user_id, clean_concept_id),
        ).fetchone()

        if existing:
            mastery = existing["mastery_score"]
            application_score = existing["application_score"]
            successful_recalls = existing["successful_recalls"]
            review_count = existing["review_count"]
            existing_keys = existing.keys()
            confidence_score = existing["confidence_score"] if "confidence_score" in existing_keys else None
            retention_state = {
                "easiness_factor": existing["easiness_factor"],
                "repetitions": existing["repetitions"],
                "interval_days": existing["interval_days"],
            }
        else:
            mastery = 0.0
            application_score = 0.0
            successful_recalls = 0
            review_count = 0
            confidence_score = None
            retention_state = {"easiness_factor": 2.5, "repetitions": 0, "interval_days": 0}

        # Confidence is a learner self-rating (0-1), not a measured score --
        # only overwrite it when this call actually carries a fresh rating,
        # otherwise keep whatever was last recorded (principle 12: track
        # competence and confidence as two separate axes).
        if confidence is not None:
            confidence_score = max(0.0, min(1.0, float(confidence)))

        # Quality on the SM-2 0-5 scale. Callers that grade the response
        # (homework review) pass it directly, so partial answers (3) are
        # not counted the same as solid ones (4+). Callers with only a
        # right/wrong signal get it mapped conservatively.
        quality_score = _clamp_quality(quality) if quality is not None else (4 if correct else 1)
        solid = quality_score >= 4
        partial = quality_score == 3
        retention_result = RetentionEngine.calculate_next_review(retention_state, quality_score)

        mastery_delta = MASTERY_DELTA_SOLID if solid else MASTERY_DELTA_PARTIAL if partial else MASTERY_DELTA_MISS
        mastery = max(0.0, min(1.0, mastery + mastery_delta))
        retention_score = retention_from_interval(retention_result["interval_days"], recalled=quality_score >= 3)

        if application:
            application_score = max(0.0, min(1.0, application_score + (0.25 if solid else 0.0)))

        if solid:
            successful_recalls += 1

        review_count += 1
        now = utc_now()
        next_review_at = retention_result["next_review_due"]
        is_due = next_review_at <= now
        stage = compute_stage(mastery, application_score, is_due_for_review=is_due and review_count > 1)

        connection.execute(
            """
            INSERT INTO growth_concepts (
                user_id, concept_id, concept_name, domain,
                mastery_score, retention_score, application_score,
                successful_recalls, review_count, stage,
                easiness_factor, repetitions, interval_days,
                next_review_at, last_activity_at, confidence_score, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, concept_id) DO UPDATE SET
                concept_name=excluded.concept_name,
                domain=excluded.domain,
                mastery_score=excluded.mastery_score,
                retention_score=excluded.retention_score,
                application_score=excluded.application_score,
                successful_recalls=excluded.successful_recalls,
                review_count=excluded.review_count,
                stage=excluded.stage,
                easiness_factor=excluded.easiness_factor,
                repetitions=excluded.repetitions,
                interval_days=excluded.interval_days,
                next_review_at=excluded.next_review_at,
                last_activity_at=excluded.last_activity_at,
                confidence_score=excluded.confidence_score,
                updated_at=CURRENT_TIMESTAMP;
            """,
            (
                clean_user_id,
                clean_concept_id,
                concept_name or clean_concept_id,
                domain or "general",
                mastery,
                retention_score,
                application_score,
                successful_recalls,
                review_count,
                stage.value,
                retention_result["easiness_factor"],
                retention_result["repetitions"],
                retention_result["interval_days"],
                next_review_at,
                now,
                confidence_score,
            ),
        )

        connection.execute(
            """
            INSERT INTO growth_events (user_id, concept_id, evidence_type, correct, note)
            VALUES (?, ?, ?, ?, ?);
            """,
            (clean_user_id, clean_concept_id, evidence_type, 1 if correct else 0, note),
        )

        connection.commit()

    return ConceptState(
        user_id=clean_user_id,
        concept_id=clean_concept_id,
        concept_name=concept_name or clean_concept_id,
        domain=domain or "general",
        mastery_score=mastery,
        retention_score=retention_score,
        application_score=application_score,
        successful_recalls=successful_recalls,
        review_count=review_count,
        stage=stage,
        next_review_at=next_review_at,
        last_activity_at=now,
        confidence_score=confidence_score,
    )


def domain_summary(user_id: str, db_path: Path = DEFAULT_DB_PATH) -> Dict[str, Dict[str, Any]]:
    """Average mastery/application per domain, for rendering the tree.

    Domains with no recorded evidence are simply absent from the result —
    the caller decides how to show "not started yet" honestly instead of
    this function inventing a fake zero-progress entry per domain.
    """

    states = list_growth_state(user_id, db_path)
    by_domain: Dict[str, Dict[str, Any]] = {}

    for state in states:
        bucket = by_domain.setdefault(
            state.domain,
            {"mastery_total": 0.0, "application_total": 0.0, "count": 0, "stages": []},
        )
        bucket["mastery_total"] += state.mastery_score
        bucket["application_total"] += state.application_score
        bucket["count"] += 1
        bucket["stages"].append(state.stage.value)

    summary: Dict[str, Dict[str, Any]] = {}

    for domain, bucket in by_domain.items():
        count = bucket["count"]
        avg_mastery = bucket["mastery_total"] / count if count else 0.0
        avg_application = bucket["application_total"] / count if count else 0.0
        dominant_stage = max(set(bucket["stages"]), key=bucket["stages"].count) if bucket["stages"] else "seed"

        summary[domain] = {
            "average_mastery": round(avg_mastery, 3),
            "average_application": round(avg_application, 3),
            "concept_count": count,
            "dominant_stage": dominant_stage,
        }

    return summary


def realm_summary(user_id: str, db_path: Path = DEFAULT_DB_PATH) -> Dict[str, Dict[str, Any]]:
    """Per-realm status for the Yggdrasil tree, computed from real evidence.

    The tree's realms are app areas (study, weak spots, achievements,
    homework), not subject domains, so each one gets the number that
    actually belongs to it. A realm with nothing real to show is left out,
    and the frontend falls back to its static label.
    """

    states = list_growth_state(user_id, db_path)
    if not states:
        return {}

    now = utc_now()
    count = len(states)
    average_mastery = sum(state.mastery_score for state in states) / count
    weak = [state for state in states if state.mastery_score < 0.5]
    due = [state for state in states if state.next_review_at and state.next_review_at <= now]
    grown = [state for state in states if state.stage in {GrowthStage.FLOWER, GrowthStage.FRUIT}]

    summary: Dict[str, Dict[str, Any]] = {
        "homework": {
            "label": f"{round(average_mastery * 100)}% mastery",
            "value": round(average_mastery, 3),
            "concept_count": count,
        },
        "study": {
            "label": f"{len(due)} due for review" if due else "Nothing due",
            "value": len(due),
            "concept_count": count,
        },
        "weak": {
            "label": f"{len(weak)} weak spot{'s' if len(weak) != 1 else ''}" if weak else "No weak spots",
            "value": len(weak),
            "concept_count": count,
        },
    }

    if grown:
        summary["achievements"] = {
            "label": f"{len(grown)} in flower",
            "value": len(grown),
            "concept_count": count,
        }

    return summary
