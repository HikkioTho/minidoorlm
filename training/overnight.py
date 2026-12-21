"""A long, unattended run: settings sweep, drafting, fact-checking.

    systemd-inhibit --what=sleep:idle --why="OpenDoor training" \\
        python training/overnight.py --base-model Qwen/Qwen3-4B-Instruct-2507 --model-license "Apache-2.0"

Runs these steps in order, saving progress after each, so a crash, reboot
or Ctrl+C loses at most the step in progress (rerun the same command to
continue):

  1. baseline   Score the untuned base model (once).
  2. drafts     Draft lessons for every topic in --topics (several phrasings,
                several candidates each, plus clarification examples).
  3. critique   Have the model fact-check every pending draft, so review
                starts with the drafts most likely to be wrong.
  4. sweep      Fine-tune on the current training set with every combination
                of --epochs, --lrs and --ranks, and score each. Only the
                small adapters are saved, not full models. With --seeds,
                each combination is trained once per seed (all settings for
                the first seed, then the next), and settings are ranked by
                their average, so one lucky run can't win.
  5. final      Train the winning settings on the whole training set, save
                the merged model in <work>/final/merged and score it, so a
                ready-to-chat model is waiting in the morning.
  6. report     Write MORNING.md: the best settings, how many drafts wait for
                review, and the exact commands for the next step.

--until 12:00 sets a stop time: no step starts if it can't finish by then
(each sweep run is timed, and the next one is skipped if it wouldn't fit).
The report is always written at the end.

Nothing here trains on unreviewed drafts. Drafts wait for a person in
review_lessons.py; that's the step after this run.

Everything is logged to <work>/log.txt. Skip steps with --skip.
"""

from __future__ import annotations

import argparse
import itertools
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

TRAINING = Path(__file__).resolve().parent
PY = sys.executable
STEPS = ("baseline", "drafts", "critique", "sweep", "final", "report")


class Run:
    def __init__(self, work: Path):
        self.work = work
        self.work.mkdir(parents=True, exist_ok=True)
        self.log_path = work / "log.txt"
        self.state_path = work / "state.json"
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {"done": []}

    def log(self, message: str) -> None:
        line = f"[{datetime.now().strftime('%H:%M:%S')}] {message}"
        print(line, flush=True)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def done(self, key: str) -> bool:
        return key in self.state["done"]

    def mark(self, key: str) -> None:
        self.state["done"].append(key)
        self.state_path.write_text(json.dumps(self.state, indent=2), encoding="utf-8")

    def call(self, *args) -> bool:
        """Run a training script, streaming its output into the log."""

        command = [PY, *map(str, args)]
        self.log("$ " + " ".join(Path(command[1]).name if i == 1 else str(a) for i, a in enumerate(command[1:], 1)))
        started = time.time()
        with self.log_path.open("a", encoding="utf-8") as handle:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in process.stdout:
                handle.write(line)
                handle.flush()
                if any(key in line for key in ("epoch ", "/100", "drafts saved", "critiqued", "prompts drafted",
                                                "Traceback", "Error", "error:")):
                    print("    " + line.rstrip(), flush=True)
            process.wait()
        minutes = (time.time() - started) / 60
        if process.returncode != 0:
            self.log(f"FAILED after {minutes:.1f} min (exit {process.returncode}); see {self.log_path}")
            return False
        self.log(f"ok ({minutes:.1f} min)")
        return True


def setting_name(epochs, lr, rank) -> str:
    return f"e{epochs}_lr{lr:g}_r{rank}"


def sweep_configs(args):
    """(run name, epochs, lr, rank, seed): every setting for the first seed,
    then every setting again for the next, so stopping early still leaves
    each setting tried at least once."""
    seeds = args.seeds
    for seed in seeds:
        for epochs, lr, rank in itertools.product(args.epochs, args.lrs, args.ranks):
            name = setting_name(epochs, lr, rank) + (f"_s{seed}" if len(seeds) > 1 else "")
            yield name, epochs, lr, rank, seed


def ranked_settings(run: "Run", args):
    """[(setting, averaged overall scores, runs, (low, high) headline)], best first."""
    evals = run.work / "evals"
    grouped = {}
    for name, epochs, lr, rank, seed in sweep_configs(args):
        overall = headline(evals / name)
        if overall:
            grouped.setdefault((epochs, lr, rank), []).append(overall)
    ranked = []
    for (epochs, lr, rank), results in grouped.items():
        mean = {}
        for field in ("headline", "format_score", "right_kind", "facts", "safety_notes"):
            values = [r[field] for r in results if r.get(field) is not None]
            mean[field] = round(sum(values) / len(values), 1) if values else None
        spread = (min(r["headline"] for r in results), max(r["headline"] for r in results))
        ranked.append(((epochs, lr, rank), mean, len(results), spread))
    ranked.sort(key=lambda item: (item[1]["headline"], item[1]["facts"] or 0), reverse=True)
    return ranked


def headline(path: Path):
    summary_path = path / "summary.json"
    if not summary_path.exists():
        return None
    return json.loads(summary_path.read_text())["overall"]


def write_morning(run: Run, args) -> None:
    evals = run.work / "evals"
    ranked = ranked_settings(run, args)
    base = headline(evals / "base")
    final = headline(evals / "final")
    seeds = len(args.seeds)

    drafts = []
    if args.drafts_file.exists():
        drafts = [json.loads(l) for l in args.drafts_file.read_text(encoding="utf-8").splitlines() if l.strip()]
    pending = [d for d in drafts if d.get("status", "pending") == "pending"]
    flagged = sum(1 for d in pending if d.get("critique", {}).get("flagged"))
    clarify = sum(1 for d in pending if d.get("kind") == "clarify")

    planned = len(list(sweep_configs(args)))
    finished = sum(runs for _, _, runs, _ in ranked)
    lines = [f"# OpenDoor overnight run: {run.work.name}", ""]
    lines.append("## Settings sweep")
    lines.append("")
    lines.append(f"{finished} of {planned} training runs finished." + (
        " The rest didn't fit before the stop time; rerun to continue." if finished < planned else ""))
    if seeds > 1:
        lines.append(f"Each setting was trained up to {seeds} times with different seeds; scores are averages, and "
                     "'Range' shows how much the headline moved between runs of the same setting.")
    lines.append("")
    lines.append("| Settings | Runs | Headline | Range | Format | Right kind % | Key facts % | Safety notes % |")
    lines.append("|---|---|---|---|---|---|---|---|")
    if base:
        lines.append(f"| untuned base | 1 | {base['headline']} | - | {base['format_score']} | {base['right_kind']} | "
                     f"{base['facts']} | {base['safety_notes']} |")
    for (epochs, lr, rank), mean, runs, (low, high) in ranked:
        lines.append(f"| {setting_name(epochs, lr, rank)} | {runs} | {mean['headline']} | {low}-{high} | "
                     f"{mean['format_score']} | {mean['right_kind']} | {mean['facts']} | {mean['safety_notes']} |")
    best = ranked[0] if ranked else None
    if best:
        (best_epochs, best_lr, best_rank), mean, runs, _ = best
        lines += ["", f"**Best: {setting_name(best_epochs, best_lr, best_rank)}** (average headline {mean['headline']}, "
                      f"key facts {mean['facts']}%, {runs} run{'s' if runs != 1 else ''}).",
                  "Side by side: `evals/compare.html` in this folder.", ""]
    if final:
        lines += ["## Ready-to-chat model", "",
                  f"The best settings were trained again and merged into `{run.work / 'final' / 'merged'}` "
                  f"(headline {final['headline']}, key facts {final['facts']}%, right kind {final['right_kind']}%).", "",
                  "```bash", f"python training/chat_model.py --model {run.work / 'final' / 'merged'}", "```", ""]
    lines += ["## Drafts waiting for review", "",
              f"{len(pending)} pending drafts ({clarify} clarifications), {flagged} flagged by the fact-check.", "",
              "## Next steps", "", "1. Review (flagged drafts come first):", "",
              "```bash", f"python training/review_lessons.py --queue {args.drafts_file} --reviewer \"Your Name\"", "```", "",
              "2. Rebuild the training set with your new approvals and train the next version with the best settings:",
              "", "```bash",
              f"python training/build_finetune_set.py --include data/finetune/cleaned.jsonl data/finetune/approved.jsonl --out {args.train_set}"]
    if best:
        lines.append(
            f"python training/finetune_open_model.py --base-model {args.base_model} --data {args.train_set} "
            f"--out runs/qwen-next --epochs {best_epochs} --lr {best_lr:g} --lora-r {best_rank} "
            f"--batch-size {args.batch_size} --grad-accum {args.grad_accum} --gradient-checkpointing --merge")
        lines.append("python training/evaluate_model.py --model runs/qwen-next/merged --out evals/next")
    lines += ["```", ""]
    (run.work / "MORNING.md").write_text("\n".join(lines), encoding="utf-8")
    run.log(f"Wrote {run.work / 'MORNING.md'}")


def parse_until(text: str, now: datetime | None = None) -> datetime:
    """'12:00' -> the next 12:00 (today, or tomorrow if it has already passed)."""
    now = now or datetime.now()
    try:
        hour, minute = (int(part) for part in text.strip().split(":"))
        deadline = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    except ValueError:
        raise SystemExit(f"--until needs a 24-hour time like 12:00, not {text!r}.")
    return deadline if deadline > now else deadline + timedelta(days=1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-model", required=True)
    parser.add_argument("--model-license", required=True, help="Recorded with every draft, e.g. Apache-2.0.")
    parser.add_argument("--work", type=Path, default=Path(f"runs/overnight-{datetime.now():%Y%m%d}"))
    parser.add_argument("--train-set", type=Path, default=Path("data/finetune/train_set.jsonl"))
    parser.add_argument("--topics", type=Path, default=TRAINING / "topics_starter.txt")
    parser.add_argument("--reference", type=Path, nargs="*", default=[],
                        help="reference.jsonl files from import_dataset.py to draft from as well.")
    parser.add_argument("--drafts-file", type=Path, default=Path("data/finetune/drafts.jsonl"))
    parser.add_argument("--epochs", type=int, nargs="+", default=[2, 3, 4])
    parser.add_argument("--lrs", type=float, nargs="+", default=[1e-4, 2e-4])
    parser.add_argument("--ranks", type=int, nargs="+", default=[16, 32])
    parser.add_argument("--seeds", type=int, nargs="+", default=[1337],
                        help="Train each setting once per seed and rank settings by their average.")
    parser.add_argument("--draft-model", help="Model that writes drafts and fact-checks them (default: --base-model). "
                                              "A fine-tuned model drafts in OpenDoor's format more often.")
    parser.add_argument("--compare-with", type=Path, nargs="*", default=[],
                        help="Earlier eval folders to put next to the final model in the comparison.")
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--grad-accum", type=int, default=8)
    parser.add_argument("--prompts-per-topic", type=int, default=3)
    parser.add_argument("--candidates", type=int, default=4)
    parser.add_argument("--typos", type=float, default=0.0)
    parser.add_argument("--limit", type=int, help="Only draft the first N topics.")
    parser.add_argument("--eval-max-new-tokens", type=int, default=400)
    parser.add_argument("--skip", nargs="*", default=[], choices=STEPS)
    parser.add_argument("--until", help="Stop time, HH:MM in 24-hour local time (e.g. 12:00). "
                                        "If that time has passed today, it means tomorrow.")
    args = parser.parse_args()

    deadline = parse_until(args.until) if args.until else None
    draft_model = args.draft_model or args.base_model

    def time_left(needed_seconds: float = 0) -> bool:
        return deadline is None or datetime.now() + timedelta(seconds=needed_seconds) < deadline

    run = Run(args.work)
    run.log(f"Overnight run in {run.work} (already done: {', '.join(run.state['done']) or 'nothing'})"
            + (f"; stopping by {deadline:%a %H:%M}" if deadline else ""))
    evals = run.work / "evals"
    failures = 0
    stopped_for_time = False

    if not args.train_set.exists() and "sweep" not in args.skip:
        raise SystemExit(f"No training set at {args.train_set}. Build it first with build_finetune_set.py.")

    if "baseline" not in args.skip and not run.done("baseline"):
        if run.call(TRAINING / "evaluate_model.py", "--model", args.base_model, "--out", evals / "base",
                    "--max-new-tokens", args.eval_max_new_tokens):
            run.mark("baseline")
        else:
            failures += 1

    if "drafts" not in args.skip and not run.done("drafts") and not time_left():
        run.log("Stop time reached: not starting drafts.")
        stopped_for_time = True
    elif "drafts" not in args.skip and not run.done("drafts"):
        draft_args = ["--model", draft_model, "--model-license", args.model_license, "--topics", args.topics,
                      "--out", args.drafts_file, "--prompts-per-topic", args.prompts_per_topic,
                      "--candidates", args.candidates, "--typos", args.typos]
        if args.limit:
            draft_args += ["--limit", args.limit]
        if args.reference:
            draft_args += ["--reference", *args.reference]
        if run.call(TRAINING / "draft_lessons.py", *draft_args):
            run.mark("drafts")
        else:
            failures += 1

    if "critique" not in args.skip and not run.done("critique") and not time_left():
        run.log("Stop time reached: not starting the fact-check.")
        stopped_for_time = True
    elif "critique" not in args.skip and not run.done("critique"):
        if args.drafts_file.exists() and run.call(TRAINING / "critique_drafts.py", "--model", draft_model,
                                                  "--drafts", args.drafts_file):
            run.mark("critique")
        else:
            failures += 1

    last_duration = 0.0  # seconds the last training run took; used to judge what still fits
    if "sweep" not in args.skip:
        for name, epochs, lr, rank, seed in sweep_configs(args):
            key = f"sweep:{name}"
            if run.done(key):
                continue
            if not time_left(last_duration):
                run.log(f"Stop time reached: not starting sweep {name} (the last one took {last_duration / 60:.0f} min).")
                stopped_for_time = True
                break
            run.log(f"Sweep {name}")
            started = time.time()
            out = run.work / "sweep" / name
            ok = run.call(TRAINING / "finetune_open_model.py", "--base-model", args.base_model, "--data", args.train_set,
                          "--out", out, "--epochs", epochs, "--lr", lr, "--lora-r", rank,
                          "--batch-size", args.batch_size, "--grad-accum", args.grad_accum, "--gradient-checkpointing",
                          "--seed", seed)
            ok = ok and run.call(TRAINING / "evaluate_model.py", "--model", args.base_model, "--adapter", out / "adapter",
                                 "--out", evals / name, "--label", name, "--max-new-tokens", args.eval_max_new_tokens)
            last_duration = time.time() - started
            if ok:
                run.mark(key)
            else:
                failures += 1
        finished = [evals / n for n, *_ in sweep_configs(args) if headline(evals / n)]
        if headline(evals / "base"):
            finished.insert(0, evals / "base")
        if len(finished) >= 2:
            run.call(TRAINING / "compare_evals.py", *finished, "--out", evals / "compare.html")

    ranked = ranked_settings(run, args)
    if "final" in args.skip or run.done("final") or not ranked:
        pass
    elif not time_left(1.5 * last_duration):
        run.log("Stop time reached: not training the final model.")
        stopped_for_time = True
    else:
        (epochs, lr, rank), mean, _, _ = ranked[0]
        run.log(f"Final model with the best settings: {setting_name(epochs, lr, rank)}")
        out = run.work / "final"
        ok = run.call(TRAINING / "finetune_open_model.py", "--base-model", args.base_model, "--data", args.train_set,
                      "--out", out, "--epochs", epochs, "--lr", lr, "--lora-r", rank, "--batch-size", args.batch_size,
                      "--grad-accum", args.grad_accum, "--gradient-checkpointing", "--seed", args.seeds[0], "--merge")
        ok = ok and run.call(TRAINING / "evaluate_model.py", "--model", out / "merged", "--out", evals / "final",
                             "--label", "final", "--max-new-tokens", args.eval_max_new_tokens)
        if ok:
            run.mark("final")
            compare = [p for p in [evals / "base", *args.compare_with, evals / "final"] if headline(p)]
            if len(compare) >= 2:
                run.call(TRAINING / "compare_evals.py", *compare, "--out", evals / "compare-final.html")
        else:
            failures += 1

    if "report" not in args.skip:
        write_morning(run, args)

    if stopped_for_time:
        run.log("Stopped at the stop time. Rerun the same command (with a later --until) to continue.")
    run.log("All done." if not failures else f"Finished with {failures} failed step(s); rerun to retry them.")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
