"""Assemble the final fine-tuning set from reviewed lessons.

    python training/build_finetune_set.py \\
        --include data/finetune/cleaned.jsonl data/finetune/approved.jsonl \\
        --out data/finetune/train_set.jsonl

Rules, in order:
  1. Never unreviewed drafts: a drafted lesson must have been approved by a
     person in review_lessons.py.
  2. Must pass the lesson format checks now (re-checked, not trusted).
  3. Never a test question: anything matching eval_questions.json is
     dropped, so evaluation scores stay honest.
  4. The question and answer must still match: a draft whose question was
     changed in review without rewriting the answer is dropped.
  5. One lesson per question: duplicates keep the higher-scoring version;
     on a tie, the later --include file wins (so approved rewrites replace
     the originals).
  6. At most --max-per-topic drafted lessons per topic (and one clarify),
     preferring ones a reviewer edited, then the highest scores, so a topic
     approved five times doesn't count five times.

Safety Notes that name no real risk on a topic that doesn't need one
("Safety Note: None.", "Always respect others during auditions") are
removed: keeping them teaches the model to add a note to every lesson.

Writes the training file (one conversation per line, ready for
finetune_open_model.py) and a .manifest.json next to it: counts, sources,
what was dropped and why.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

TRAINING_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TRAINING_DIR))
sys.path.insert(0, str(TRAINING_DIR.parent))
from draft_lessons import eval_prompts, normalize_prompt, overlaps_eval  # noqa: E402
from lesson_schema import needs_safety_note, unneeded_safety_note, validate  # noqa: E402


EMPTY_SAFETY_NOTE = re.compile(r"^[ \t]*Safety Note:[ \t]*(none|n/?a|not applicable|not needed|no safety note( needed)?)"
                               r"[ \t.]*$\n?", re.IGNORECASE | re.MULTILINE)
CLARIFY_LINE = re.compile(r"^\s*Clarify:(.*)$", re.MULTILINE)


SAFETY_NOTE_LINE = re.compile(r"^[ \t]*Safety Note:.*$\n?", re.MULTILINE)


def strip_empty_safety_note(response: str) -> str:
    return EMPTY_SAFETY_NOTE.sub("", response).rstrip()


def strip_unneeded_safety_note(prompt: str, response: str) -> tuple[str, bool]:
    if unneeded_safety_note(prompt, response):
        return SAFETY_NOTE_LINE.sub("", response).rstrip(), True
    return response, False


def answer_matches_question(row: dict, prompt: str, response: str) -> bool:
    """Catch drafts whose question was changed in review but whose answer wasn't."""
    provenance = row.get("provenance", {})
    if not provenance.get("drafted_by") or provenance.get("edited"):
        return True
    original = provenance.get("original_prompt")
    if original:
        return normalize_prompt(original) == normalize_prompt(prompt)
    # Approved before original_prompt was recorded: drafted questions always
    # name the topic (lessons) or are quoted in the reply (clarify).
    if row.get("kind") == "clarify":
        clarify_line = CLARIFY_LINE.search(response)
        return bool(clarify_line) and normalize_prompt(prompt) in normalize_prompt(clarify_line.group(1))
    topic_key = row.get("topic_key")
    return not topic_key or topic_key in normalize_prompt(prompt)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--include", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, default=Path("data/finetune/train_set.jsonl"))
    parser.add_argument("--eval-questions", type=Path, default=TRAINING_DIR / "eval_questions.json")
    parser.add_argument("--min-score", type=int, default=70)
    parser.add_argument("--max-per-topic", type=int, default=2,
                        help="Most drafted lessons kept per topic (clarify examples: 1). 0 = no limit.")
    args = parser.parse_args()

    eval_set = eval_prompts(args.eval_questions)
    best = {}  # normalized prompt -> (score, order, row, source)
    dropped = Counter()
    order = 0
    notes_removed = 0

    for path in args.include:
        if not path.exists():
            raise SystemExit(f"Not found: {path}")
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            order += 1
            row = json.loads(line)
            provenance = row.get("provenance", {})
            status = row.get("status")

            if provenance.get("drafted_by") and not provenance.get("reviewed"):
                dropped["unreviewed draft"] += 1
                continue
            if status and status != "approved":
                dropped[f"status {status}"] += 1
                continue

            messages = [dict(m) for m in row["messages"] if m["role"] in ("user", "assistant")]
            for message in messages:
                if message["role"] == "assistant":
                    message["content"] = strip_empty_safety_note(message["content"])
            prompt = next((m["content"] for m in messages if m["role"] == "user"), "")
            for message in messages:
                if message["role"] == "assistant":
                    message["content"], removed = strip_unneeded_safety_note(prompt, message["content"])
                    if removed:
                        notes_removed += 1
            response = next((m["content"] for m in messages if m["role"] == "assistant"), "")
            if not answer_matches_question(row, prompt, response):
                dropped["question changed but answer not rewritten"] += 1
                continue
            report = validate(prompt, response, expect=row.get("kind"))
            if not report.ok or report.score < args.min_score:
                dropped["fails format checks"] += 1
                continue

            key = normalize_prompt(prompt)
            if key in eval_set or overlaps_eval(prompt, eval_set):
                dropped["matches a test question"] += 1
                continue

            candidate = (report.score, order, {"messages": messages}, path.name, report.kind,
                         bool(provenance.get("reviewed")), needs_safety_note(prompt, response),
                         row.get("topic_key") if provenance.get("drafted_by") else None,
                         bool(provenance.get("edited")))
            current = best.get(key)
            if current is None or (candidate[0], candidate[1]) >= (current[0], current[1]):
                if current is not None:
                    dropped["duplicate question (kept better one)"] += 1
                best[key] = candidate
            else:
                dropped["duplicate question (kept better one)"] += 1

    kept = []
    by_topic = {}
    for candidate in best.values():
        topic_key = candidate[7]
        if topic_key and args.max_per_topic:
            by_topic.setdefault((topic_key, candidate[4]), []).append(candidate)
        else:
            kept.append(candidate)
    for (_, kind), group in by_topic.items():
        group.sort(key=lambda c: (c[8], c[0], c[1]), reverse=True)  # edited, score, later
        limit = 1 if kind == "clarify" else args.max_per_topic
        kept.extend(group[:limit])
        if len(group) > limit:
            dropped["over the per-topic limit"] += len(group) - limit

    rows = sorted(kept, key=lambda c: c[1])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as handle:
        for _, _, row, *_ in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    manifest = {
        "built_at": datetime.now(timezone.utc).isoformat(),
        "examples": len(rows),
        "by_source": dict(Counter(c[3] for c in rows)),
        "by_kind": dict(Counter(c[4] for c in rows)),
        "human_reviewed": sum(1 for c in rows if c[5]),
        "safety_topics": sum(1 for c in rows if c[6]),
        "average_score": round(sum(c[0] for c in rows) / len(rows), 1) if rows else 0,
        "dropped": dict(dropped),
        "unneeded_safety_notes_removed": notes_removed,
        "inputs": [str(p) for p in args.include],
    }
    manifest_path = args.out.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"{len(rows)} examples -> {args.out}")
    print(f"  kinds: {manifest['by_kind']}  ·  sources: {manifest['by_source']}  ·  safety topics: {manifest['safety_topics']}")
    if notes_removed:
        print(f"  removed {notes_removed} Safety Note(s) that named no real risk")
    if dropped:
        print("  dropped: " + ", ".join(f"{reason} {count}" for reason, count in dropped.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
