"""OpenDoor learner model: the pedagogical state layer on top of growth_engine.py
and knowledge_graph.py.

Implements three ideas from the teaching role spec
(docs/TEACHING_ROLE_SPEC.md) that growth_engine.py and knowledge_graph.py
don't cover on their own:

  - Misconceptions as first-class data (principle 13): a wrong answer
    should record *why* it was wrong, not just that it was wrong, and that
    record should be checkable and resolvable later.

  - Confidence vs. competence (principle 12): growth_engine already tracks
    measured competence (mastery_score). This module adds the learner's
    own self-rated confidence and the four-quadrant read of the two
    together, since a confidently-wrong learner needs a different response
    than an unconfident-but-correct one.

  - Diagnosing gaps instead of restarting courses (principle 7): given a
    concept the learner is stuck on, walk its prerequisite chain (from
    knowledge_graph.py) and find the smallest broken link -- the most
    foundational concept in the chain that's actually weak -- rather than
    assuming the whole topic needs to be retaught.

This module deliberately does NOT try to auto-detect misconceptions from
free text. That needs a real model call against the learner's actual
response and belongs in the endpoint that already has that text (e.g.
homework-review) -- this module only stores and reasons over whatever
misconception description that caller supplies.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import growth_engine
import knowledge_graph
from security.learner_privacy import decrypt_text, encrypt_text

DEFAULT_DB_PATH = Path("runtime/learning/opendoor_learning.sqlite3")

KNOWLEDGE_STATES = [
    "unseen",
    "introduced",
    "developing",
    "understood",
    "applied",
    "retained",
    "mastered",
    "decaying",
    "misconception_detected",
]

CONFIDENCE_COMPETENCE_QUADRANTS = {
    "high_competence_high_confidence",
    "high_competence_low_confidence",
    "low_competence_high_confidence",
    "low_competence_low_confidence",
    "unknown",
}

CREATE_MISCONCEPTIONS_SQL = """
CREATE TABLE IF NOT EXISTS misconceptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    source_event_id INTEGER,
    first_detected_at TEXT DEFAULT CURRENT_TIMESTAMP,
    last_confirmed_at TEXT DEFAULT CURRENT_TIMESTAMP,
    resolved_at TEXT,
    resolution_note TEXT NOT NULL DEFAULT ''
);
"""

CREATE_MISCONCEPTIONS_INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_misconceptions_user_concept ON misconceptions(user_id, concept_id, status);",
]


@dataclass(slots=True)
class Misconception:
    id: int
    user_id: str
    concept_id: str
    description: str
    status: str
    source_event_id: Optional[int]
    first_detected_at: str
    last_confirmed_at: str
    resolved_at: Optional[str]
    resolution_note: str


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def ensure_schema(db_path: Path = DEFAULT_DB_PATH) -> None:
    with connect(db_path) as connection:
        connection.execute(CREATE_MISCONCEPTIONS_SQL)

        for statement in CREATE_MISCONCEPTIONS_INDEX_SQL:
            connection.execute(statement)

        connection.commit()


def _normalize(text: str) -> str:
    return " ".join(str(text or "").strip().lower().split())


def _row_to_misconception(row: sqlite3.Row) -> Misconception:
    return Misconception(
        id=row["id"],
        user_id=row["user_id"],
        concept_id=row["concept_id"],
        # Notes about what a learner got wrong are encrypted at rest.
        description=decrypt_text(row["description"]),
        status=row["status"],
        source_event_id=row["source_event_id"],
        first_detected_at=row["first_detected_at"],
        last_confirmed_at=row["last_confirmed_at"],
        resolved_at=row["resolved_at"],
        resolution_note=decrypt_text(row["resolution_note"]),
    )


def record_misconception(
    user_id: str,
    concept_id: str,
    description: str,
    source_event_id: Optional[int] = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> Misconception:
    """Record one misconception, or re-confirm it if it's already active.

    A learner making the same mistake twice is stronger evidence, not a
    new row -- this dedupes on (user, concept, normalized description)
    against currently-active misconceptions and just bumps
    last_confirmed_at instead of piling up duplicates.
    """

    ensure_schema(db_path)
    clean_user_id = str(user_id or "").strip() or "unknown_user"
    clean_concept_id = str(concept_id or "").strip() or "unknown_concept"
    clean_description = str(description or "").strip()

    if not clean_description:
        raise ValueError("description is required.")

    target_key = _normalize(clean_description)

    with connect(db_path) as connection:
        active_rows = connection.execute(
            "SELECT * FROM misconceptions WHERE user_id = ? AND concept_id = ? AND status = 'active';",
            (clean_user_id, clean_concept_id),
        ).fetchall()

        existing = next((row for row in active_rows if _normalize(decrypt_text(row["description"])) == target_key), None)

        if existing:
            connection.execute(
                "UPDATE misconceptions SET last_confirmed_at = CURRENT_TIMESTAMP WHERE id = ?;",
                (existing["id"],),
            )
            connection.commit()
            row_id = existing["id"]
        else:
            cursor = connection.execute(
                """
                INSERT INTO misconceptions (user_id, concept_id, description, source_event_id)
                VALUES (?, ?, ?, ?);
                """,
                (clean_user_id, clean_concept_id, encrypt_text(clean_description), source_event_id),
            )
            connection.commit()
            row_id = cursor.lastrowid

        row = connection.execute("SELECT * FROM misconceptions WHERE id = ?;", (row_id,)).fetchone()

    return _row_to_misconception(row)


def list_misconceptions(
    user_id: str,
    concept_id: Optional[str] = None,
    status: Optional[str] = "active",
    db_path: Path = DEFAULT_DB_PATH,
) -> List[Misconception]:
    ensure_schema(db_path)

    query = "SELECT * FROM misconceptions WHERE user_id = ?"
    params: list = [user_id]

    if concept_id:
        query += " AND concept_id = ?"
        params.append(concept_id)

    if status:
        query += " AND status = ?"
        params.append(status)

    query += " ORDER BY last_confirmed_at DESC;"

    with connect(db_path) as connection:
        rows = connection.execute(query, params).fetchall()

    return [_row_to_misconception(row) for row in rows]


def resolve_misconception(
    misconception_id: int,
    user_id: str,
    resolution_note: str = "",
    db_path: Path = DEFAULT_DB_PATH,
) -> bool:
    """Mark one of this learner's active misconceptions resolved.

    Scoped to ``user_id`` so one learner can never resolve another's.
    Returns False when no active misconception with that id belongs to them.
    """

    ensure_schema(db_path)
    clean_user_id = str(user_id or "").strip() or "unknown_user"

    with connect(db_path) as connection:
        cursor = connection.execute(
            """
            UPDATE misconceptions
            SET status = 'resolved', resolved_at = CURRENT_TIMESTAMP, resolution_note = ?
            WHERE id = ? AND user_id = ? AND status = 'active';
            """,
            (encrypt_text(resolution_note), misconception_id, clean_user_id),
        )
        connection.commit()

    return cursor.rowcount > 0


def has_active_misconception(user_id: str, concept_id: str, db_path: Path = DEFAULT_DB_PATH) -> bool:
    return len(list_misconceptions(user_id, concept_id, status="active", db_path=db_path)) > 0


def confidence_competence_quadrant(mastery_score: float, confidence_score: Optional[float]) -> str:
    """Principle 12: competence and confidence are different, and each
    combination calls for a different teaching response:

      high/high   -> reinforce and move on
      high/low    -> the learner already knows this; build confidence,
                     don't re-teach the concept
      low/high    -> confidently wrong; correct the mental model directly,
                     more practice alone won't fix this
      low/low     -> genuinely still learning; normal scaffolding applies
    """

    if confidence_score is None:
        return "unknown"

    competent = mastery_score >= 0.6
    confident = confidence_score >= 0.6

    if competent and confident:
        return "high_competence_high_confidence"
    if competent and not confident:
        return "high_competence_low_confidence"
    if not competent and confident:
        return "low_competence_high_confidence"
    return "low_competence_low_confidence"


def _is_decaying(state: "growth_engine.ConceptState") -> bool:
    if not state.next_review_at:
        return False

    is_overdue = state.next_review_at < utc_now()
    return is_overdue and state.retention_score < 0.3 and state.mastery_score >= 0.35


def compute_knowledge_state(state: Optional["growth_engine.ConceptState"], misconception_active: bool) -> str:
    """Principle 24: map raw scores onto the richer learner-facing states
    the spec asks for, instead of one flat mastery percentage.
    """

    if state is None or state.review_count == 0:
        return "unseen"

    if misconception_active:
        return "misconception_detected"

    if _is_decaying(state):
        return "decaying"

    mastery = state.mastery_score
    application = state.application_score
    retention = state.retention_score

    if mastery >= 0.85 and application >= 0.5 and retention >= 0.5:
        return "mastered"

    if mastery >= 0.75 and retention >= 0.6 and application < 0.5:
        return "retained"

    if application >= 0.3 and mastery >= 0.5:
        return "applied"

    if mastery >= 0.5:
        return "understood"

    if mastery >= 0.2:
        return "developing"

    return "introduced"


def get_learner_state(user_id: str, concept_id: str, db_path: Path = DEFAULT_DB_PATH) -> Dict:
    """The single combined view a teaching prompt should read before
    deciding how to respond: measured state, self-rated confidence, the
    quadrant of the two, active misconceptions, and the plain-language
    knowledge state.
    """

    concept_state = growth_engine.get_concept_state(user_id, concept_id, db_path=db_path)
    active_misconceptions = list_misconceptions(user_id, concept_id, status="active", db_path=db_path)
    misconception_active = len(active_misconceptions) > 0

    mastery_score = concept_state.mastery_score if concept_state else 0.0
    confidence_score = concept_state.confidence_score if concept_state else None

    return {
        "user_id": user_id,
        "concept_id": concept_id,
        "knowledge_state": compute_knowledge_state(concept_state, misconception_active),
        "mastery_score": mastery_score,
        "retention_score": concept_state.retention_score if concept_state else 0.0,
        "application_score": concept_state.application_score if concept_state else 0.0,
        "confidence_score": confidence_score,
        "confidence_competence_quadrant": confidence_competence_quadrant(mastery_score, confidence_score),
        "active_misconceptions": [m.description for m in active_misconceptions],
        "stage": concept_state.stage.value if concept_state else None,
        "next_review_at": concept_state.next_review_at if concept_state else None,
    }


def diagnose_gap(
    user_id: str,
    concept_id: str,
    mastery_threshold: float = 0.5,
    db_path: Path = DEFAULT_DB_PATH,
) -> Optional[Dict]:
    """Principle 7: "find the smallest broken link" instead of restarting
    the whole topic.

    Walks the concept's prerequisite chain foundational-first (from
    knowledge_graph.get_prerequisites) and returns the first concept in
    that order whose mastery is below threshold. That is the earliest
    point of failure: everything after it in the chain inherits the gap,
    so it is the most efficient concept to fix first.

    This is a heuristic over prerequisite-chain mastery only -- it cannot
    diagnose causes like a bad explanation or cognitive overload (those
    need a live read of the learner's actual response), so a None result
    means "no prerequisite gap found," not "no gap exists."
    """

    chain = knowledge_graph.get_prerequisites(concept_id, db_path=db_path) + [concept_id]

    for position, current_id in enumerate(chain):
        state = growth_engine.get_concept_state(user_id, current_id, db_path=db_path)
        mastery = state.mastery_score if state else 0.0

        if mastery < mastery_threshold:
            return {
                "broken_concept_id": current_id,
                "mastery_score": mastery,
                "chain_position": position,
                "chain_length": len(chain),
                "is_target_concept": current_id == concept_id,
                "reason": (
                    "This is the concept itself, not a prerequisite -- mastery is low"
                    " with no weaker prerequisite found first."
                    if current_id == concept_id
                    else "A prerequisite earlier in the chain is below the mastery threshold."
                ),
            }

    return None
