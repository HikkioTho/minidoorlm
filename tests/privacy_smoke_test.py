"""Privacy guarantees, end to end through the API:

  - nothing opens without accepting the current terms and holding the key
  - an email can't be claimed twice, so typing someone's email gets nothing
  - progress saving is off by default, and turning it off erases what was saved
  - no email appears in the database, session files or logs
  - session summaries and mistake notes are encrypted at rest
  - export returns everything; delete erases everything immediately
  - inactive learners' data is purged after their retention period

Runs in its own runtime folder under tmp/ and removes it afterwards.
"""

import os
import shutil
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

RUNTIME_REL = f"tmp/test_privacy_{uuid.uuid4().hex[:8]}"
os.environ["OPENDOOR_RUNTIME_DIR"] = RUNTIME_REL
RUNTIME = REPO_ROOT / RUNTIME_REL
TEST_DB = RUNTIME / "learning" / "test_learning.sqlite3"

from fastapi.testclient import TestClient  # noqa: E402

import backend_api  # noqa: E402
import growth_engine  # noqa: E402
import learner_model  # noqa: E402
from security import learner_privacy  # noqa: E402

# Point the learning stores at this run's database.
for module in (growth_engine, learner_model):
    module.DEFAULT_DB_PATH = TEST_DB
for function in (
    growth_engine.ensure_schema, growth_engine.connect, growth_engine.get_concept_state,
    growth_engine.list_growth_state, growth_engine.record_evidence, growth_engine.domain_summary,
    growth_engine.realm_summary, learner_model.ensure_schema, learner_model.connect,
    learner_model.record_misconception, learner_model.list_misconceptions,
    learner_model.resolve_misconception, learner_model.get_learner_state,
):
    defaults = list(function.__defaults__ or ())
    if defaults:
        defaults[-1] = TEST_DB
        function.__defaults__ = tuple(defaults)

client = TestClient(backend_api.app, client=("127.0.0.1", 50000))
TERMS = learner_privacy.TERMS_VERSION


def claim(email, remember=False, terms=TERMS):
    return client.post(
        "/api/learner/claim",
        json={"user_email": email, "accept_terms_version": terms, "age_13_or_older": True, "remember_progress": remember},
    )


def headers_for(email, key):
    return {"X-OpenDoor-Learner": email, "X-OpenDoor-Learner-Key": key}


def all_stored_text() -> str:
    """Every byte OpenDoor wrote for learners, as text, to search for leaks."""

    chunks = []
    for path in RUNTIME.rglob("*"):
        if path.is_file() and "secrets" not in path.parts:
            chunks.append(path.read_bytes().decode("utf-8", errors="replace"))
    return "\n".join(chunks)


def test_terms_must_be_accepted():
    assert claim("noterms@example.com", terms="old").status_code == 428
    assert client.get("/api/home", headers={"X-OpenDoor-Learner": "noterms@example.com"}).status_code == 401
    under13 = client.post("/api/learner/claim", json={"user_email": "kid@example.com", "accept_terms_version": TERMS})
    assert under13.status_code == 403 and "13" in under13.json()["detail"], "Under-13s (or no age answer) can't sign up."
    assert claim("kid@example.com").status_code == 200, "Nothing was stored by the refused attempt."
    print("test_terms_must_be_accepted ... passed")


def test_email_cannot_be_claimed_twice_or_opened_without_key():
    first = claim("alex@example.com", remember=True)
    assert first.status_code == 200
    assert claim("alex@example.com").status_code == 409, "A second device must not be able to take over an email."

    assert client.get("/api/home", headers=headers_for("alex@example.com", "guess")).status_code == 403
    assert client.get("/api/home", headers={"X-OpenDoor-Learner": "alex@example.com"}).status_code == 403
    print("test_email_cannot_be_claimed_twice_or_opened_without_key ... passed")


def test_saving_is_off_by_default_and_off_erases():
    key = claim("quiet@example.com").json()["learner_key"]
    h = headers_for("quiet@example.com", key)

    assert client.get("/api/privacy/settings", headers=h).json()["remember_progress"] is False
    closed = client.post("/api/session/close", headers=h, json={"active_topic": "Fractions", "last_summary": "Shaky."})
    assert closed.json()["status"] == "not_saved"
    assert client.get("/api/home", headers=h).json()["has_previous_session"] is False

    # Turn saving on, store something, then turn it off: it must be erased.
    client.post("/api/privacy/settings", headers=h, json={"age_13_or_older": True, "remember_progress": True})
    client.post("/api/session/close", headers=h, json={"active_topic": "Fractions", "last_summary": "Shaky."})
    client.post("/api/misconceptions", headers=h, json={"concept_id": "fractions", "description": "Adds denominators."})
    assert client.get("/api/home", headers=h).json()["has_previous_session"] is True

    client.post("/api/privacy/settings", headers=h, json={"age_13_or_older": True, "remember_progress": False})
    exported = client.get("/api/privacy/export", headers=h).json()["data"]
    assert not exported["session_snapshots"] and not exported["misconceptions"]
    print("test_saving_is_off_by_default_and_off_erases ... passed")


def test_no_email_at_rest_and_text_is_encrypted():
    email = "private.person@example.com"
    key = claim(email, remember=True).json()["learner_key"]
    h = headers_for(email, key)

    client.post(
        "/api/session/close",
        headers=h,
        json={"active_topic": "Long division", "last_summary": "Still embarrassed about remainders."},
    )
    client.post(
        "/api/misconceptions",
        headers=h,
        json={"concept_id": "division", "description": "Thinks the remainder can exceed the divisor."},
    )
    client.post("/api/feedback", json={"event_type": "rating", "message": "ok", "rating": 4, "user_email": email})

    stored = all_stored_text()
    assert email not in stored, "The email must never be written to disk."
    assert "embarrassed about remainders" not in stored, "Session summaries must be encrypted."
    assert "remainder can exceed" not in stored, "Mistake notes must be encrypted."

    # ...but the learner gets it all back, readable, in an export.
    exported = client.get("/api/privacy/export", headers=h).json()["data"]
    assert exported["session_snapshots"][0]["last_summary"] == "Still embarrassed about remainders."
    assert exported["misconceptions"][0]["description"] == "Thinks the remainder can exceed the divisor."
    print("test_no_email_at_rest_and_text_is_encrypted ... passed")


def test_delete_erases_everything_now():
    email = "leaving@example.com"
    key = claim(email, remember=True).json()["learner_key"]
    h = headers_for(email, key)
    lid = learner_privacy.learner_id(email)

    growth_engine.record_evidence(lid, "loops", "Loops", "programming", correct=True)
    client.post("/api/session/close", headers=h, json={"active_topic": "Loops"})

    deleted = client.post("/api/privacy/delete", headers=h, json={"reason": "do not store this"})
    assert deleted.status_code == 200 and deleted.json()["deleted"]["account"] == 1

    assert growth_engine.get_concept_state(lid, "loops") is None
    assert client.get("/api/home", headers=h).status_code == 401, "The old key must stop working."
    assert "do not store this" not in all_stored_text(), "The deletion reason must not be kept."
    assert claim(email).status_code == 200, "After deleting, the email can start fresh."
    print("test_delete_erases_everything_now ... passed")


def test_inactive_learners_are_purged():
    email = "gone.quiet@example.com"
    key = claim(email, remember=True).json()["learner_key"]
    h = headers_for(email, key)
    lid = learner_privacy.learner_id(email)

    client.post("/api/privacy/settings", headers=h, json={"retention_days": 30})
    growth_engine.record_evidence(lid, "ratios", "Ratios", "mathematics", correct=True)

    assert learner_privacy.purge_expired(datetime.now(timezone.utc) + timedelta(days=10)) == 0
    assert growth_engine.get_concept_state(lid, "ratios") is not None

    learner_privacy.purge_expired(datetime.now(timezone.utc) + timedelta(days=31))
    assert growth_engine.get_concept_state(lid, "ratios") is None
    assert client.post("/api/privacy/settings", headers=h, json={"retention_days": 7}).status_code == 400
    print("test_inactive_learners_are_purged ... passed")


def test_policy_pages_are_served():
    for path in ("/terms", "/privacy", "/ai-notice"):
        page = client.get(path)
        assert page.status_code == 200 and "OpenDoor" in page.text
    assert client.get("/api/legal").json()["terms_version"] == TERMS
    for name in ("OPENDOOR_OPERATOR_NAME", "OPENDOOR_CONTACT_EMAIL", "OPENDOOR_JURISDICTION"):
        os.environ.pop(name, None)
    page = client.get("/privacy").text
    assert "[CONTACT EMAIL]" not in page and "not published yet" in page
    assert client.get("/api/health").json()["legal_contact_configured"] is False
    os.environ.update({"OPENDOOR_OPERATOR_NAME": "Sam Example", "OPENDOOR_CONTACT_EMAIL": "privacy@example.org",
                       "OPENDOOR_JURISDICTION": "New York"})
    try:
        terms = client.get("/terms").text
        assert "Sam Example" in terms and "privacy@example.org" in terms and "New York" in terms
        assert "[" not in terms.split("<body>")[1].split("Version")[0]
        assert client.get("/api/health").json()["legal_contact_configured"] is True
    finally:
        for name in ("OPENDOOR_OPERATOR_NAME", "OPENDOOR_CONTACT_EMAIL", "OPENDOOR_JURISDICTION"):
            os.environ.pop(name, None)
    print("test_policy_pages_are_served ... passed")


def test_streamlit_profiles_encrypted_and_logs_scrubbed():
    from beta_logger import log_beta_event
    from security.audit_log import write_audit_event
    from student_profile import build_profile, list_profiles, load_profile, save_profile

    email = "jordan.r@example.com"
    profile = build_profile(
        name="Jordan Rivera",
        level="Beginner",
        goals="Pass my GED math retake",
        analogy_preferences="",
        weak_topics_raw="fractions, word problems",
        strong_topics_raw="",
        owner_email=email,
    )
    path = save_profile(profile)

    assert "jordan" not in path.name.lower(), "Profile file names must not reveal who it belongs to."
    on_disk = path.read_text(encoding="utf-8")
    assert "GED" not in on_disk and email not in on_disk, "Profiles must be encrypted at rest."
    assert load_profile("Jordan Rivera").goals == "Pass my GED math retake"
    assert "Jordan Rivera" in list_profiles()

    write_audit_event("profile_access", email, "allowed", f"Opened by {email}", {"owner": email})
    log_beta_event("profile_saved", f"Saved for {email}", {"owner": email})
    assert email not in all_stored_text(), "Logs must never contain an email."
    print("test_streamlit_profiles_encrypted_and_logs_scrubbed ... passed")


def test_streamlit_app_requires_terms():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(REPO_ROOT / "opendoor_beta.py"), default_timeout=60).run()
    assert not app.exception, app.exception
    assert any("Before you start" in header.value for header in app.subheader)
    assert app.button[0].disabled, "Continue must be disabled until the learner agrees."

    app.checkbox[0].check().run()
    app.button[0].click().run()
    assert not app.exception, app.exception
    assert not any("Before you start" in header.value for header in app.subheader)
    print("test_streamlit_app_requires_terms ... passed")


def main():
    try:
        test_terms_must_be_accepted()
        test_email_cannot_be_claimed_twice_or_opened_without_key()
        test_saving_is_off_by_default_and_off_erases()
        test_no_email_at_rest_and_text_is_encrypted()
        test_delete_erases_everything_now()
        test_inactive_learners_are_purged()
        test_policy_pages_are_served()
        test_streamlit_profiles_encrypted_and_logs_scrubbed()
        test_streamlit_app_requires_terms()
        print("\nAll privacy smoke tests passed.")
    finally:
        shutil.rmtree(RUNTIME, ignore_errors=True)


if __name__ == "__main__":
    main()
