import re
from pathlib import Path
from typing import List, Optional

from learning_object_schema import LearningObjectSearchResult
from learning_object_store import DEFAULT_LEARNING_DB, LearningObjectStore
from learning_pack_importer import DEFAULT_PACK_DIR, collect_pack_files, load_pack
from learning_object_validator import validate_learning_objects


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


# Words that say what the learner wants to do, not what the topic is.
# They still add to a score, but a match on them alone is not a match:
# "how do I start skiing" must not land on a card that says "Start with
# the sound system". OpenDoor must never pretend it knows a topic.
GENERIC_TERMS = {
    "start", "starting", "started", "begin", "beginning", "beginner", "basics", "basic",
    "learn", "learning", "teach", "explain", "understand", "know", "get", "getting",
    "make", "making", "work", "works", "use", "using", "need", "want", "help",
    "good", "best", "first", "way", "ways", "thing", "things", "about", "my", "you",
    "your", "we", "our", "they", "some", "any", "more", "much", "many", "very", "just",
    "like", "really", "please", "tell", "show", "give", "simple", "easy", "intro",
    "introduction", "guide", "tips", "career", "practice",
    # What kind of help, not what topic: "make homework about solar systems".
    "homework", "assignment", "worksheet", "quiz", "test", "questions", "question",
    "problems", "exercises", "exercise", "lesson", "lessons", "study", "notes",
    "create", "write", "build", "some", "something", "stuff",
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
    "home work": "homework",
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

    # The query's topic words must appear in the target. If the query names
    # a topic ("skiing") and none of its topic words match, it's a miss, no
    # matter how many generic words ("start") line up.
    # A query made only of generic words ("start", "help me learn") names no
    # topic at all, so nothing can match it.
    # More than half of the topic words must appear, so one shared word
    # ("systems" in "solar systems") can't pull in an unrelated card.
    topic_terms = query_set - GENERIC_TERMS
    if not topic_terms:
        return 0.0
    if len(topic_terms.intersection(target_set)) / len(topic_terms) <= 0.5:
        return 0.0

    coverage = len(query_set.intersection(target_set)) / max(1, len(query_set))
    score += coverage * 5.0

    for term in query_terms:
        if term in target_set:
            score += 1.0

    if normalize_query(query) in target_normalized:
        score += 5.0

    return round(score, 4)


def ensure_learning_seed_data(db_path: Path = DEFAULT_LEARNING_DB) -> int:
    store = LearningObjectStore(db_path)
    store.initialize()

    if store.count() > 0:
        return 0

    pack_files = collect_pack_files(None, DEFAULT_PACK_DIR)
    if not pack_files:
        return 0

    items = []
    for pack_file in pack_files:
        items.extend(load_pack(pack_file))

    validation = validate_learning_objects(items)
    if not validation.valid:
        raise ValueError("Learning seed validation failed: " + "; ".join(validation.errors))

    return store.bulk_upsert(items)


def search_learning_objects(
    query: str,
    object_type: Optional[str] = None,
    domain: Optional[str] = None,
    limit: int = 5,
    db_path: Path = DEFAULT_LEARNING_DB,
) -> List[LearningObjectSearchResult]:
    ensure_learning_seed_data(db_path)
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
        topic_weight = " ".join([item.topic] * 4)
        alias_weight = " ".join(item.aliases * 3)
        searchable = " ".join(
            [
                item.id,
                item.domain,
                item.category,
                item.subcategory,
                topic_weight,
                alias_weight,
                item.content,
                item.answer,
                item.first_door,
                item.next_step,
                " ".join(item.misconceptions),
                " ".join(item.learning_questions),
                " ".join(item.practice_tasks),
                item.project_seed,
            ]
        )

        score = score_text(query, searchable)
        query_terms = set(tokenize(query))
        topic_terms = set(tokenize(item.topic))
        alias_terms = set(tokenize(" ".join(item.aliases)))

        if normalize_query(item.topic) in normalize_query(query):
            score += 4.0

        score += len(query_terms.intersection(topic_terms)) * 2.0
        score += len(query_terms.intersection(alias_terms)) * 1.5
        score = round(score, 4)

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