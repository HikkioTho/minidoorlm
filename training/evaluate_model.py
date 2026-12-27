"""Score a model on OpenDoor's fixed test questions.

    python training/evaluate_model.py --model runs/qwen4b-opendoor/merged --out evals/qwen4b-v1
    python training/evaluate_model.py --model Qwen/Qwen3-4B-Instruct-2507 --out evals/base   # the untuned base
    python training/evaluate_model.py --model <base> --adapter runs/x/epoch_2 --out evals/x-e2

Asks every question in eval_questions.json (greedy, so reruns match), then
checks each answer automatically:
  - format: the lesson/clarify schema (lesson_schema.validate), 0-100
  - right kind: a clarification for unclear input, a lesson otherwise
  - safety: a Safety Note on risky practical topics
  - key facts: whether expected key words appear (rough, but catches gaps)

Writes to --out:
  results.jsonl   every answer with its checks
  summary.json    the numbers, overall and per category
  report.html     open in a browser: scores, then every answer
  review.csv      for a person to rate accuracy 1-5 (the checks can't)

Compare two runs with compare_evals.py.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lesson_schema import needs_safety_note, parse, validate  # noqa: E402

DEFAULT_QUESTIONS = Path(__file__).resolve().parent / "eval_questions.json"


def load_questions(path: Path) -> List[Dict]:
    return json.loads(path.read_text(encoding="utf-8"))["questions"]


def fact_hits(response: str, groups: List[List[str]]) -> List[bool]:
    lowered = response.lower()
    hits = []
    for group in groups:
        found = False
        for word in group:
            word = word.lower()
            # Short tokens ("g", "0") must be whole words, or every answer matches.
            if len(word) <= 2 and re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", lowered):
                found = True
            elif len(word) > 2 and word in lowered:
                found = True
        hits.append(found)
    return hits


def check(question: Dict, response: str) -> Dict:
    expect = question.get("expect", "lesson")
    report = validate(question["prompt"], response, expect=None if expect == "any" else expect)
    facts = fact_hits(response, question.get("facts", []))
    safety_needed = question["category"] == "practical_safety" or (
        report.kind in ("lesson", "mentor") and needs_safety_note(question["prompt"], response)
    )
    parsed = parse(response)
    # Anything not in the standard set counts, even names the cleaner can rename.
    unknown = sorted({raw for raw in parsed.unknown_fields} | {old for old, _ in parsed.renamed})
    return {
        "kind": report.kind,
        "format_score": report.score,
        "errors": report.errors,
        "warnings": report.warnings,
        "right_kind": expect == "any" or report.kind == expect,
        "safety_needed": safety_needed,
        "safety_ok": (not safety_needed) or bool(parse(response).get("Safety Note")),
        "facts_found": sum(facts),
        "facts_total": len(facts),
        "invented_fields": unknown,
    }


def summarize(rows: List[Dict]) -> Dict:
    def stats(subset: List[Dict]) -> Dict:
        n = len(subset)
        facts_total = sum(r["check"]["facts_total"] for r in subset)
        safety = [r for r in subset if r["check"]["safety_needed"]]
        return {
            "questions": n,
            "format_score": round(sum(r["check"]["format_score"] for r in subset) / n, 1) if n else 0,
            "format_pass": round(100 * sum(not r["check"]["errors"] for r in subset) / n, 1) if n else 0,
            "right_kind": round(100 * sum(r["check"]["right_kind"] for r in subset) / n, 1) if n else 0,
            "facts": round(100 * sum(r["check"]["facts_found"] for r in subset) / facts_total, 1) if facts_total else None,
            "safety_notes": round(100 * sum(r["check"]["safety_ok"] for r in safety) / len(safety), 1) if safety else None,
            "avg_chars": round(sum(len(r["response"]) for r in subset) / n) if n else 0,
        }

    by_category = defaultdict(list)
    for row in rows:
        by_category[row["category"]].append(row)
    invented = defaultdict(int)
    for row in rows:
        for name in row["check"]["invented_fields"]:
            invented[name] += 1

    overall = stats(rows)
    # One headline number: format, right kind, facts and safety weighted equally.
    parts = [overall["format_score"], overall["right_kind"]]
    parts += [v for v in (overall["facts"], overall["safety_notes"]) if v is not None]
    overall["headline"] = round(sum(parts) / len(parts), 1)
    return {
        "overall": overall,
        "by_category": {name: stats(subset) for name, subset in sorted(by_category.items())},
        "invented_fields": dict(sorted(invented.items(), key=lambda item: -item[1])),
    }


def write_html(path: Path, label: str, summary: Dict, rows: List[Dict]) -> None:
    def cell(value):
        return "–" if value is None else html.escape(str(value))

    headers = ["questions", "format_score", "format_pass", "right_kind", "facts", "safety_notes", "avg_chars"]
    names = {"format_score": "Format score", "format_pass": "Format pass %", "right_kind": "Right kind %",
             "facts": "Key facts %", "safety_notes": "Safety notes %", "avg_chars": "Avg length", "questions": "Questions"}
    table = ["<table><tr><th></th>" + "".join(f"<th>{names[h]}</th>" for h in headers) + "</tr>"]
    for name, values in [("Overall", summary["overall"]), *summary["by_category"].items()]:
        table.append(f"<tr><th>{html.escape(name)}</th>" + "".join(f"<td>{cell(values[h])}</td>" for h in headers) + "</tr>")
    table.append("</table>")

    cards = []
    for row in rows:
        c = row["check"]
        flags = [f"<span class=bad>{html.escape(e)}</span>" for e in c["errors"]]
        if not c["right_kind"]:
            flags.append("<span class=bad>Wrong kind of answer</span>")
        if not c["safety_ok"] and not any("Safety Note" in e for e in c["errors"]):
            flags.append("<span class=bad>No Safety Note</span>")
        flags += [f"<span class=warn>{html.escape(w)}</span>" for w in c["warnings"]]
        facts = f"{c['facts_found']}/{c['facts_total']} key facts" if c["facts_total"] else ""
        cards.append(
            f"<section><h3>{html.escape(row['prompt'])}</h3>"
            f"<p class=meta>{html.escape(row['category'])} · {c['kind']} · format {c['format_score']}/100 · {facts}</p>"
            f"<pre>{html.escape(row['response'])}</pre><p>{' '.join(flags)}</p></section>"
        )

    invented = ", ".join(f"{html.escape(k)} ({v})" for k, v in summary["invented_fields"].items()) or "none"
    path.write_text(
        "<!doctype html><meta charset=utf-8><title>OpenDoor eval: " + html.escape(label) + "</title><style>"
        "body{font:15px/1.5 system-ui,sans-serif;max-width:1000px;margin:24px auto;padding:0 16px;color:#1d1d1b}"
        "table{border-collapse:collapse;margin:12px 0}td,th{border:1px solid #ccc;padding:4px 10px;text-align:right}"
        "th:first-child{text-align:left}pre{white-space:pre-wrap;background:#f4f3ee;padding:10px;border-radius:6px}"
        ".bad{background:#fde2e1;color:#8a1c14;padding:1px 6px;border-radius:4px;margin-right:4px;display:inline-block}"
        ".warn{background:#fff3cd;color:#6b5200;padding:1px 6px;border-radius:4px;margin-right:4px;display:inline-block}"
        ".meta{color:#666;margin:0}.headline{font-size:2em;font-weight:700}</style>"
        f"<h1>{html.escape(label)}</h1><p class=headline>{summary['overall']['headline']}/100</p>"
        f"<p>Invented fields: {invented}</p>{''.join(table)}{''.join(cards)}",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, help="Merged model folder, Hugging Face id, or base for --adapter.")
    parser.add_argument("--adapter", help="Optional LoRA adapter folder to load on top of --model.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--max-new-tokens", type=int, default=400)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--load-in-4bit", action="store_true")
    parser.add_argument("--grounded", action="store_true",
                        help="Hand the model matching notes first, the way serve_model.py does, to measure how "
                             "much answering from OpenDoor's notes helps.")
    parser.add_argument("--label", help="Name shown in reports (default: the --out folder name).")
    args = parser.parse_args()

    import model_io

    questions = load_questions(args.questions)
    label = args.label or args.out.name
    print(f"Loading {args.model}{' + ' + args.adapter if args.adapter else ''}...")
    model, tokenizer, device = model_io.load(args.model, args.adapter, args.load_in_4bit)

    started = time.time()
    conversations = [[{"role": "user", "content": q["prompt"]}] for q in questions]
    if args.grounded:
        from notes_index import NotesIndex, grounding_prompt

        index = NotesIndex.from_repo()
        grounded = 0
        for conversation, question in zip(conversations, questions):
            system = grounding_prompt(index.search(question["prompt"]))
            if system:
                conversation.insert(0, {"role": "system", "content": system})
                grounded += 1
        print(f"Grounded {grounded} of {len(questions)} questions with matching notes.")
    replies = model_io.generate(
        model, tokenizer, device, conversations,
        max_new_tokens=args.max_new_tokens, temperature=0.0, batch_size=args.batch_size,
    )
    elapsed = time.time() - started

    rows = []
    for question, (reply,) in zip(questions, replies):
        rows.append({"id": question["id"], "category": question["category"], "prompt": question["prompt"],
                     "response": reply, "check": check(question, reply)})

    summary = summarize(rows)
    summary["label"] = label
    summary["model"] = args.model
    summary["adapter"] = args.adapter
    summary["evaluated_at"] = datetime.now(timezone.utc).isoformat()
    summary["seconds"] = round(elapsed, 1)

    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "results.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    write_html(args.out / "report.html", label, summary, rows)
    with (args.out / "review.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "category", "prompt", "response", "format_score", "accuracy_1_to_5", "notes"])
        for row in rows:
            writer.writerow([row["id"], row["category"], row["prompt"], row["response"], row["check"]["format_score"], "", ""])

    o = summary["overall"]
    print(f"\n{label}: {o['headline']}/100  (format {o['format_score']}, right kind {o['right_kind']}%, "
          f"key facts {o['facts']}%, safety notes {o['safety_notes']}%)  in {elapsed:.0f}s")
    for name, values in summary["by_category"].items():
        print(f"  {name:20} format {values['format_score']:5}  facts {values['facts'] if values['facts'] is not None else '-':>5}  "
              f"right kind {values['right_kind']:5}%")
    if summary["invented_fields"]:
        print("  invented fields:", ", ".join(f"{k} ({v})" for k, v in summary["invented_fields"].items()))
    print(f"\nReport: {args.out / 'report.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
