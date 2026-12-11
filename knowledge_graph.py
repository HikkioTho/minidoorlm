"""OpenDoor concept knowledge graph.

Per the teaching role spec (docs/TEACHING_ROLE_SPEC.md, principle 6):
"Build a knowledge graph, not a playlist." Learning paths should represent
real dependencies between concepts, not a fixed lesson order.

This module stores two things, in the same SQLite file the rest of
OpenDoor already uses (runtime/learning/opendoor_learning.sqlite3):

  - `concepts`: a catalog of concepts. Anyone can register a concept for
    any domain at any time -- there is no hard-coded subject list
    (principle 5). A concept is identified by a stable slug (concept_id).

  - `concept_relationships`: directed, typed edges between two concepts
    (prerequisite_of, depends_on, reinforces, commonly_confused_with,
    application_of, advanced_form_of, related_to).

Nothing in here decides what to teach or in what order for a specific
learner -- that is learner_model.py's job, using growth_engine.py's
mastery data plus this graph's structure. This module only answers
structural questions: what does concept X depend on, what commonly gets
confused with X, and so on.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

DEFAULT_DB_PATH = Path("runtime/learning/opendoor_learning.sqlite3")

RELATIONSHIP_TYPES = {
    "prerequisite_of",
    "depends_on",
    "reinforces",
    "commonly_confused_with",
    "application_of",
    "advanced_form_of",
    "related_to",
}

# A prerequisite chain is walked along these relationship types only.
# "X prerequisite_of Y" and "Y depends_on X" are treated as the same edge
# direction (X must come before Y), since both phrasings show up naturally
# depending on which concept a caller registers first.
PREREQUISITE_RELATIONSHIP_TYPES = {"prerequisite_of", "depends_on"}

CONCEPT_TYPES = {"conceptual", "practical", "mixed"}
RISK_LEVELS = {"none", "low", "medium", "high"}


CREATE_CONCEPTS_SQL = """
CREATE TABLE IF NOT EXISTS concepts (
    concept_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    domain TEXT NOT NULL,
    subdomain TEXT NOT NULL DEFAULT '',
    concept_type TEXT NOT NULL DEFAULT 'conceptual',
    risk_level TEXT NOT NULL DEFAULT 'none',
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

CREATE_RELATIONSHIPS_SQL = """
CREATE TABLE IF NOT EXISTS concept_relationships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_concept_id TEXT NOT NULL,
    to_concept_id TEXT NOT NULL,
    relationship_type TEXT NOT NULL,
    strength REAL NOT NULL DEFAULT 1.0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(from_concept_id, to_concept_id, relationship_type)
);
"""

CREATE_INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_concepts_domain ON concepts(domain);",
    "CREATE INDEX IF NOT EXISTS idx_concept_rel_from ON concept_relationships(from_concept_id, relationship_type);",
    "CREATE INDEX IF NOT EXISTS idx_concept_rel_to ON concept_relationships(to_concept_id, relationship_type);",
]


@dataclass(slots=True)
class Concept:
    concept_id: str
    display_name: str
    domain: str
    subdomain: str
    concept_type: str
    risk_level: str
    description: str


@dataclass(slots=True)
class ConceptRelationship:
    from_concept_id: str
    to_concept_id: str
    relationship_type: str
    strength: float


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
        connection.execute(CREATE_CONCEPTS_SQL)
        connection.execute(CREATE_RELATIONSHIPS_SQL)

        for statement in CREATE_INDEX_SQL:
            connection.execute(statement)

        connection.commit()


def _row_to_concept(row: sqlite3.Row) -> Concept:
    return Concept(
        concept_id=row["concept_id"],
        display_name=row["display_name"],
        domain=row["domain"],
        subdomain=row["subdomain"],
        concept_type=row["concept_type"],
        risk_level=row["risk_level"],
        description=row["description"],
    )


def upsert_concept(
    concept_id: str,
    display_name: str,
    domain: str,
    subdomain: str = "",
    concept_type: str = "conceptual",
    risk_level: str = "none",
    description: str = "",
    db_path: Path = DEFAULT_DB_PATH,
) -> Concept:
    """Register a concept, or update it if the id already exists.

    No subject list is hard-coded here (per principle 5) -- any caller can
    introduce any domain/subdomain string. concept_type and risk_level are
    validated against small, structural vocabularies (not subject names),
    since those drive real branching logic elsewhere.
    """

    clean_id = str(concept_id or "").strip()
    if not clean_id:
        raise ValueError("concept_id is required.")

    if concept_type not in CONCEPT_TYPES:
        raise ValueError(f"concept_type must be one of {sorted(CONCEPT_TYPES)}.")

    if risk_level not in RISK_LEVELS:
        raise ValueError(f"risk_level must be one of {sorted(RISK_LEVELS)}.")

    ensure_schema(db_path)

    with connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO concepts (
                concept_id, display_name, domain, subdomain,
                concept_type, risk_level, description, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(concept_id) DO UPDATE SET
                display_name=excluded.display_name,
                domain=excluded.domain,
                subdomain=excluded.subdomain,
                concept_type=excluded.concept_type,
                risk_level=excluded.risk_level,
                description=excluded.description,
                updated_at=CURRENT_TIMESTAMP;
            """,
            (
                clean_id,
                display_name or clean_id,
                domain or "general",
                subdomain,
                concept_type,
                risk_level,
                description,
            ),
        )
        connection.commit()

    return get_concept(clean_id, db_path=db_path)


def get_concept(concept_id: str, db_path: Path = DEFAULT_DB_PATH) -> Optional[Concept]:
    ensure_schema(db_path)

    with connect(db_path) as connection:
        row = connection.execute(
            "SELECT * FROM concepts WHERE concept_id = ?;", (concept_id,)
        ).fetchone()

    return _row_to_concept(row) if row else None


def list_concepts(domain: Optional[str] = None, db_path: Path = DEFAULT_DB_PATH) -> List[Concept]:
    ensure_schema(db_path)

    with connect(db_path) as connection:
        if domain:
            rows = connection.execute(
                "SELECT * FROM concepts WHERE domain = ? ORDER BY display_name;", (domain,)
            ).fetchall()
        else:
            rows = connection.execute("SELECT * FROM concepts ORDER BY domain, display_name;").fetchall()

    return [_row_to_concept(row) for row in rows]


def add_relationship(
    from_concept_id: str,
    to_concept_id: str,
    relationship_type: str,
    strength: float = 1.0,
    db_path: Path = DEFAULT_DB_PATH,
) -> ConceptRelationship:
    """Add a directed edge between two already-registered concepts.

    Both concepts must exist first (register them with upsert_concept),
    so the graph never silently accumulates edges pointing at nothing.
    """

    if relationship_type not in RELATIONSHIP_TYPES:
        raise ValueError(f"relationship_type must be one of {sorted(RELATIONSHIP_TYPES)}.")

    if not get_concept(from_concept_id, db_path=db_path):
        raise ValueError(f"Unknown concept_id: {from_concept_id!r}. Register it first.")

    if not get_concept(to_concept_id, db_path=db_path):
        raise ValueError(f"Unknown concept_id: {to_concept_id!r}. Register it first.")

    clean_strength = max(0.0, min(1.0, float(strength)))

    with connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO concept_relationships (from_concept_id, to_concept_id, relationship_type, strength)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(from_concept_id, to_concept_id, relationship_type) DO UPDATE SET
                strength=excluded.strength;
            """,
            (from_concept_id, to_concept_id, relationship_type, clean_strength),
        )
        connection.commit()

    return ConceptRelationship(
        from_concept_id=from_concept_id,
        to_concept_id=to_concept_id,
        relationship_type=relationship_type,
        strength=clean_strength,
    )


def get_relationships(
    concept_id: str,
    relationship_type: Optional[str] = None,
    direction: str = "from",
    db_path: Path = DEFAULT_DB_PATH,
) -> List[ConceptRelationship]:
    if direction not in {"from", "to"}:
        raise ValueError("direction must be 'from' or 'to'.")

    ensure_schema(db_path)
    column = "from_concept_id" if direction == "from" else "to_concept_id"

    query = f"SELECT * FROM concept_relationships WHERE {column} = ?"
    params: list = [concept_id]

    if relationship_type:
        query += " AND relationship_type = ?"
        params.append(relationship_type)

    with connect(db_path) as connection:
        rows = connection.execute(query, params).fetchall()

    return [
        ConceptRelationship(
            from_concept_id=row["from_concept_id"],
            to_concept_id=row["to_concept_id"],
            relationship_type=row["relationship_type"],
            strength=row["strength"],
        )
        for row in rows
    ]


def get_related_concepts(
    concept_id: str,
    relationship_type: str = "commonly_confused_with",
    db_path: Path = DEFAULT_DB_PATH,
) -> List[str]:
    """Convenience wrapper: just the related concept_ids, either direction."""

    forward = get_relationships(concept_id, relationship_type, direction="from", db_path=db_path)
    backward = get_relationships(concept_id, relationship_type, direction="to", db_path=db_path)

    related = [edge.to_concept_id for edge in forward] + [edge.from_concept_id for edge in backward]
    # De-duplicate while preserving order.
    seen = set()
    unique_related = []
    for item in related:
        if item not in seen:
            seen.add(item)
            unique_related.append(item)
    return unique_related


def get_prerequisites(concept_id: str, max_depth: int = 6, db_path: Path = DEFAULT_DB_PATH) -> List[str]:
    """Walk the prerequisite chain for a concept, foundational-first.

    Returns concept_ids in the order they should be taught: the most
    foundational prerequisite first, the target concept's immediate
    prerequisites last. Depth-limited and cycle-safe (a concept is never
    visited twice), since a graph built up over time by many callers can
    end up with an accidental cycle.
    """

    ensure_schema(db_path)
    visited = {concept_id}
    ordered: List[str] = []

    def walk(current_id: str, depth: int) -> None:
        if depth >= max_depth:
            return

        # "X prerequisite_of current_id" or "current_id depends_on X" both
        # mean X must be taught before current_id.
        direct_prereqs = {
            edge.from_concept_id
            for edge in get_relationships(current_id, "prerequisite_of", direction="to", db_path=db_path)
        } | {
            edge.to_concept_id
            for edge in get_relationships(current_id, "depends_on", direction="from", db_path=db_path)
        }

        for prereq_id in direct_prereqs:
            if prereq_id in visited:
                continue
            visited.add(prereq_id)
            walk(prereq_id, depth + 1)
            ordered.append(prereq_id)

    walk(concept_id, 0)
    return ordered
