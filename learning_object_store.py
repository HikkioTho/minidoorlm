import json
import sqlite3
from pathlib import Path
from typing import List, Optional

from learning_object_schema import (
    LearningObject,
    learning_object_from_dict,
    learning_object_to_dict,
)


DEFAULT_LEARNING_DB = Path("runtime/learning/opendoor_learning.sqlite3")


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS learning_objects (
    id TEXT PRIMARY KEY,
    domain TEXT NOT NULL,
    category TEXT NOT NULL,
    subcategory TEXT NOT NULL,
    topic TEXT NOT NULL,
    object_type TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    content TEXT NOT NULL,
    answer TEXT NOT NULL,
    first_door TEXT NOT NULL,
    next_step TEXT NOT NULL,
    safety_level TEXT NOT NULL,

    aliases_json TEXT NOT NULL,
    prerequisites_json TEXT NOT NULL,
    unlocks_json TEXT NOT NULL,
    misconceptions_json TEXT NOT NULL,
    learning_questions_json TEXT NOT NULL,
    practice_tasks_json TEXT NOT NULL,
    review_tags_json TEXT NOT NULL,
    source_notes_json TEXT NOT NULL,

    project_seed TEXT NOT NULL,
    metadata_json TEXT NOT NULL,

    search_text TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


CREATE_INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_learning_domain ON learning_objects(domain);",
    "CREATE INDEX IF NOT EXISTS idx_learning_category ON learning_objects(category);",
    "CREATE INDEX IF NOT EXISTS idx_learning_topic ON learning_objects(topic);",
    "CREATE INDEX IF NOT EXISTS idx_learning_type ON learning_objects(object_type);",
    "CREATE INDEX IF NOT EXISTS idx_learning_difficulty ON learning_objects(difficulty);",
]


def dumps_list(value) -> str:
    return json.dumps(value or [], ensure_ascii=False)


def loads_list(value: str):
    if not value:
        return []

    return json.loads(value)


def build_search_text(item: LearningObject) -> str:
    parts = [
        item.id,
        item.domain,
        item.category,
        item.subcategory,
        item.topic,
        item.object_type,
        item.difficulty,
        item.content,
        item.answer,
        item.first_door,
        item.next_step,
        item.project_seed,
        " ".join(item.aliases),
        " ".join(item.prerequisites),
        " ".join(item.unlocks),
        " ".join(item.misconceptions),
        " ".join(item.learning_questions),
        " ".join(item.practice_tasks),
        " ".join(item.review_tags),
        " ".join(item.source_notes),
    ]

    return " ".join(str(part or "") for part in parts).lower()


class LearningObjectStore:
    def __init__(self, db_path: Path = DEFAULT_LEARNING_DB):
        self.db_path = Path(db_path)

    def connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.execute(CREATE_TABLE_SQL)

            for statement in CREATE_INDEX_SQL:
                connection.execute(statement)

            connection.commit()

    def upsert(self, item: LearningObject) -> None:
        self.initialize()

        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO learning_objects (
                    id,
                    domain,
                    category,
                    subcategory,
                    topic,
                    object_type,
                    difficulty,
                    content,
                    answer,
                    first_door,
                    next_step,
                    safety_level,

                    aliases_json,
                    prerequisites_json,
                    unlocks_json,
                    misconceptions_json,
                    learning_questions_json,
                    practice_tasks_json,
                    review_tags_json,
                    source_notes_json,

                    project_seed,
                    metadata_json,
                    search_text,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(id) DO UPDATE SET
                    domain=excluded.domain,
                    category=excluded.category,
                    subcategory=excluded.subcategory,
                    topic=excluded.topic,
                    object_type=excluded.object_type,
                    difficulty=excluded.difficulty,
                    content=excluded.content,
                    answer=excluded.answer,
                    first_door=excluded.first_door,
                    next_step=excluded.next_step,
                    safety_level=excluded.safety_level,

                    aliases_json=excluded.aliases_json,
                    prerequisites_json=excluded.prerequisites_json,
                    unlocks_json=excluded.unlocks_json,
                    misconceptions_json=excluded.misconceptions_json,
                    learning_questions_json=excluded.learning_questions_json,
                    practice_tasks_json=excluded.practice_tasks_json,
                    review_tags_json=excluded.review_tags_json,
                    source_notes_json=excluded.source_notes_json,

                    project_seed=excluded.project_seed,
                    metadata_json=excluded.metadata_json,
                    search_text=excluded.search_text,
                    updated_at=CURRENT_TIMESTAMP;
                """,
                (
                    item.id,
                    item.domain,
                    item.category,
                    item.subcategory,
                    item.topic,
                    item.object_type,
                    item.difficulty,
                    item.content,
                    item.answer,
                    item.first_door,
                    item.next_step,
                    item.safety_level,

                    dumps_list(item.aliases),
                    dumps_list(item.prerequisites),
                    dumps_list(item.unlocks),
                    dumps_list(item.misconceptions),
                    dumps_list(item.learning_questions),
                    dumps_list(item.practice_tasks),
                    dumps_list(item.review_tags),
                    dumps_list(item.source_notes),

                    item.project_seed,
                    json.dumps(item.metadata or {}, ensure_ascii=False),
                    build_search_text(item),
                ),
            )

            connection.commit()

    def bulk_upsert(self, items: List[LearningObject]) -> int:
        count = 0

        for item in items:
            self.upsert(item)
            count += 1

        return count

    def get(self, object_id: str) -> Optional[LearningObject]:
        self.initialize()

        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM learning_objects WHERE id = ?;",
                (object_id,),
            ).fetchone()

        if not row:
            return None

        return self.row_to_object(row)

    def count(self) -> int:
        self.initialize()

        with self.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS total FROM learning_objects;").fetchone()

        return int(row["total"])

    def list_by_type(self, object_type: str, limit: int = 50) -> List[LearningObject]:
        self.initialize()

        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM learning_objects
                WHERE object_type = ?
                ORDER BY topic ASC
                LIMIT ?;
                """,
                (object_type, limit),
            ).fetchall()

        return [self.row_to_object(row) for row in rows]

    def row_to_object(self, row: sqlite3.Row) -> LearningObject:
        payload = {
            "id": row["id"],
            "domain": row["domain"],
            "category": row["category"],
            "subcategory": row["subcategory"],
            "topic": row["topic"],
            "object_type": row["object_type"],
            "difficulty": row["difficulty"],
            "content": row["content"],
            "answer": row["answer"],
            "first_door": row["first_door"],
            "next_step": row["next_step"],
            "safety_level": row["safety_level"],

            "aliases": loads_list(row["aliases_json"]),
            "prerequisites": loads_list(row["prerequisites_json"]),
            "unlocks": loads_list(row["unlocks_json"]),
            "misconceptions": loads_list(row["misconceptions_json"]),
            "learning_questions": loads_list(row["learning_questions_json"]),
            "practice_tasks": loads_list(row["practice_tasks_json"]),
            "review_tags": loads_list(row["review_tags_json"]),
            "source_notes": loads_list(row["source_notes_json"]),

            "project_seed": row["project_seed"],
            "metadata": json.loads(row["metadata_json"] or "{}"),
        }

        return learning_object_from_dict(payload)

    def export_all(self) -> List[dict]:
        self.initialize()

        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM learning_objects ORDER BY domain, category, topic, object_type;"
            ).fetchall()

        return [learning_object_to_dict(self.row_to_object(row)) for row in rows]