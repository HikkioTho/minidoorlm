"""Smoke test for learner_model.py: misconceptions, confidence/competence
quadrant, knowledge-state mapping, and prerequisite-gap diagnosis."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import growth_engine  # noqa: E402
import knowledge_graph  # noqa: E402
import learner_model  # noqa: E402


def with_temp_db(fn):
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_path = Path(tmp_dir) / "learner_model_test.sqlite3"
        fn(db_path)


def test_misconceptions_dedupe_instead_of_duplicating():
    def run(db_path):
        learner_model.record_misconception(
            "user_a@example.com", "fractions", "Adding numerators and denominators independently.", db_path=db_path
        )
        learner_model.record_misconception(
            "user_a@example.com",
            "fractions",
            "  adding numerators and denominators independently.  ",
            db_path=db_path,
        )

        active = learner_model.list_misconceptions("user_a@example.com", "fractions", db_path=db_path)
        assert len(active) == 1, "Repeated detection of the same misconception should not duplicate rows."

        # Another learner cannot resolve it.
        assert not learner_model.resolve_misconception(active[0].id, user_id="intruder@example.com", db_path=db_path)
        assert learner_model.has_active_misconception("user_a@example.com", "fractions", db_path=db_path)

        assert learner_model.resolve_misconception(
            active[0].id,
            user_id="user_a@example.com",
            resolution_note="Walked through common denominators.",
            db_path=db_path,
        )
        assert not learner_model.has_active_misconception("user_a@example.com", "fractions", db_path=db_path)

    with_temp_db(run)
    print("test_misconceptions_dedupe_instead_of_duplicating ... passed")


def test_confidence_competence_quadrants():
    assert learner_model.confidence_competence_quadrant(0.8, 0.8) == "high_competence_high_confidence"
    assert learner_model.confidence_competence_quadrant(0.8, 0.2) == "high_competence_low_confidence"
    assert learner_model.confidence_competence_quadrant(0.2, 0.8) == "low_competence_high_confidence"
    assert learner_model.confidence_competence_quadrant(0.2, 0.2) == "low_competence_low_confidence"
    assert learner_model.confidence_competence_quadrant(0.8, None) == "unknown"
    print("test_confidence_competence_quadrants ... passed")


def test_knowledge_state_reflects_misconceptions_over_raw_mastery():
    def run(db_path):
        growth_engine.record_evidence(
            "user_b@example.com", "sql_joins", "SQL JOINs", domain="databases", correct=True, db_path=db_path
        )
        learner_model.record_misconception(
            "user_b@example.com", "sql_joins", "Treats LEFT JOIN as always deduplicating rows.", db_path=db_path
        )

        state = learner_model.get_learner_state("user_b@example.com", "sql_joins", db_path=db_path)
        assert state["knowledge_state"] == "misconception_detected"
        assert state["active_misconceptions"]

    with_temp_db(run)
    print("test_knowledge_state_reflects_misconceptions_over_raw_mastery ... passed")


def test_knowledge_state_unseen_before_any_evidence():
    def run(db_path):
        state = learner_model.get_learner_state("user_c@example.com", "never_touched", db_path=db_path)
        assert state["knowledge_state"] == "unseen"
        assert state["mastery_score"] == 0.0

    with_temp_db(run)
    print("test_knowledge_state_unseen_before_any_evidence ... passed")


def test_diagnose_gap_finds_the_weak_prerequisite_not_the_target():
    def run(db_path):
        for concept_id, name in [
            ("fractions", "Fractions"),
            ("ratios", "Ratios"),
            ("proportional_reasoning", "Proportional Reasoning"),
        ]:
            knowledge_graph.upsert_concept(concept_id, name, domain="mathematics", db_path=db_path)

        knowledge_graph.add_relationship("fractions", "ratios", "prerequisite_of", db_path=db_path)
        knowledge_graph.add_relationship("ratios", "proportional_reasoning", "prerequisite_of", db_path=db_path)

        user_id = "user_d@example.com"

        # Learner is strong on ratios and the target concept, but never
        # solidified fractions -- a handful of wrong answers to keep
        # mastery low despite the mixed-quality retention update.
        for _ in range(4):
            growth_engine.record_evidence(user_id, "fractions", "Fractions", domain="mathematics", correct=False, db_path=db_path)

        growth_engine.record_evidence(user_id, "ratios", "Ratios", domain="mathematics", correct=True, db_path=db_path)
        growth_engine.record_evidence(
            user_id, "proportional_reasoning", "Proportional Reasoning", domain="mathematics", correct=False, db_path=db_path
        )

        diagnosis = learner_model.diagnose_gap(user_id, "proportional_reasoning", db_path=db_path)

        assert diagnosis is not None
        assert diagnosis["broken_concept_id"] == "fractions", diagnosis
        assert diagnosis["is_target_concept"] is False

    with_temp_db(run)
    print("test_diagnose_gap_finds_the_weak_prerequisite_not_the_target ... passed")


def test_diagnose_gap_returns_none_when_everything_is_strong():
    def run(db_path):
        knowledge_graph.upsert_concept("addition", "Addition", domain="mathematics", db_path=db_path)
        user_id = "user_e@example.com"

        for _ in range(5):
            growth_engine.record_evidence(user_id, "addition", "Addition", domain="mathematics", correct=True, db_path=db_path)

        diagnosis = learner_model.diagnose_gap(user_id, "addition", mastery_threshold=0.5, db_path=db_path)
        assert diagnosis is None

    with_temp_db(run)
    print("test_diagnose_gap_returns_none_when_everything_is_strong ... passed")


def test_mastered_is_reachable_with_steady_evidence():
    def run(db_path):
        user_id = "user_f@example.com"
        for _ in range(6):
            growth_engine.record_evidence(
                user_id, "ohms_law", "Ohm's Law", domain="electronics", correct=True, application=True, db_path=db_path
            )

        state = learner_model.get_learner_state(user_id, "ohms_law", db_path=db_path)
        assert state["knowledge_state"] == "mastered", state

    with_temp_db(run)
    print("test_mastered_is_reachable_with_steady_evidence ... passed")


def main():
    test_mastered_is_reachable_with_steady_evidence()
    test_misconceptions_dedupe_instead_of_duplicating()
    test_confidence_competence_quadrants()
    test_knowledge_state_reflects_misconceptions_over_raw_mastery()
    test_knowledge_state_unseen_before_any_evidence()
    test_diagnose_gap_finds_the_weak_prerequisite_not_the_target()
    test_diagnose_gap_returns_none_when_everything_is_strong()
    print("\nAll learner_model smoke tests passed.")


if __name__ == "__main__":
    main()
