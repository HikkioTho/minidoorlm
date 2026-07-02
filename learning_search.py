import re
from pathlib import Path
from typing import List, Optional

from learning_object_schema import LearningObjectSearchResult
from learning_object_store import DEFAULT_LEARNING_DB, LearningObjectStore


STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "can",
    "do",
    "does",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "me",
    "of",
    "on",
    "or",
    "should",
    "that",
    "the",
    "this",
    "to",
    "what",
    "when",
    "where",
    "why",
    "with",
}


SPELLING_FIXES = {
    "whats": "what is",
    "what's": "what is",
    "1st": "first",
    "2nd": "second",
    "3rd": "third",
    "therodnynamics": "thermodynamics",
    "thermodynmics": "thermodynamics",
    "thermodnamics": "thermodynamics",
    "thermo dynamics": "thermodynamics",
    "ohms": "ohm's",
    "ohms law": "ohm's law",
    "conlnog": "conlang",
    "cohlnong": "conlang",
    "conlong": "conlang",
    "plumming": "plumbing",
    "pluming": "plumbing",
}


def normalize_query(query: str) -> str:
    text = " ".join(str(query or "").lower().strip().split())

    for wrong, right in SPELLING_FIXES.items():
        text = text.replace(wrong, right)

    return text.replace("?", "").strip()


def tokenize(text: str) -> List[str]:
    words = re.findall(r"\b[a-zA-Z0-9_']+\b", normalize_query(text))
    return [word for word in words if word not in STOPWORDS and len(word) > 1]


def score_text(query: str, target: str) -> float:
    query_terms = tokenize(query)

    if not query_terms:
        return 0.0

    target_normalized = normalize_query(target)
    target_terms = tokenize(target_normalized)

    if not target_terms:
        return 0.0

    score = 0.0
    query_set = set(query_terms)
    target_set = set(target_terms)

    coverage = len(query_set.intersection(target_set)) / max(1, len(query_set))
    score += coverage * 5.0

    for term in query_terms:
        if term in target_set:
            score += 1.0

    if normalize_query(query) in target_normalized:
        score += 5.0

    return round(score, 4)


def search_learning_objects(
    query: str,
    object_type: Optional[str] = None,
    domain: Optional[str] = None,
    limit: int = 5,
    db_path: Path = DEFAULT_LEARNING_DB,
) -> List[LearningObjectSearchResult]:
    store = LearningObjectStore(db_path)
    store.initialize()

    sql = "SELECT * FROM learning_objects WHERE 1=1"
    params = []

    if object_type:
        sql += " AND object_type = ?"
        params.append(object_type)

    if domain:
        sql += " AND domain = ?"
        params.append(domain)

    sql += " LIMIT 5000"

    with store.connect() as connection:
        rows = connection.execute(sql, tuple(params)).fetchall()

    results: List[LearningObjectSearchResult] = []

    for row in rows:
        item = store.row_to_object(row)
        searchable = " ".join(
            [
                item.id,
                item.domain,
                item.category,
                item.subcategory,
                item.topic,
                item.content,
                item.answer,
                item.first_door,
                item.next_step,
                " ".join(item.aliases),
                " ".join(item.misconceptions),
                " ".join(item.learning_questions),
                " ".join(item.practice_tasks),
                item.project_seed,
            ]
        )

        score = score_text(query, searchable)

        if score <= 0:
            continue

        results.append(
            LearningObjectSearchResult(
                learning_object=item,
                score=score,
                match_reason="keyword_alias_metadata_match",
            )
        )

    results.sort(key=lambda result: result.score, reverse=True)
    return results[:limit]


def find_best_quick_answer(query: str, db_path: Path = DEFAULT_LEARNING_DB):
    results = search_learning_objects(
        query=query,
        object_type="quick_answer",
        limit=1,
        db_path=db_path,
    )

    if not results:
        return None

    if results[0].score < 3.0:
        return None

    return results[0].learning_object


def find_topic_support(
    query: str,
    limit: int = 6,
    db_path: Path = DEFAULT_LEARNING_DB,
):
    return search_learning_objects(
        query=query,
        object_type=None,
        limit=limit,
        db_path=db_path,
    )