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
  4. One lesson per question: duplicates keep the higher-scoring version;
     on a tie, the later --include file wins (so approved rewrites replace
     the originals).

Writes the training file (one conversation per line, ready for
finetune_open_model.py) and a .manifest.json next to it: counts, sources,
what was dropped and why.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

TRAINING_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TRAINING_DIR))
sys.path.insert(0, str(TRAINING_DIR.parent))
from draft_lessons import eval_prompts, normalize_prompt, overlaps_eval  # noqa: E402
from lesson_schema import needs_safety_note, validate  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--include", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, default=Path("data/finetune/train_set.jsonl"))
    parser.add_argument("--eval-questions", type=Path, default=TRAINING_DIR / "eval_questions.json")
    parser.add_argument("--min-score", type=int, default=70)
    args = parser.parse_args()

    eval_set = eval_prompts(args.eval_questions)
    best = {}  # normalized prompt -> (score, order, row, source)
    dropped = Counter()
    order = 0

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

            messages = [m for m in row["messages"] if m["role"] in ("user", "assistant")]
            prompt = next((m["content"] for m in messages if m["role"] == "user"), "")
            response = next((m["content"] for m in messages if m["role"] == "assistant"), "")
            report = validate(prompt, response, expect=row.get("kind"))
            if not report.ok or report.score < args.min_score:
                dropped["fails format checks"] += 1
                continue

            key = normalize_prompt(prompt)
            if key in eval_set or overlaps_eval(prompt, eval_set):
                dropped["matches a test question"] += 1
                continue

            candidate = (report.score, order, {"messages": messages}, path.name, report.kind,
                         bool(provenance.get("reviewed")), needs_safety_note(prompt, response))
            current = best.get(key)
            if current is None or (candidate[0], candidate[1]) >= (current[0], current[1]):
                if current is not None:
                    dropped["duplicate question (kept better one)"] += 1
                best[key] = candidate
            else:
                dropped["duplicate question (kept better one)"] += 1

    rows = sorted(best.values(), key=lambda c: c[1])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as handle:
        for _, _, row, _, _, _, _ in rows:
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
        "inputs": [str(p) for p in args.include],
    }
    manifest_path = args.out.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"{len(rows)} examples -> {args.out}")
    print(f"  kinds: {manifest['by_kind']}  ·  sources: {manifest['by_source']}  ·  safety topics: {manifest['safety_topics']}")
    if dropped:
        print("  dropped: " + ", ".join(f"{reason} {count}" for reason, count in dropped.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
