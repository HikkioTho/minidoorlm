"""Serve your trained OpenDoor model so the website can use it.

Runs on the computer with the GPU. For each question it:
  1. runs OpenDoor's safety checks first (care cards, blocked requests, the
     health-class and gun-safety cards), exactly as the website does;
  2. searches OpenDoor's notes, reviewed lessons and imported datasets
     (training/notes_index.py) and hands the best matches to the model, so
     it rephrases checked facts instead of guessing;
  3. checks the reply against the lesson/mentor/clarify format and only
     returns replies that pass (a risky topic without a Safety Note fails),
     retrying once.

    export OPENDOOR_MODEL_TOKEN=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
    python training/serve_model.py --model Qwen/Qwen3-4B-Instruct-2507 \\
        --adapter runs/overnight-20261216/final/adapter

The server listens on this computer only (127.0.0.1:8800). To let the
website reach it, expose that port with a tunnel (see
docs/training_at_scale.md) and set OPENDOOR_MODEL_URL and the same
OPENDOOR_MODEL_TOKEN on Render. Every request must carry the token.

Questions are never written to disk or logs: the log shows only how long
each answer took and whether it passed.
"""

from __future__ import annotations

import argparse
import hmac
import logging
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

TRAINING_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TRAINING_DIR))
sys.path.insert(0, str(TRAINING_DIR.parent))
from pydantic import BaseModel  # noqa: E402

from lesson_schema import parse, validate  # noqa: E402
from notes_index import NotesIndex, grounding_prompt  # noqa: E402

log = logging.getLogger("opendoor.serve")
MAX_QUESTION_CHARS = 1500


class AnswerRequest(BaseModel):
    question: str


def display_text(reply: str) -> str:
    """'Field: value' lines -> '**Field:** value' paragraphs for the website."""
    lines = []
    for line in reply.splitlines():
        match = re.match(r"^\s*([A-Za-z][A-Za-z ']{1,30}):\s*(.*)$", line)
        if match:
            lines.append(f"**{match.group(1).strip()}:** {match.group(2).strip()}")
        elif line.strip():
            lines.append(line.strip())
    return "\n\n".join(lines)


def title_of(reply: str, kind: str) -> str:
    fields = parse(reply)
    if kind == "clarify":
        return "Let's make sure I understand"
    title = fields.get("Door opened") or fields.get("Project") or "OpenDoor"
    return title.rstrip(". ")[:120]


def answer_question(question: str, generate: Callable[[List[Dict], float], str], index: Optional[NotesIndex],
                    safety: Callable[[str], Optional[tuple]]) -> Dict:
    """The whole pipeline, separate from the web server so it can be tested."""
    question = " ".join(str(question or "").split())[:MAX_QUESTION_CHARS]
    if not question:
        return {"status": "failed", "reason": "empty question"}

    handled = safety(question)
    if handled:
        label, text = handled
        title, _, body = text.partition("\n\n")
        return {"status": "safety", "kind": "safety", "title": title, "answer": body or text, "sources": [],
                "note": label}

    matches = index.search(question) if index else []
    system = grounding_prompt(matches)
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": question}]

    for attempt, temperature in enumerate((0.0, 0.7)):
        reply = generate(messages, temperature).strip()
        report = validate(question, reply)
        if report.ok:
            return {
                "status": "answered",
                "kind": report.kind,
                "title": title_of(reply, report.kind),
                "answer": display_text(reply),
                "format_score": report.score,
                "sources": [{"title": m.note.title, "source": m.note.source} for m in matches],
                "grounded": bool(matches),
            }
        log.info("attempt %d failed the format check (%s)", attempt + 1, "; ".join(report.errors)[:200])
    return {"status": "failed", "reason": "no reply passed the format check"}


def create_app(generate: Callable[[List[Dict], float], str], index: Optional[NotesIndex], token: Optional[str],
               safety: Optional[Callable[[str], Optional[tuple]]] = None):
    from fastapi import FastAPI, Header, HTTPException

    if safety is None:
        from chat_model import safety_reply as safety
    lock = threading.Lock()  # one GPU: answer one question at a time
    app = FastAPI(title="OpenDoor model server", docs_url=None, redoc_url=None, openapi_url=None)

    def check_token(authorization: Optional[str]) -> None:
        if token is None:
            return
        given = (authorization or "").removeprefix("Bearer ").strip()
        if not hmac.compare_digest(given.encode(), token.encode()):
            raise HTTPException(status_code=401, detail="Missing or wrong token.")

    @app.get("/health")
    def health(authorization: Optional[str] = Header(default=None)):
        check_token(authorization)
        return {"ok": True, "notes": len(index.notes) if index else 0}

    @app.post("/v1/answer")
    def answer(payload: AnswerRequest, authorization: Optional[str] = Header(default=None)):
        check_token(authorization)
        started = time.time()
        with lock:
            result = answer_question(payload.question, generate, index, safety)
        log.info("%s in %.1fs", result["status"], time.time() - started)
        return result

    return app


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, help="Base model (with --adapter) or a merged model folder.")
    parser.add_argument("--adapter", help="LoRA adapter folder. Recommended: merging can round away training.")
    parser.add_argument("--load-in-4bit", action="store_true")
    parser.add_argument("--host", default="127.0.0.1",
                        help="Keep 127.0.0.1 and use a tunnel; 0.0.0.0 exposes it to your whole network.")
    parser.add_argument("--port", type=int, default=8800)
    parser.add_argument("--max-new-tokens", type=int, default=500)
    parser.add_argument("--no-notes", action="store_true", help="Answer without searching the notes.")
    parser.add_argument("--no-token", action="store_true", help="Only for trying it on this computer.")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    token = os.getenv("OPENDOOR_MODEL_TOKEN", "").strip() or None
    if token is None and not args.no_token:
        raise SystemExit("Set OPENDOOR_MODEL_TOKEN first (see the top of this file), or use --no-token to try it "
                         "on this computer only.")
    if args.no_token and args.host != "127.0.0.1":
        raise SystemExit("--no-token only works with --host 127.0.0.1.")
    if token and len(token) < 24:
        raise SystemExit("OPENDOOR_MODEL_TOKEN is too short; use at least 24 random characters.")

    import torch
    import uvicorn
    import model_io

    print(f"Loading {args.model}{' + ' + args.adapter if args.adapter else ''}...")
    model, tokenizer, device = model_io.load(args.model, args.adapter, args.load_in_4bit)
    index = None if args.no_notes else NotesIndex.from_repo()
    if index:
        print(f"Searching {len(index.notes)} notes, reviewed lessons and dataset answers.")

    def generate(messages: List[Dict], temperature: float) -> str:
        return model_io.generate(model, tokenizer, device, [messages], max_new_tokens=args.max_new_tokens,
                                 temperature=temperature)[0][0]

    app = create_app(generate, index, token)
    print(f"Serving on http://{args.host}:{args.port} (questions are not logged).")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
