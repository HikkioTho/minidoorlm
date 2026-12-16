"""Achievements are real and private.

  - Progress saving off: nothing is counted, everything shows locked.
  - On: answered questions, lessons, homework reviews and saved sessions
    count; "not in my notes" answers don't count as questions.
  - Only counts are stored, never the question text; counts are in the
    export and erased with everything else.
"""

import os
import shutil
import sys
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

RUNTIME_REL = f"tmp/test_achievements_{uuid.uuid4().hex[:8]}"
os.environ["OPENDOOR_RUNTIME_DIR"] = RUNTIME_REL
RUNTIME = REPO_ROOT / RUNTIME_REL
TEST_DB = RUNTIME / "learning" / "test_learning.sqlite3"

from fastapi.testclient import TestClient  # noqa: E402

import achievements  # noqa: E402
import backend_api  # noqa: E402
import growth_engine  # noqa: E402
from security import learner_privacy  # noqa: E402

for module in (growth_engine, achievements):
    module.DEFAULT_DB_PATH = TEST_DB
for function in (
    growth_engine.ensure_schema, growth_engine.connect, growth_engine.get_concept_state,
    growth_engine.list_growth_state, growth_engine.record_evidence, growth_engine.domain_summary,
    growth_engine.realm_summary, achievements.connect, achievements.record_activity,
    achievements.activity_counts, achievements.list_achievements,
):
    defaults = list(function.__defaults__ or ())
    if defaults:
        defaults[-1] = TEST_DB
        function.__defaults__ = tuple(defaults)

client = TestClient(backend_api.app)


def setup(email, remember):
    key = client.post(
        "/api/learner/claim",
        json={"user_email": email, "accept_terms_version": learner_privacy.TERMS_VERSION, "age_13_or_older": True, "remember_progress": remember},
    ).json()["learner_key"]
    return {"X-OpenDoor-Learner": email, "X-OpenDoor-Learner-Key": key}


def unlocked(headers):
    items = client.get("/api/achievements", headers=headers).json()["achievements"]
    return {item["achievement_id"] for item in items if item["unlocked"]}, {i["achievement_id"]: i for i in items}


def main():
    try:
        quiet = setup("quiet@example.com", remember=False)
        client.post("/api/quick-answer", headers=quiet, json={"message": "what is cidr"})
        reply = client.get("/api/achievements", headers=quiet).json()
        assert reply["remember_progress"] is False and not any(i["unlocked"] for i in reply["achievements"])
        assert achievements.activity_counts(learner_privacy.learner_id("quiet@example.com"))["question"] == 0

        h = setup("keen@example.com", remember=True)
        lid = learner_privacy.learner_id("keen@example.com")

        client.post("/api/quick-answer", headers=h, json={"message": "how to hack the pentagon"})
        assert "spark" not in unlocked(h)[0], "Declined requests don't count."

        client.post("/api/quick-answer", headers=h, json={"message": "how do i start skiing"})
        assert "spark" in unlocked(h)[0], "Asking counts even when OpenDoor has no notes on it yet."
        client.post("/api/lesson", headers=h, json={"topic": "fractions"})
        client.post("/api/session/close", headers=h, json={"active_topic": "Fractions"})
        earned, items = unlocked(h)
        assert {"spark", "first_door", "fresh_torch"} <= earned, earned
        assert items["curious_mind"]["progress"] == 1 and items["curious_mind"]["target"] == 10

        # Requests without the key don't count toward anyone.
        client.post("/api/quick-answer", json={"message": "what is ohms law", "user_email": "keen@example.com"})
        assert achievements.activity_counts(lid)["question"] == 1

        stored = TEST_DB.read_bytes().decode("utf-8", errors="replace")
        assert "skiing" not in stored.lower(), "Only counts are stored, never the question."

        exported = client.get("/api/privacy/export", headers=h).json()["data"]
        assert {row["kind"] for row in exported["activity_counts"]} >= {"question", "lesson", "session_saved"}

        client.post("/api/privacy/delete", headers=h, json={})
        assert achievements.activity_counts(lid)["question"] == 0, "Erasing removes the counts too."

        print("achievements smoke test passed")
    finally:
        shutil.rmtree(RUNTIME, ignore_errors=True)


if __name__ == "__main__":
    main()
