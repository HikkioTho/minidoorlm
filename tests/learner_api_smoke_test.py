"""API-level checks for the learner endpoints: misconception ownership,
the shared concept catalog's write gate, and how homework reviews become
growth evidence. Uses a temp SQLite file; never touches real data.
"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

import backend_api  # noqa: E402
import growth_engine  # noqa: E402
import knowledge_graph  # noqa: E402
import learner_model  # noqa: E402

TEMP_DIR = tempfile.mkdtemp(prefix="opendoor_learner_api_test_")
TEMP_DB = Path(TEMP_DIR) / "learning.sqlite3"

# Point every module's default database at the temp file.
for module in (growth_engine, knowledge_graph, learner_model):
    module.DEFAULT_DB_PATH = TEMP_DB
for function in (
    growth_engine.ensure_schema, growth_engine.connect, growth_engine.get_concept_state,
    growth_engine.list_growth_state, growth_engine.record_evidence, growth_engine.domain_summary,
    growth_engine.realm_summary, knowledge_graph.ensure_schema, knowledge_graph.connect,
    knowledge_graph.upsert_concept, knowledge_graph.get_concept, knowledge_graph.add_relationship,
    knowledge_graph.get_relationships, knowledge_graph.get_prerequisites, learner_model.ensure_schema,
    learner_model.connect, learner_model.record_misconception, learner_model.list_misconceptions,
    learner_model.resolve_misconception, learner_model.get_learner_state, learner_model.diagnose_gap,
):
    defaults = list(function.__defaults__ or ())
    if defaults:
        defaults[-1] = TEMP_DB
        function.__defaults__ = tuple(defaults)


def local():
    return TestClient(backend_api.app, client=("127.0.0.1", 50000))


def remote():
    return TestClient(backend_api.app, client=("203.0.113.9", 50000))


def test_misconception_resolve_is_owner_only():
    client = local()
    created = client.post(
        "/api/misconceptions",
        json={"user_email": "owner@example.com", "concept_id": "fractions", "description": "Adds denominators."},
    ).json()["misconception"]

    stolen = client.post(
        f"/api/misconceptions/{created['id']}/resolve",
        json={"user_email": "someone_else@example.com", "resolution_note": "nope"},
    )
    assert stolen.status_code == 404

    still_active = client.get("/api/misconceptions", params={"user_email": "owner@example.com"}).json()
    assert len(still_active["misconceptions"]) == 1

    ok = client.post(f"/api/misconceptions/{created['id']}/resolve", json={"user_email": "owner@example.com"})
    assert ok.status_code == 200
    print("test_misconception_resolve_is_owner_only ... passed")


def test_catalog_writes_are_local_only():
    concept = {"concept_id": "vectors", "display_name": "Vectors", "domain": "mathematics"}
    assert remote().post("/api/concepts", json=concept).status_code == 403
    assert local().post("/api/concepts", json=concept, headers={"X-Forwarded-For": "203.0.113.9"}).status_code == 403
    assert local().post("/api/concepts", json=concept).status_code == 200

    edge = {"from_concept_id": "vectors", "to_concept_id": "vectors", "relationship_type": "related_to"}
    assert remote().post("/api/concepts/relate", json=edge).status_code == 403

    os.environ["OPENDOOR_ALLOW_CATALOG_WRITES"] = "1"
    try:
        assert remote().post("/api/concepts", json=concept).status_code == 200
    finally:
        os.environ.pop("OPENDOOR_ALLOW_CATALOG_WRITES", None)
    print("test_catalog_writes_are_local_only ... passed")


def test_homework_evidence_uses_stable_ids_and_partial_credit():
    client = local()
    user = "hw@example.com"
    knowledge_graph.upsert_concept("sql_joins", "SQL JOINs", domain="databases")

    # Score lands in "needs_more_detail" (reasoning + example, no uncertainty).
    response = "It joins rows because keys match, for example orders and customers."
    for topic in ("SQL JOINs", "sql joins!"):
        reviewed = client.post(
            "/api/homework-review", json={"user_email": user, "topic": topic, "response": response}
        ).json()
        assert reviewed["review"]["label"] == "needs_more_detail", reviewed["review"]

    state = growth_engine.get_concept_state(user, "sql_joins")
    assert state is not None, "Both spellings of the topic should land on one concept."
    assert state.review_count == 2 and state.domain == "databases"
    assert state.successful_recalls == 0, "needs_more_detail is partial credit, not a pass."

    realms = client.get("/api/growth/state", params={"user_email": user}).json()["realms"]
    assert realms["homework"]["concept_count"] == 1
    print("test_homework_evidence_uses_stable_ids_and_partial_credit ... passed")


def main():
    try:
        test_misconception_resolve_is_owner_only()
        test_catalog_writes_are_local_only()
        test_homework_evidence_uses_stable_ids_and_partial_credit()
        print("\nAll learner API smoke tests passed.")
    finally:
        import shutil

        shutil.rmtree(TEMP_DIR, ignore_errors=True)


if __name__ == "__main__":
    main()
