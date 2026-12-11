"""Smoke test for knowledge_graph.py: concept catalog + relationship graph."""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import knowledge_graph  # noqa: E402


def with_temp_db(fn):
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_path = Path(tmp_dir) / "kg_test.sqlite3"
        fn(db_path)


def test_upsert_and_get_concept():
    def run(db_path):
        knowledge_graph.upsert_concept(
            "complex_numbers",
            "Complex Numbers",
            domain="mathematics",
            subdomain="algebra",
            db_path=db_path,
        )
        concept = knowledge_graph.get_concept("complex_numbers", db_path=db_path)
        assert concept is not None
        assert concept.display_name == "Complex Numbers"
        assert concept.domain == "mathematics"

        # Re-registering updates in place rather than erroring or duplicating.
        knowledge_graph.upsert_concept(
            "complex_numbers",
            "Complex Numbers (updated)",
            domain="mathematics",
            db_path=db_path,
        )
        updated = knowledge_graph.get_concept("complex_numbers", db_path=db_path)
        assert updated.display_name == "Complex Numbers (updated)"
        assert len(knowledge_graph.list_concepts(db_path=db_path)) == 1

    with_temp_db(run)
    print("test_upsert_and_get_concept ... passed")


def test_relationship_requires_registered_concepts():
    def run(db_path):
        knowledge_graph.upsert_concept("vectors", "Vectors", domain="mathematics", db_path=db_path)

        raised = False
        try:
            knowledge_graph.add_relationship("vectors", "linear_algebra", "prerequisite_of", db_path=db_path)
        except ValueError:
            raised = True

        assert raised, "Expected ValueError when the target concept is not registered."

    with_temp_db(run)
    print("test_relationship_requires_registered_concepts ... passed")


def test_prerequisite_chain_is_foundational_first():
    def run(db_path):
        for concept_id, name in [
            ("complex_numbers", "Complex Numbers"),
            ("vectors", "Vectors"),
            ("linear_algebra", "Linear Algebra"),
            ("quantum_state", "Quantum State"),
            ("superposition", "Superposition"),
        ]:
            knowledge_graph.upsert_concept(concept_id, name, domain="physics", db_path=db_path)

        # complex_numbers -> vectors -> linear_algebra -> quantum_state -> superposition
        knowledge_graph.add_relationship("complex_numbers", "vectors", "prerequisite_of", db_path=db_path)
        knowledge_graph.add_relationship("vectors", "linear_algebra", "prerequisite_of", db_path=db_path)
        knowledge_graph.add_relationship("linear_algebra", "quantum_state", "prerequisite_of", db_path=db_path)
        knowledge_graph.add_relationship("quantum_state", "superposition", "prerequisite_of", db_path=db_path)

        chain = knowledge_graph.get_prerequisites("superposition", db_path=db_path)

        assert chain == ["complex_numbers", "vectors", "linear_algebra", "quantum_state"], chain

    with_temp_db(run)
    print("test_prerequisite_chain_is_foundational_first ... passed")


def test_prerequisite_chain_handles_cycles_safely():
    def run(db_path):
        knowledge_graph.upsert_concept("a", "A", domain="test", db_path=db_path)
        knowledge_graph.upsert_concept("b", "B", domain="test", db_path=db_path)

        knowledge_graph.add_relationship("a", "b", "prerequisite_of", db_path=db_path)
        knowledge_graph.add_relationship("b", "a", "prerequisite_of", db_path=db_path)

        # Should terminate (not infinite-loop) and never contain duplicates.
        chain = knowledge_graph.get_prerequisites("a", db_path=db_path)
        assert len(chain) == len(set(chain))

    with_temp_db(run)
    print("test_prerequisite_chain_handles_cycles_safely ... passed")


def test_commonly_confused_with_is_bidirectional():
    def run(db_path):
        knowledge_graph.upsert_concept("mean", "Mean", domain="statistics", db_path=db_path)
        knowledge_graph.upsert_concept("median", "Median", domain="statistics", db_path=db_path)

        knowledge_graph.add_relationship("mean", "median", "commonly_confused_with", db_path=db_path)

        assert knowledge_graph.get_related_concepts("mean", "commonly_confused_with", db_path=db_path) == ["median"]
        assert knowledge_graph.get_related_concepts("median", "commonly_confused_with", db_path=db_path) == ["mean"]

    with_temp_db(run)
    print("test_commonly_confused_with_is_bidirectional ... passed")


def main():
    test_upsert_and_get_concept()
    test_relationship_requires_registered_concepts()
    test_prerequisite_chain_is_foundational_first()
    test_prerequisite_chain_handles_cycles_safely()
    test_commonly_confused_with_is_bidirectional()
    print("\nAll knowledge_graph smoke tests passed.")


if __name__ == "__main__":
    main()
