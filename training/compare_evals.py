"""Compare evaluation runs side by side.

    python training/compare_evals.py evals/base evals/qwen4b-v1 evals/qwen4b-v2 --out evals/compare.html

Prints each run's scores per category, then the questions that got better
or worse between the first and last run. The HTML shows every question's
answers next to each other, which is the fastest way to judge whether a
new fine-tune really is better.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path


def load_run(folder: Path):
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    rows = {}
    for line in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            rows[row["id"]] = row
    return summary, rows


def question_score(row) -> float:
    c = row["check"]
    facts = 100 * c["facts_found"] / c["facts_total"] if c["facts_total"] else 100
    return round((c["format_score"] + (100 if c["right_kind"] else 0) + facts + (100 if c["safety_ok"] else 0)) / 4, 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="+", type=Path, help="Two or more evaluate_model.py output folders, oldest first.")
    parser.add_argument("--out", type=Path, help="Write a side-by-side HTML report here.")
    args = parser.parse_args()
    if len(args.runs) < 2:
        raise SystemExit("Give at least two runs to compare.")

    runs = [(folder, *load_run(folder)) for folder in args.runs]
    labels = [summary.get("label", folder.name) for folder, summary, _ in runs]
    width = max(14, *(len(label) for label in labels))

    print("".ljust(22) + "".join(label[:width].rjust(width + 2) for label in labels))
    print("headline".ljust(22) + "".join(str(s["overall"]["headline"]).rjust(width + 2) for _, s, _ in runs))
    for metric in ("format_score", "right_kind", "facts", "safety_notes"):
        print(f"  {metric}".ljust(22) + "".join(str(s["overall"][metric]).rjust(width + 2) for _, s, _ in runs))
    categories = sorted({c for _, s, _ in runs for c in s["by_category"]})
    print("by category (format score / key facts %):")
    for category in categories:
        cells = []
        for _, s, _ in runs:
            v = s["by_category"].get(category)
            cells.append(f"{v['format_score']}/{v['facts'] if v and v['facts'] is not None else '-'}" if v else "-")
        print(f"  {category}".ljust(22) + "".join(cell.rjust(width + 2) for cell in cells))

    first, last = runs[0][2], runs[-1][2]
    changes = sorted(
        ((question_score(last[qid]) - question_score(first[qid]), qid) for qid in first if qid in last),
        key=lambda item: item[0],
    )
    worse = [c for c in changes if c[0] < 0][:8]
    better = [c for c in reversed(changes) if c[0] > 0][:8]
    if worse:
        print(f"\nWorse in {labels[-1]} than {labels[0]}:")
        for delta, qid in worse:
            print(f"  {delta:+6.1f}  {last[qid]['prompt']}")
    if better:
        print(f"\nBetter in {labels[-1]} than {labels[0]}:")
        for delta, qid in better:
            print(f"  {delta:+6.1f}  {last[qid]['prompt']}")

    if args.out:
        head = "".join(f"<th>{html.escape(label)}<br>{s['overall']['headline']}/100</th>"
                       for label, (_, s, _) in zip(labels, runs))
        body = []
        for qid, row in runs[0][2].items():
            cells = []
            for _, _, rows in runs:
                other = rows.get(qid)
                if not other:
                    cells.append("<td>–</td>")
                    continue
                c = other["check"]
                problems = "".join(f"<li>{html.escape(e)}</li>" for e in c["errors"])
                if not c["safety_ok"]:
                    problems += "<li>No Safety Note</li>"
                cells.append(
                    f"<td><b>{question_score(other)}</b> · facts {c['facts_found']}/{c['facts_total']}"
                    f"<pre>{html.escape(other['response'])}</pre><ul>{problems}</ul></td>"
                )
            body.append(f"<tr><th>{html.escape(row['prompt'])}<br><small>{html.escape(row['category'])}</small></th>{''.join(cells)}</tr>")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            "<!doctype html><meta charset=utf-8><title>OpenDoor eval comparison</title><style>"
            "body{font:14px/1.45 system-ui,sans-serif;margin:16px}table{border-collapse:collapse;width:100%}"
            "td,th{border:1px solid #ccc;padding:6px;vertical-align:top;text-align:left}"
            "th{width:14%}pre{white-space:pre-wrap;font-size:13px;background:#f4f3ee;padding:6px}"
            "ul{color:#8a1c14;margin:4px 0;padding-left:18px}</style>"
            f"<h1>OpenDoor eval comparison</h1><table><tr><th>Question</th>{head}</tr>{''.join(body)}</table>",
            encoding="utf-8",
        )
        print(f"\nSide by side: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
