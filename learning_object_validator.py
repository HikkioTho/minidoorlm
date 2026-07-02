from dataclasses import dataclass
from typing import List

from learning_object_schema import (
    LearningObject,
    VALID_DIFFICULTIES,
    VALID_OBJECT_TYPES,
    VALID_SAFETY_LEVELS,
    normalize_learning_id,
    normalize_learning_text,
)


@dataclass
class ValidationResult:
    valid: bool
    errors: List[str]
    warnings: List[str]


def validate_learning_object(item: LearningObject) -> ValidationResult:
    errors: List[str] = []
    warnings: List[str] = []

    if not normalize_learning_text(item.id):
        errors.append("Missing id.")

    if item.id and item.id != normalize_learning_id(item.id):
        warnings.append(f"{item.id}: id is not normalized.")

    if not normalize_learning_text(item.domain):
        errors.append(f"{item.id}: missing domain.")

    if not normalize_learning_text(item.category):
        errors.append(f"{item.id}: missing category.")

    if not normalize_learning_text(item.subcategory):
        warnings.append(f"{item.id}: missing subcategory.")

    if not normalize_learning_text(item.topic):
        errors.append(f"{item.id}: missing topic.")

    if item.object_type not in VALID_OBJECT_TYPES:
        errors.append(f"{item.id}: invalid object_type: {item.object_type}")

    if item.difficulty not in VALID_DIFFICULTIES:
        errors.append(f"{item.id}: invalid difficulty: {item.difficulty}")

    if item.safety_level not in VALID_SAFETY_LEVELS:
        errors.append(f"{item.id}: invalid safety_level: {item.safety_level}")

    if item.object_type == "quick_answer" and not item.answer:
        errors.append(f"{item.id}: quick_answer requires answer.")

    if item.object_type == "concept_seed" and not item.content:
        errors.append(f"{item.id}: concept_seed requires content.")

    if item.object_type == "misconception" and not item.misconceptions:
        errors.append(f"{item.id}: misconception object requires misconceptions.")

    if item.object_type == "learning_question" and not item.learning_questions:
        errors.append(f"{item.id}: learning_question object requires learning_questions.")

    if item.object_type == "practice_task" and not item.practice_tasks:
        errors.append(f"{item.id}: practice_task object requires practice_tasks.")

    if item.object_type == "project_seed" and not item.project_seed:
        errors.append(f"{item.id}: project_seed object requires project_seed.")

    if item.object_type == "career_path_seed" and not item.content:
        errors.append(f"{item.id}: career_path_seed requires content.")

    if not item.first_door:
        warnings.append(f"{item.id}: missing first_door.")

    if not item.next_step:
        warnings.append(f"{item.id}: missing next_step.")

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


def validate_learning_objects(items: List[LearningObject]) -> ValidationResult:
    errors: List[str] = []
    warnings: List[str] = []
    seen_ids = set()

    for item in items:
        if item.id in seen_ids:
            errors.append(f"Duplicate learning object id: {item.id}")

        seen_ids.add(item.id)

        result = validate_learning_object(item)
        errors.extend(result.errors)
        warnings.extend(result.warnings)

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )