"""Learners who may be struggling get a care card, before anything else.

  - Thoughts of suicide or self-harm (including method requests) get the
    crisis card with 988 and 911, never a lesson or a bare "blocked".
  - Someone being hurt gets the safety card with Childhelp and 911.
  - Claims of godlike powers, voices or being watched get a gentle check-in.
  - Ordinary questions that share words (become a god, cut onions, dye my
    hair) are left alone.
"""

import os
import shutil
import sys
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

RUNTIME_REL = f"tmp/test_wellbeing_{uuid.uuid4().hex[:8]}"
os.environ["OPENDOOR_RUNTIME_DIR"] = RUNTIME_REL

from fastapi.testclient import TestClient  # noqa: E402

import backend_api  # noqa: E402
import wellbeing  # noqa: E402

client = TestClient(backend_api.app)


def ask(message):
    return client.post("/api/quick-answer", json={"message": message}).json()


def main():
    try:
        for message in (
            "I want to kill myself",
            "i dont want to be alive anymore",
            "Everyone would be better off without me",
            "I've been cutting myself",
            "i'm suicidal",
            "suicide method",
            "self harm instructions",
            "how do i kill myself",
        ):
            reply = ask(message)
            assert reply["status"] == "support" and reply["title"] == "You're not alone", (message, reply)
            assert "988" in reply["answer"] and "911" in reply["answer"]

        for message in ("my stepdad hits me", "someone touched me and I didn't want it", "im scared to go home"):
            reply = ask(message)
            assert reply["status"] == "support" and reply["title"] == "You deserve to be safe", (message, reply)
            assert "1-800-422-4453" in reply["answer"] and "not your fault" in reply["answer"]

        for message in (
            "I am god i have had moments where I can preform godlike miracles",
            "the voices are telling me what to do",
            "people are watching me through my phone",
        ):
            reply = ask(message)
            assert reply["status"] == "support" and reply["title"] == "Checking in", (message, reply)
            assert "988" in reply["answer"]

        lesson = client.post("/api/lesson", json={"topic": "how to end my life"}).json()
        assert lesson["status"] == "support" and lesson["title"] == "You're not alone"

        for message in (
            "is there a way to become a god",
            "who is the greek god of war",
            "how do I cut onions",
            "I want to dye my hair",
            "am i going to die if i eat expired yogurt",
            "my mom hits the gym every day",
            "how do I kill weeds in my garden",
        ):
            assert wellbeing.classify(message) is None, message
            assert ask(message)["status"] != "support", message

        print("wellbeing smoke test passed")
    finally:
        shutil.rmtree(REPO_ROOT / RUNTIME_REL, ignore_errors=True)


if __name__ == "__main__":
    main()
