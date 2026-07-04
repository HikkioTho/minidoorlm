import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Iterable, Mapping, Sequence


DEFAULT_CONVERSATION_DB = Path("runtime/conversation/opendoor_conversation.sqlite3")

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "but",
    "by",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "me",
    "my",
    "of",
    "on",
    "or",
    "that",
    "the",
    "this",
    "to",
    "what",
    "when",
    "with",
    "you",
}


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS conversation_examples (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    search_text TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


CREATE_INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_conversation_source ON conversation_examples(source);",
    "CREATE INDEX IF NOT EXISTS idx_conversation_title ON conversation_examples(title);",
    "CREATE INDEX IF NOT EXISTS idx_conversation_search ON conversation_examples(search_text);",
]


def clean_text(value: object) -> str:
    return " ".join(str(value or "").replace("\r", "\n").split())


def tokenize(text: str) -> list[str]:
    return [
        token
        for token in re.findall(r"[a-z0-9][a-z0-9_'-]*", str(text or "").lower())
        if len(token) > 1 and token not in STOPWORDS
    ]


def example_id(source: str, title: str, text: str) -> str:
    payload = "\n".join([source, title, text]).encode("utf-8", errors="ignore")
    return hashlib.sha256(payload).hexdigest()[:24]


def build_search_text(example: Mapping[str, object]) -> str:
    parts = [
        example.get("source", ""),
        example.get("title", ""),
        example.get("text", ""),
        " ".join(example.get("tags", []) or []),
    ]
    return " ".join(str(part or "") for part in parts).lower()


def score_text(query: str, history_text: str, target: str) -> float:
    query_terms = tokenize(query)
    history_terms = tokenize(history_text)
    target_terms = set(tokenize(target))

    if not query_terms or not target_terms:
        return 0.0

    query_set = set(query_terms)
    coverage = len(query_set & target_terms) / max(1, len(query_set))
    exact_bonus = 5.0 if clean_text(query).lower() in target.lower() else 0.0
    query_overlap = len(query_set & target_terms) * 2.4
    history_overlap = len(set(history_terms) & target_terms) * 0.65

    return round((coverage * 4.0) + query_overlap + history_overlap + exact_bonus, 4)


class ConversationDatasetStore:
    def __init__(self, db_path: Path = DEFAULT_CONVERSATION_DB):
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

    def upsert(self, example: Mapping[str, object]) -> None:
        self.initialize()
        source = clean_text(example.get("source") or "local dataset")
        title = clean_text(example.get("title") or "Conversation example")
        text = clean_text(example.get("text"))
        tags = list(example.get("tags") or [])

        if not text:
            return

        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO conversation_examples (
                    id,
                    source,
                    title,
                    text,
                    tags_json,
                    search_text,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(id) DO UPDATE SET
                    source=excluded.source,
                    title=excluded.title,
                    text=excluded.text,
                    tags_json=excluded.tags_json,
                    search_text=excluded.search_text,
                    updated_at=CURRENT_TIMESTAMP;
                """,
                (
                    example_id(source, title, text),
                    source,
                    title,
                    text,
                    json.dumps(tags, ensure_ascii=False),
                    build_search_text(
                        {
                            "source": source,
                            "title": title,
                            "text": text,
                            "tags": tags,
                        }
                    ),
                ),
            )
            connection.commit()

    def bulk_upsert(self, examples: Iterable[Mapping[str, object]]) -> int:
        count = 0
        for example in examples:
            self.upsert(example)
            count += 1
        return count

    def count(self) -> int:
        self.initialize()
        with self.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS total FROM conversation_examples;").fetchone()
        return int(row["total"])

    def row_to_hit(self, row: sqlite3.Row, score: float) -> dict[str, object]:
        return {
            "score": score,
            "source": row["source"],
            "title": row["title"],
            "text": row["text"],
            "tags": json.loads(row["tags_json"] or "[]"),
        }

    def search(self, query: str, history: Sequence[Mapping[str, str]] | None = None, limit: int = 3) -> list[dict[str, object]]:
        self.initialize()
        history_text = " ".join(clean_text(item.get("content")) for item in (history or [])[-8:])

        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM conversation_examples
                LIMIT 5000;
                """
            ).fetchall()

        scored: list[tuple[float, sqlite3.Row]] = []
        for row in rows:
            score = score_text(query=query, history_text=history_text, target=row["search_text"])
            if score > 0:
                scored.append((score, row))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [self.row_to_hit(row, score) for score, row in scored[:limit]]
