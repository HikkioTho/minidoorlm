"""Have a model re-read each pending draft and flag possible problems.

    python training/critique_drafts.py --model Qwen/Qwen3-4B-Instruct-2507 --drafts data/finetune/drafts.jsonl

For every pending draft without a critique yet, the model checks for
factual errors, unsafe or missing safety advice, and anything unsuitable
for learners aged 13+. The answer is stored on the draft and shown in
review_lessons.py, so a reviewer knows where to look first.

A critique is a hint, not a verdict: the same kind of model wrote the
draft, so it misses things and sometimes flags correct facts. A person
still checks every lesson. Progress is saved after each batch.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

CRITIC_PROMPT = (
    "You are a careful fact-checker for a teaching app used by learners aged 13 and up. "
    "Check the lesson below. Look for: factual errors; advice that could hurt someone; "
    "missing safety precautions on a risky activity; anything unsuitable for teenagers; "
    "and teaching so vague it says nothing. Reply with exactly 'OK' if you find no problems. "
    "Otherwise reply with a short list, one problem per line, each starting with '- ', "
    "quoting the part that's wrong and saying what's right."
)


def save(path: Path, rows) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.replace(temporary, path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True)
    parser.add_argument("--drafts", type=Path, default=Path("data/finetune/drafts.jsonl"))
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--max-new-tokens", type=int, default=250)
    parser.add_argument("--load-in-4bit", action="store_true")
    args = parser.parse_args()

    if not args.drafts.exists():
        raise SystemExit(f"No drafts file at {args.drafts}.")
    rows = [json.loads(line) for line in args.drafts.read_text(encoding="utf-8").splitlines() if line.strip()]
    todo = [i for i, r in enumerate(rows) if r.get("status", "pending") == "pending" and "critique" not in r]
    if not todo:
        print("Every pending draft already has a critique.")
        return 0

    import model_io

    print(f"Loading {args.model} to critique {len(todo)} drafts...")
    model, tokenizer, device = model_io.load(args.model, load_in_4bit=args.load_in_4bit)

    flagged = 0
    for start in range(0, len(todo), args.batch_size):
        batch = todo[start:start + args.batch_size]
        conversations = []
        for index in batch:
            messages = rows[index]["messages"]
            question = next(m["content"] for m in messages if m["role"] == "user")
            lesson = next(m["content"] for m in messages if m["role"] == "assistant")
            conversations.append([
                {"role": "system", "content": CRITIC_PROMPT},
                {"role": "user", "content": f"Learner asked: {question}\n\nLesson:\n{lesson}"},
            ])
        replies = model_io.generate(model, tokenizer, device, conversations, max_new_tokens=args.max_new_tokens,
                                    temperature=0.0, batch_size=args.batch_size)
        for index, (reply,) in zip(batch, replies):
            text = reply.strip()
            is_ok = text.upper().rstrip(".!") == "OK"
            flagged += not is_ok
            rows[index]["critique"] = {
                "by": args.model,
                "at": datetime.now(timezone.utc).isoformat(),
                "flagged": not is_ok,
                "text": "" if is_ok else text,
            }
        save(args.drafts, rows)
        print(f"  {min(start + args.batch_size, len(todo))}/{len(todo)} critiqued ({flagged} flagged)", flush=True)

    print(f"Done: {flagged} of {len(todo)} drafts flagged for a closer look.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
