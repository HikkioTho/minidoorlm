"""Convert OpenDoor teaching examples into chat-style JSONL for fine-tuning.

    python training/export_teaching_jsonl.py \\
        --input data/training/opendoor_teaching_examples_v4.txt \\
        --out data/finetune/opendoor_teaching.jsonl

Each example block ("### EXAMPLE START / User: ... / OpenDoor: ... / <END>")
becomes one line:

    {"messages": [{"role": "user", "content": "..."},
                  {"role": "assistant", "content": "..."}]}

That format is what finetune_open_model.py reads, and what most open-model
tools accept. You can append more lines in the same format from other
licensed sources.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Iterator, List


def parse_examples(text: str) -> Iterator[Dict]:
    for block in text.split("### EXAMPLE START"):
        lines = [line.rstrip() for line in block.strip().splitlines()]
        if not lines or not lines[0].lower().startswith("user:"):
            continue

        prompt = lines[0].split(":", 1)[1].strip()
        try:
            start = next(i for i, line in enumerate(lines) if line.strip().lower() == "opendoor:")
        except StopIteration:
            continue

        response_lines: List[str] = []
        for line in lines[start + 1:]:
            if line.strip() == "<END>":
                break
            response_lines.append(line)
        response = "\n".join(response_lines).strip()

        if prompt and response:
            yield {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": response}]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, default=Path("data/training/opendoor_teaching_examples_v4.txt"))
    parser.add_argument("--out", type=Path, default=Path("data/finetune/opendoor_teaching.jsonl"))
    args = parser.parse_args()

    examples = list(parse_examples(args.input.read_text(encoding="utf-8")))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as handle:
        for example in examples:
            handle.write(json.dumps(example, ensure_ascii=False) + "\n")

    print(f"Wrote {len(examples)} examples to {args.out}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
