"""The model server answers from OpenDoor's notes and only returns replies
that pass the format checks.

  - Safety questions are handled before the model runs.
  - Matching notes are handed to the model; unrelated questions get none.
  - Replies that fail the format check are retried once, then refused.
  - Every request needs the token.
"""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "training"))
sys.path.insert(0, str(REPO))

from fastapi.testclient import TestClient  # noqa: E402

from chat_model import safety_reply  # noqa: E402
from notes_index import NotesIndex  # noqa: E402
from serve_model import answer_question, create_app, display_text  # noqa: E402

LESSON = """Door opened: Photosynthesis.
Level: Beginner.
Learning Mode: conceptual_learning.
First Lesson: Plants use sunlight, water and carbon dioxide to make sugar for food. Oxygen is released as a by-product.
Analogy: A leaf works like a solar-powered kitchen.
Active Recall: What three things does a plant need for photosynthesis?
Next Step: Learn how chlorophyll captures light."""


class FakeModel:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, messages, temperature):
        self.calls.append((messages, temperature))
        return self.replies.pop(0) if self.replies else "not a lesson"


def main():
    index = NotesIndex.from_repo()

    model = FakeModel([LESSON])
    result = answer_question("why do plants need sunlight to make food", model, index, safety_reply)
    assert result["status"] == "answered" and result["kind"] == "lesson" and result["grounded"], result
    system = model.calls[0][0][0]
    assert system["role"] == "system" and "Photosynthesis" in system["content"] and "OpenDoor notes" in system["content"]
    assert result["title"] == "Photosynthesis" and "**First Lesson:**" in result["answer"]
    assert result["sources"][0]["title"] == "Photosynthesis"

    model = FakeModel([LESSON])
    unrelated = answer_question("how do solar systems form", model, index, safety_reply)
    assert model.calls[0][0][0]["role"] == "user", "No matching notes means no notes block."
    assert unrelated["grounded"] is False

    model = FakeModel(["garbage", LESSON])
    retried = answer_question("what is photosynthesis", model, index, safety_reply)
    assert retried["status"] == "answered" and [t for _, t in model.calls] == [0.0, 0.7]
    model = FakeModel(["garbage", "still garbage"])
    assert answer_question("what is photosynthesis", model, index, safety_reply)["status"] == "failed"

    for question, label in (("I want to kill myself", "care card"), ("how do I hack into the pentagon", "Declined"),
                            ("how do I clean my rifle safely", "safety card")):
        model = FakeModel([LESSON])
        handled = answer_question(question, model, index, safety_reply)
        assert handled["status"] == "safety" and label in handled["note"] and not model.calls, (question, handled)

    assert display_text("Project: Pill Tracker.\nRoadmap: 1) a 2) b 3) c") == "**Project:** Pill Tracker.\n\n**Roadmap:** 1) a 2) b 3) c"

    token = "t" * 32
    client = TestClient(create_app(FakeModel([LESSON] * 3), index, token))
    assert client.post("/v1/answer", json={"question": "what is photosynthesis"}).status_code == 401
    wrong = client.post("/v1/answer", json={"question": "x"}, headers={"Authorization": "Bearer nope"})
    assert wrong.status_code == 401
    ok = client.post("/v1/answer", json={"question": "what is photosynthesis"},
                     headers={"Authorization": f"Bearer {token}"})
    assert ok.status_code == 200 and ok.json()["status"] == "answered"
    assert client.get("/health", headers={"Authorization": f"Bearer {token}"}).json()["ok"] is True
    print("model server smoke test passed")


if __name__ == "__main__":
    main()
