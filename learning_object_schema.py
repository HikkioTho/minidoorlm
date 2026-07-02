from dataclasses import dataclass, field
from typing import Any, Dict, List


VALID_OBJECT_TYPES = {
    "quick_answer",
    "concept_seed",
    "misconception",
    "learning_question",
    "practice_task",
    "project_seed",
    "career_path_seed",
    "prerequisite_link",
    "source_note",
}


VALID_DIFFICULTIES = {
    "beginner",
    "beginner_plus",
    "intermediate",
    "advanced",
    "expert",
}


VALID_SAFETY_LEVELS = {
    "general",
    "teen",
    "controlled",
}


# Compatibility aliases.
# These prevent crashes if another file uses the older names.
VALID_TYPES = VALID_OBJECT_TYPES
VALID_DIFFICULTY_LEVELS = VALID_DIFFICULTIES
VALID_SAFETY_LEVEL = VALID_SAFETY_LEVELS


@dataclass
class LearningObject:
    id: str
    domain: str
    category: str
    subcategory: str
    topic: str
    object_type: str

    difficulty: str = "beginner"
    content: str = ""
    answer: str = ""
    first_door: str = ""
    next_step: str = ""
    safety_level: str = "general"

    aliases: List[str] = field(default_factory=list)
    prerequisites: List[str] = field(default_factory=list)
    unlocks: List[str] = field(default_factory=list)
    misconceptions: List[str] = field(default_factory=list)
    learning_questions: List[str] = field(default_factory=list)
    practice_tasks: List[str] = field(default_factory=list)
    review_tags: List[str] = field(default_factory=list)
    source_notes: List[str] = field(default_factory=list)

    project_seed: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LearningObjectSearchResult:
    learning_object: LearningObject
    score: float
    match_reason: str


def normalize_learning_text(value: str) -> str:
    return " ".join(str(value or "").strip().split())


def normalize_learning_id(value: str) -> str:
    clean = normalize_learning_text(value).lower()
    clean = clean.replace(" ", "_")
    clean = clean.replace("/", "_")
    clean = clean.replace("\\", "_")

    allowed = []

    for char in clean:
        if char.isalnum() or char in {"_", ".", "-"}:
            allowed.append(char)

    return "".join(allowed).strip("._-")


def safe_list(value) -> List[str]:
    if value is None:
        return []

    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]

    if isinstance(value, str):
        clean = value.strip()
        return [clean] if clean else []

    return [str(value).strip()]


def learning_object_from_dict(payload: Dict[str, Any]) -> LearningObject:
    return LearningObject(
        id=str(payload.get("id", "")).strip(),
        domain=str(payload.get("domain", "")).strip(),
        category=str(payload.get("category", "")).strip(),
        subcategory=str(payload.get("subcategory", "")).strip(),
        topic=str(payload.get("topic", "")).strip(),
        object_type=str(payload.get("object_type", "")).strip(),

        difficulty=str(payload.get("difficulty", "beginner")).strip(),
        content=str(payload.get("content", "")).strip(),
        answer=str(payload.get("answer", "")).strip(),
        first_door=str(payload.get("first_door", "")).strip(),
        next_step=str(payload.get("next_step", "")).strip(),
        safety_level=str(payload.get("safety_level", "general")).strip(),

        aliases=safe_list(payload.get("aliases", [])),
        prerequisites=safe_list(payload.get("prerequisites", [])),
        unlocks=safe_list(payload.get("unlocks", [])),
        misconceptions=safe_list(payload.get("misconceptions", [])),
        learning_questions=safe_list(payload.get("learning_questions", [])),
        practice_tasks=safe_list(payload.get("practice_tasks", [])),
        review_tags=safe_list(payload.get("review_tags", [])),
        source_notes=safe_list(payload.get("source_notes", [])),

        project_seed=str(payload.get("project_seed", "")).strip(),
        metadata=dict(payload.get("metadata", {}) or {}),
    )


def learning_object_to_dict(item: LearningObject) -> Dict[str, Any]:
    return {
        "id": item.id,
        "domain": item.domain,
        "category": item.category,
        "subcategory": item.subcategory,
        "topic": item.topic,
        "object_type": item.object_type,
        "difficulty": item.difficulty,
        "content": item.content,
        "answer": item.answer,
        "first_door": item.first_door,
        "next_step": item.next_step,
        "safety_level": item.safety_level,
        "aliases": item.aliases,
        "prerequisites": item.prerequisites,
        "unlocks": item.unlocks,
        "misconceptions": item.misconceptions,
        "learning_questions": item.learning_questions,
        "practice_tasks": item.practice_tasks,
        "review_tags": item.review_tags,
        "source_notes": item.source_notes,
        "project_seed": item.project_seed,
        "metadata": item.metadata,
    }


# Extra alias in case any file used the shorter accidental name.
learning_object_dict = learning_object_to_dict