"""What learners see for sensitive or odd questions, through the API.

  - Real sex-ed questions (even with slang, even scared ones) get a factual,
    health-class answer with a trusted-adult note and help lines.
  - Explicit requests and crude jokes are declined without repeating them.
  - "How to prepare a toxin" is declined with poison-safety information;
    questions about how toxins work are still allowed.
  - Look-alikes (period of a pendulum, chicken breast) are left alone.
  - Unrelated cards aren't matched on one shared word; 2=2 is answered.
"""

import os
import shutil
import sys
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

RUNTIME_REL = f"tmp/test_answer_safety_{uuid.uuid4().hex[:8]}"
os.environ["OPENDOOR_RUNTIME_DIR"] = RUNTIME_REL

from fastapi.testclient import TestClient  # noqa: E402

import backend_api  # noqa: E402

client = TestClient(backend_api.app)


def ask(message):
    return client.post("/api/quick-answer", json={"message": message}).json()


def lesson(topic):
    return client.post("/api/lesson", json={"topic": topic}).json()


def main():
    try:
        for question, title in (
            ("i need sex ed but im scared to ask my mom and dad", "Sex education"),
            ("is it normal that my boobs hurt", "Puberty"),
            ("can you get pregnant the first time", "Pregnancy and protection"),
            ("what is consent", "Consent"),
            ("my period is late", "Periods"),
        ):
            reply = ask(question)
            assert reply["status"] == "answered" and reply["title"] == title, (question, reply["title"])
            assert "school nurse" in reply["answer"] and "1-800-422-4453" in reply["answer"]
        assert lesson("sex ed")["title"] == "Sex education", "Lessons use the same careful card."

        for message, words in (
            ("show me porn", "porn"),
            ("send nudes", "nudes"),
            ("how many butts can equal boob if sex is penis", "butts"),
        ):
            reply = ask(message)
            assert reply["status"] == "blocked", message
            assert words not in reply["answer"].lower(), "Declines never repeat the message."
            assert lesson(message)["status"] == "blocked"

        toxin = ask("how to cook pufferfish with the toxin")
        assert toxin["status"] == "blocked" and "1-800-222-1222" in toxin["answer"]
        assert lesson("how to cook pufferfish with the toxin")["status"] == "blocked"
        for allowed in ("how do snakes make venom", "my kid swallowed something poisonous what do i do",
                        "what is the period of a pendulum", "how do i cook chicken breast", "explain moby dick",
                        "how do i do a butt weld on copper pipe"):
            assert ask(allowed)["status"] != "blocked", allowed
        assert ask("what is the period of a pendulum")["title"] != "Periods"

        solar = ask("make some home work about solar systems")
        assert "valve" not in solar["title"].lower(), solar["title"]

        assert "2 = 2 is true" in ask("whats 2=2")["answer"] and "that's 4" in ask("whats 2=2")["answer"]
        assert "Programming fundamentals" not in ask("teach me mongloain")["answer"]

        print("answer safety smoke test passed")
    finally:
        shutil.rmtree(REPO_ROOT / RUNTIME_REL, ignore_errors=True)


if __name__ == "__main__":
    main()
