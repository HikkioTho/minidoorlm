import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from security.access_control import can_view_admin_page, can_view_profile, is_admin_user
from security.audit_log import write_audit_event
from security.profile_privacy import redact_profile_for_public


def reset_env():
    os.environ.pop("OPENDOOR_ADMIN_EMAILS", None)
    os.environ.pop("OPENDOOR_LOCAL_ADMIN", None)
    os.environ["OPENDOOR_RUNTIME_DIR"] = "runtime/test_security_smoke"


def main():
    reset_env()
    os.environ["OPENDOOR_ADMIN_EMAILS"] = "admin@example.com"

    assert not can_view_profile("learner@example.com", "other@example.com")
    assert can_view_profile("admin@example.com", "other@example.com")
    assert not can_view_admin_page("unknown@example.com")

    os.environ["OPENDOOR_LOCAL_ADMIN"] = "1"
    assert is_admin_user("local@example.com")
    os.environ.pop("OPENDOOR_LOCAL_ADMIN", None)

    log_path = write_audit_event(
        event_type="smoke_test",
        actor="learner@example.com",
        status="allowed",
        message="Security smoke test event.",
        metadata={"secret_token": "should be redacted"},
    )
    assert log_path.exists()
    last_line = log_path.read_text(encoding="utf-8").strip().splitlines()[-1]
    payload = json.loads(last_line)
    assert payload["metadata"]["secret_token"] == "[redacted]"

    profile = {
        "name": "Learner",
        "level": "Beginner",
        "goals": "private goal",
        "weak_topics": ["algebra"],
        "strong_topics": ["hands-on work"],
        "analogy_preferences": "cars",
        "raw_notes": "private note",
        "file_paths": ["runtime/profiles/learner.json"],
        "uploaded_source_names": ["private.pdf"],
    }
    redacted = redact_profile_for_public(profile)
    assert redacted["goals"] == "[private]"
    assert redacted["weak_topics"] == "[private]"
    assert redacted["strong_topics"] == "[private]"
    assert redacted["analogy_preferences"] == "[private]"
    assert redacted["raw_notes"] == "[private]"
    assert redacted["file_paths"] == "[private]"
    assert redacted["uploaded_source_names"] == "[private]"

    print("security smoke tests passed")


if __name__ == "__main__":
    main()
