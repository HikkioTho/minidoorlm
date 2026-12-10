"""Smoke test for feed_knowledge_base.py's pure conversion/merge logic.

Deliberately does not touch the real data/ files -- it tests the
functions that turn a LearningObject into a training example and that
merge/de-duplicate example blocks, using in-memory objects only.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from feed_knowledge_base import (  # noqa: E402
    learning_object_to_example,
    normalize_block,
    parse_examples,
)
from learning_object_schema import LearningObject  # noqa: E402


def test_content_free_object_produces_no_example():
    item = LearningObject(
        id="empty_one",
        domain="general",
        category="general",
        subcategory="",
        topic="Empty Thing",
        object_type="concept_seed",
        content="",
    )
    assert learning_object_to_example(item) == ""
    print("test_content_free_object_produces_no_example ... passed")


def test_learning_object_renders_expected_fields():
    item = LearningObject(
        id="ohms_law",
        domain="electronics",
        category="circuits",
        subcategory="",
        topic="Ohm's Law",
        object_type="concept_seed",
        difficulty="beginner",
        content="Voltage equals current times resistance.",
        misconceptions=["Thinking voltage is 'used up' by a resistor like fuel."],
        learning_questions=["What happens to current if resistance doubles?"],
        metadata={"analogy": "Voltage is like water pressure pushing current through a pipe."},
    )

    example = learning_object_to_example(item)

    assert example.startswith("### EXAMPLE START")
    assert "User: Teach me Ohm's Law." in example
    assert "First Lesson: Voltage equals current times resistance." in example
    assert "Common Misconception: Thinking voltage is 'used up' by a resistor like fuel." in example
    assert "Analogy: Voltage is like water pressure pushing current through a pipe." in example
    assert "Active Recall: What happens to current if resistance doubles?" in example
    assert example.endswith("<END>")
    print("test_learning_object_renders_expected_fields ... passed")


def test_parse_examples_round_trips_with_generation():
    item = LearningObject(
        id="test_concept",
        domain="general",
        category="general",
        subcategory="",
        topic="Test Concept",
        object_type="concept_seed",
        content="Some teaching content.",
    )
    example = learning_object_to_example(item)
    corpus = f"### EXAMPLE START\nUser: Teach me something else.\nOpenDoor:\nFirst Lesson: Other content.\n<END>\n\n{example}\n"

    parsed = parse_examples(corpus)
    assert len(parsed) == 2
    assert all(block.startswith("### EXAMPLE START") for block in parsed)
    print("test_parse_examples_round_trips_with_generation ... passed")


def test_normalize_block_ignores_whitespace_and_case():
    a = "### EXAMPLE START\nUser: Teach me X.\nOpenDoor:\nFirst Lesson: Y.\n<END>"
    b = "###   EXAMPLE   START\nUSER: teach me x.\nopendoor:\nfirst lesson: y.\n<END>"
    assert normalize_block(a) == normalize_block(b)
    print("test_normalize_block_ignores_whitespace_and_case ... passed")


def main():
    test_content_free_object_produces_no_example()
    test_learning_object_renders_expected_fields()
    test_parse_examples_round_trips_with_generation()
    test_normalize_block_ignores_whitespace_and_case()
    print("\nAll feed_knowledge_base smoke tests passed.")


if __name__ == "__main__":
    main()
