"""Quick answers must not pretend: a question about a topic OpenDoor has no
notes on gets an honest "not yet", never a card about a different topic
that happens to share a generic word like "start". Real topics still match,
and internal retrieval notes never appear in the learner's answer."""

import os
import shutil
import sys
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

RUNTIME_REL = f"tmp/test_quick_answer_{uuid.uuid4().hex[:8]}"
os.environ["OPENDOOR_RUNTIME_DIR"] = RUNTIME_REL

from fastapi.testclient import TestClient  # noqa: E402

import backend_api  # noqa: E402
from learning_search import score_text  # noqa: E402
from quick_answer_engine import build_quick_answer  # noqa: E402

HONEST = {"unknown_quick_answer", "clarification"}


def main():
    try:
        for question in ("how do i start skiing", "how do I learn to swim", "start", "help me get started"):
            answer = build_quick_answer(question)
            assert answer.answer_type in HONEST, (question, answer.answer_type, answer.title)

        for question, title in (
            ("how do i start plumbing", "plumbing"),
            ("what is cidr", "cidr"),
            ("teach me ohms law", "ohm"),
            ("explain spaced repetition", "spaced repetition"),
            ("how do i start conlanging", "conlang"),
        ):
            answer = build_quick_answer(question)
            assert title in answer.title.lower(), (question, answer.title)

        assert score_text("how do i start skiing", "Start with the sound system") == 0.0
        assert score_text("what is cidr", "CIDR notation") > 0

        reply = TestClient(backend_api.app).post("/api/quick-answer", json={"message": "how do i start skiing"}).json()
        assert "Conlanging" not in reply["answer"]
        assert "conversation context" not in reply["answer"].lower() and ".jsonl" not in reply["answer"]
        assert "conversation_context" not in reply

        print("quick answer matching smoke test passed")
    finally:
        shutil.rmtree(REPO_ROOT / RUNTIME_REL, ignore_errors=True)


if __name__ == "__main__":
    main()
