"""Smoke test for growth_engine.py: real evidence in, real growth state out.

Verifies section 10's rule directly: there is no way to move a concept's
stage except through record_evidence (no manual XP grant exists), and an
untouched domain never appears with fake zero-progress data.
"""

import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from growth_engine import (  # noqa: E402
    GrowthStage,
    domain_summary,
    get_concept_state,
    realm_summary,
    record_evidence,
)


def main():
    temp_dir = tempfile.mkdtemp(prefix="opendoor_growth_engine_test_")
    db_path = Path(temp_dir) / "test_learning.sqlite3"

    try:
        user_id = "learner_a@example.local"

        # No evidence recorded yet: nothing should exist for this concept.
        assert get_concept_state(user_id, "sql_joins", db_path=db_path) is None
        assert domain_summary(user_id, db_path=db_path) == {}

        # First correct answer: mastery should rise, stage should still be
        # early (one data point is not "flower").
        state = record_evidence(
            user_id=user_id,
            concept_id="sql_joins",
            concept_name="SQL JOINs",
            domain="databases",
            correct=True,
            db_path=db_path,
        )
        assert state.mastery_score > 0
        assert state.successful_recalls == 1
        assert state.stage in {GrowthStage.SEED, GrowthStage.SPROUT}

        # A string of correct answers should raise mastery toward flower.
        for _ in range(6):
            state = record_evidence(
                user_id=user_id,
                concept_id="sql_joins",
                concept_name="SQL JOINs",
                domain="databases",
                correct=True,
                db_path=db_path,
            )

        assert state.mastery_score >= 0.85, f"expected high mastery, got {state.mastery_score}"
        assert state.stage == GrowthStage.FLOWER

        # A wrong answer should pull mastery back down, not reset it to zero
        # (misconception repair, not punishment).
        after_wrong = record_evidence(
            user_id=user_id,
            concept_id="sql_joins",
            concept_name="SQL JOINs",
            domain="databases",
            correct=False,
            db_path=db_path,
        )
        assert after_wrong.mastery_score < state.mastery_score
        assert after_wrong.mastery_score > 0

        # domain_summary should reflect this one concept, and a domain with
        # no evidence must not appear at all.
        summary = domain_summary(user_id, db_path=db_path)
        assert "databases" in summary
        assert summary["databases"]["concept_count"] == 1
        assert "electronics" not in summary

        # Retention must rise as the learner keeps answering correctly
        # (longer earned review gaps), not fall.
        retentions = []
        for _ in range(4):
            retentions.append(
                record_evidence(user_id, "recursion", "Recursion", "programming", correct=True, db_path=db_path).retention_score
            )
        assert retentions == sorted(retentions) and retentions[-1] >= 0.5, retentions

        # A miss resets retention.
        miss = record_evidence(user_id, "recursion", "Recursion", "programming", correct=False, db_path=db_path)
        assert miss.retention_score == 0.0

        # Partial credit (quality 3) gains less than a solid answer and is
        # not counted as a successful recall.
        partial = record_evidence(user_id, "loops", "Loops", "programming", correct=True, quality=3, db_path=db_path)
        solid = record_evidence(user_id, "lists", "Lists", "programming", correct=True, quality=4, db_path=db_path)
        assert 0 < partial.mastery_score < solid.mastery_score
        assert partial.successful_recalls == 0 and solid.successful_recalls == 1

        # Realm summary: real numbers for the realms that have them.
        realms = realm_summary(user_id, db_path=db_path)
        assert realms["homework"]["concept_count"] == 4
        assert realms["weak"]["value"] >= 1
        assert "quick" not in realms and "challenge" not in realms
        assert realm_summary("nobody@example.local", db_path=db_path) == {}

        print("growth engine smoke test passed")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
