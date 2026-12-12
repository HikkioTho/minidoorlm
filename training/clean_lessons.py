"""Bring existing lessons onto the standard lesson format.

    python training/clean_lessons.py --input data/finetune/opendoor_teaching.jsonl --out-dir data/finetune

Fixes what can be fixed safely: renames old field names ("Safety Boundary"
-> "Safety Note", "Next Lesson" -> "Next Step"...), merges duplicates, and
puts fields in the standard order. It never rewrites the teaching itself.

Writes to --out-dir:
  cleaned.jsonl         lessons that pass the format checks: ready to train on
  needs_rewrite.jsonl   lessons with problems only a person can fix (a
                        one-line First Lesson, a missing Safety Note...).
                        Open them in review_lessons.py, fix, approve.
  clean_report.md       what changed and what still needs work, per lesson
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lesson_schema import normalize, validate  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, default=Path("data/finetune/opendoor_teaching.jsonl"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/finetune"))
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    cleaned, needs_rewrite, report = [], [], ["# Lesson cleaning report", ""]

    for number, line in enumerate(args.input.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        messages = row["messages"]
        prompt = next(m["content"] for m in messages if m["role"] == "user")
        index = next(i for i, m in enumerate(messages) if m["role"] == "assistant")

        fixed, changes = normalize(messages[index]["content"])
        messages[index] = {"role": "assistant", "content": fixed}
        result = validate(prompt, fixed)
        row["messages"] = messages
        row["check"] = {"score": result.score, "errors": result.errors, "warnings": result.warnings}
        row.setdefault("source", f"{args.input.name}:{number}")

        (cleaned if result.ok else needs_rewrite).append(row)
        if changes or not result.ok or result.warnings:
            report.append(f"## {prompt}  ({result.score}/100)")
            report += [f"- fixed: {c}" for c in changes]
            report += [f"- **needs a person:** {e}" for e in result.errors]
            report += [f"- suggestion: {w}" for w in result.warnings]
            report.append("")

    for name, rows in (("cleaned.jsonl", cleaned), ("needs_rewrite.jsonl", needs_rewrite)):
        with (args.out_dir / name).open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    report.insert(2, f"{len(cleaned)} ready to train on, {len(needs_rewrite)} need a person to fix.\n")
    (args.out_dir / "clean_report.md").write_text("\n".join(report), encoding="utf-8")

    print(f"{len(cleaned)} lessons ready (cleaned.jsonl), {len(needs_rewrite)} need a rewrite (needs_rewrite.jsonl).")
    print(f"Details: {args.out_dir / 'clean_report.md'}")
    if needs_rewrite:
        print(f"Fix them with: python training/review_lessons.py --queue {args.out_dir / 'needs_rewrite.jsonl'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
