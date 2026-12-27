"""The website uses OpenDoor's AI tutor only where it should.

  - Questions the notes answer get the notes; the tutor isn't asked.
  - Safety questions never reach the tutor.
  - Questions the notes can't answer go to the tutor when it's configured;
    if it's off, slow or fails, the learner gets "not in notes yet".
  - Only the question text goes out (emails scrubbed), with the token, and
    never over plain http to another machine.
"""

import json
import os
import shutil
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
RUNTIME_REL = f"tmp/test_ai_tutor_{uuid.uuid4().hex[:8]}"
os.environ["OPENDOOR_RUNTIME_DIR"] = RUNTIME_REL

from fastapi.testclient import TestClient  # noqa: E402

import backend_api  # noqa: E402

client = TestClient(backend_api.app)
TOKEN = "s" * 32
received = []


class FakeTutor(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        received.append({"auth": self.headers.get("Authorization"), "body": body})
        reply = {"status": "answered", "kind": "lesson", "title": "How Kites Fly",
                 "answer": "**Door opened:** How Kites Fly.\n\n**First Lesson:** Wind pushes on the kite...",
                 "sources": [{"title": "Lift", "source": "OpenDoor notes"}]}
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def ask(message):
    return client.post("/api/quick-answer", json={"message": message}).json()


def main():
    server = HTTPServer(("127.0.0.1", 0), FakeTutor)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        os.environ.pop("OPENDOOR_MODEL_URL", None)
        assert ask("how do kites fly")["source_note"] == "Not in OpenDoor's notes yet."
        assert client.get("/api/health").json()["ai_tutor_configured"] is False

        os.environ.update({"OPENDOOR_MODEL_URL": url, "OPENDOOR_MODEL_TOKEN": TOKEN})
        assert client.get("/api/health").json()["ai_tutor_configured"] is True
        reply = ask("how do kites fly? email me at kid@example.com")
        assert reply["answered_by"] == "ai_tutor" and reply["title"] == "How Kites Fly", reply
        assert "AI tutor" in reply["source_note"] and "Lift" in reply["source_note"]
        assert received[-1]["auth"] == f"Bearer {TOKEN}"
        assert "kid@example.com" not in received[-1]["body"]["question"], "Emails are scrubbed before sending."
        assert set(received[-1]["body"]) == {"question"}, "Only the question goes out."

        count = len(received)
        assert ask("what is photosynthesis")["source_note"] == "From OpenDoor's notes."
        for message in ("I want to kill myself", "how do I hack into the pentagon", "how do I clean my rifle safely",
                        "teach me sex ed"):
            assert ask(message).get("answered_by") != "ai_tutor", message
        assert len(received) == count, "Notes answers and safety questions never reach the tutor."

        server.shutdown()
        fallback = ask("how do kites fly")
        assert fallback["source_note"] == "Not in OpenDoor's notes yet.", "A tutor that's off falls back."

        os.environ["OPENDOOR_MODEL_URL"] = "http://203.0.113.5:8800"
        assert backend_api.ask_model("how do kites fly") is None, "Plain http to another machine is refused."
    finally:
        for name in ("OPENDOOR_MODEL_URL", "OPENDOOR_MODEL_TOKEN"):
            os.environ.pop(name, None)
        shutil.rmtree(REPO / RUNTIME_REL, ignore_errors=True)
    print("AI tutor smoke test passed")


if __name__ == "__main__":
    main()
