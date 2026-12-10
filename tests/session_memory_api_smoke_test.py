"""Regression test for handoff section 31's session loop:

    start session -> send message -> receive response -> close session
    -> start new session -> recover memory snapshot

This exercises session_memory.py the way backend_api.py's
/api/home and /api/session/close endpoints use it, without needing a
running server. Runtime files are written to a temp directory so this
never touches real learner data.
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

TEMP_RUNTIME_DIR = tempfile.mkdtemp(prefix="opendoor_session_memory_test_")
os.environ["OPENDOOR_RUNTIME_DIR"] = TEMP_RUNTIME_DIR

from session_memory import (  # noqa: E402  (must import after env var is set)
    build_resume_message,
    load_latest_snapshot_for_user,
    save_session_snapshot_for_user,
)


def main():
    try:
        user_a = "learner_a@example.local"
        user_b = "learner_b@example.local"

        # New user, no snapshot yet: /api/home should say so honestly.
        assert load_latest_snapshot_for_user(user_a) is None
        assert "No previous session yet" in build_resume_message(None)

        # Session 1 for user A.
        save_session_snapshot_for_user(
            user_email=user_a,
            active_topic="Python functions",
            last_summary="Understood parameters, return values still shaky.",
            weak_spots=["return values"],
            strong_spots=["parameters"],
            recent_events=["user: what are return values?"],
            next_best_action="review return values",
        )

        # A different user must never see user A's snapshot (the bug the
        # original load_latest_snapshot() had before it was scoped).
        assert load_latest_snapshot_for_user(user_b) is None

        # Fresh session for user A should resume correctly.
        snapshot = load_latest_snapshot_for_user(user_a)
        assert snapshot is not None
        assert snapshot.active_topic == "Python functions"
        assert snapshot.weak_spots == ["return values"]

        resume_message = build_resume_message(snapshot)
        assert "Python functions" in resume_message
        assert "return values" in resume_message
        assert "review return values" in resume_message

        # A second, later snapshot for the same user must become the
        # "latest" one (session boundaries move forward, not sideways).
        save_session_snapshot_for_user(
            user_email=user_a,
            active_topic="Python classes",
            last_summary="Started classes.",
            next_best_action="build a small class exercise",
        )
        latest = load_latest_snapshot_for_user(user_a)
        assert latest.active_topic == "Python classes"

        print("session memory API smoke test passed")
    finally:
        shutil.rmtree(TEMP_RUNTIME_DIR, ignore_errors=True)


if __name__ == "__main__":
    main()
