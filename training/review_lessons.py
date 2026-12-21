"""Review drafted or flagged lessons one by one, in the terminal.

    python training/review_lessons.py --queue data/finetune/drafts.jsonl --reviewer "Matthew"
    python training/review_lessons.py --queue data/finetune/needs_rewrite.jsonl --reviewer "Matthew"

For each pending lesson you see the learner's question, the lesson, and
what the format checks found. Then:

    a  approve  (refused while it still has errors: fix them first)
    e  edit the lesson in your text editor ($EDITOR, else nano or vi)
    p  edit the learner's question
    r  reject (with an optional reason)
    s  skip for now
    q  save and quit

Approved lessons go to --approved (default data/finetune/approved.jsonl)
with who approved them, when, and whether they were edited. Progress is
saved after every decision, so you can stop and come back any time.

Check facts against a trusted source before approving. The checks only
see the format, not whether the teaching is true.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lesson_schema import validate  # noqa: E402

BOLD, RED, YELLOW, GREEN, DIM, RESET = "\033[1m", "\033[31m", "\033[33m", "\033[32m", "\033[2m", "\033[0m"


def color(text: str, code: str) -> str:
    return f"{code}{text}{RESET}" if sys.stdout.isatty() else text


def load_rows(path: Path) -> List[Dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def save_rows(path: Path, rows: List[Dict]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.replace(temporary, path)


def prompt_of(row: Dict) -> str:
    return next(m["content"] for m in row["messages"] if m["role"] == "user")


def response_of(row: Dict) -> str:
    return next(m["content"] for m in row["messages"] if m["role"] == "assistant")


def question_changed(row: Dict) -> bool:
    original = row.get("provenance", {}).get("original_prompt")
    return bool(original) and original != prompt_of(row)


def set_message(row: Dict, role: str, content: str) -> None:
    for message in row["messages"]:
        if message["role"] == role:
            message["content"] = content
            return


def editor_command() -> List[str]:
    for candidate in (os.environ.get("VISUAL"), os.environ.get("EDITOR"), "nano", "vi"):
        if candidate and shutil.which(candidate.split()[0]):
            return candidate.split()
    return []


def edit_text(text: str) -> str:
    command = editor_command()
    if not command:
        print("No text editor found. Type the new lesson, then a line with just '.':")
        lines = []
        for line in sys.stdin:
            if line.rstrip("\n") == ".":
                break
            lines.append(line.rstrip("\n"))
        return "\n".join(lines).strip() or text

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as handle:
        handle.write(text + "\n")
        path = handle.name
    try:
        subprocess.call([*command, path])
        return Path(path).read_text(encoding="utf-8").strip() or text
    finally:
        os.unlink(path)


def show(row: Dict, index: int, total: int) -> None:
    report = validate(prompt_of(row), response_of(row), expect=row.get("kind"))
    print("\n" + "=" * 72)
    source = row.get("provenance", {}).get("drafted_by") or row.get("source", "")
    print(color(f"[{index}/{total}] {row.get('kind', 'lesson')}  ·  {source}", DIM))
    print(color("Learner: ", BOLD) + prompt_of(row))
    print("-" * 72)
    print(response_of(row))
    print("-" * 72)
    reference = row.get("provenance", {}).get("reference")
    if reference:
        answer = " ".join(reference.get("answer", "").split())
        shown = answer if len(answer) <= 600 else answer[:600] + "..."
        print(color(f"Reference answer ({reference.get('dataset')}, {reference.get('license')}): "
                    "does the draft agree with it?", DIM))
        print(color(f"    {shown}", DIM))
    critique = row.get("critique")
    if critique and critique.get("flagged"):
        print(color("Fact-check flagged (a hint, not a verdict; check against a trusted source):", YELLOW))
        for line in critique.get("text", "").splitlines():
            print(color(f"    {line}", YELLOW))
    elif critique:
        print(color("Fact-check: nothing flagged (still check the facts yourself).", DIM))
    if report.ok:
        print(color(f"Format OK ({report.score}/100)", GREEN))
    for error in report.errors:
        print(color(f"  ERROR  {error}", RED))
    for warning in report.warnings:
        print(color(f"  note   {warning}", YELLOW))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--queue", type=Path, required=True, help="Drafts or needs_rewrite file.")
    parser.add_argument("--approved", type=Path, default=Path("data/finetune/approved.jsonl"))
    parser.add_argument("--reviewer", required=True, help="Your name, recorded with each approval.")
    args = parser.parse_args()

    rows = load_rows(args.queue)
    pending = [i for i, r in enumerate(rows) if r.get("status", "pending") == "pending"]
    # Flagged drafts first: they need the most attention while you're fresh.
    pending.sort(key=lambda i: not rows[i].get("critique", {}).get("flagged", False))
    if not pending:
        print("Nothing pending in this queue.")
        return 0
    print(f"{len(pending)} lesson(s) to review. Commands: a approve, e edit, p edit question, r reject, s skip, q quit.")

    args.approved.parent.mkdir(parents=True, exist_ok=True)
    approved = rejected = 0

    for position, index in enumerate(pending, 1):
        row = rows[index]
        original = response_of(row)
        while True:
            show(row, position, len(pending))
            same_topic = sum(1 for r in rows if r.get("status") == "approved"
                             and r.get("topic_key") and r.get("topic_key") == row.get("topic_key")
                             and r.get("kind") == row.get("kind"))
            if same_topic:
                print(color(f"Already approved for this topic: {same_topic}. One or two per topic is plenty; "
                            "only the best are used in training.", YELLOW))
            if question_changed(row) and response_of(row) == original:
                print(color("You changed the question. The answer above was written for the old one: "
                            "press e to rewrite it so it answers the new question.", YELLOW))
            print("[a]pprove  [e]dit  [p] edit question  [r]eject  [s]kip  [q]uit > ", end="", flush=True)
            choice = sys.stdin.readline()
            if not choice:  # end of input
                choice = "q"
            choice = choice.strip().lower()[:1]

            if choice == "e":
                set_message(row, "assistant", edit_text(response_of(row)))
                continue
            if choice == "p":
                print("New question: ", end="", flush=True)
                new_prompt = sys.stdin.readline().strip()
                if new_prompt and new_prompt != prompt_of(row):
                    row.setdefault("provenance", {}).setdefault("original_prompt", prompt_of(row))
                    set_message(row, "user", new_prompt)
                continue
            if choice == "a":
                report = validate(prompt_of(row), response_of(row), expect=row.get("kind"))
                if not report.ok:
                    print(color("Can't approve yet: fix the errors above first (e to edit).", RED))
                    continue
                if question_changed(row) and response_of(row) == original:
                    print(color("Can't approve yet: you changed the question, so rewrite the answer to match it "
                                "(e to edit), or reject it (r).", RED))
                    continue
                row["status"] = "approved"
                provenance = row.setdefault("provenance", {})
                provenance.update({
                    "reviewed": True,
                    "reviewed_by": args.reviewer,
                    "reviewed_at": datetime.now(timezone.utc).isoformat(),
                    "edited": response_of(row) != original,
                })
                row["check"] = {"score": report.score, "errors": report.errors, "warnings": report.warnings}
                with args.approved.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                approved += 1
                print(color("Approved.", GREEN))
                break
            if choice == "r":
                print("Reason (optional): ", end="", flush=True)
                row["status"] = "rejected"
                row.setdefault("provenance", {}).update({
                    "reviewed": True, "reviewed_by": args.reviewer,
                    "reviewed_at": datetime.now(timezone.utc).isoformat(),
                    "reject_reason": sys.stdin.readline().strip(),
                })
                rejected += 1
                break
            if choice == "s":
                break
            if choice == "q":
                save_rows(args.queue, rows)
                print(f"\nSaved. {approved} approved, {rejected} rejected this session.")
                return 0
            print("Use a, e, p, r, s or q.")

        save_rows(args.queue, rows)

    left = sum(1 for r in rows if r.get("status", "pending") == "pending")
    print(f"\nDone. {approved} approved, {rejected} rejected this session; {left} still pending.")
    print(f"Approved lessons are in {args.approved}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
