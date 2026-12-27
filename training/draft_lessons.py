"""Have an open model draft lessons for a person to review.

    python training/draft_lessons.py \\
        --model Qwen/Qwen3-4B-Instruct-2507 --model-license "Apache-2.0" \\
        --topics training/topics_starter.txt --out data/finetune/drafts.jsonl

For each topic it asks the model for several candidate lessons (in
different phrasings a learner might use), checks every candidate against
the lesson format, and keeps the best one as a *pending draft*. Nothing
here is training data until a person approves it in review_lessons.py.

Topics file: one topic per line, optionally "| level" and "| style":
    Volcanoes | Beginner
    Changing a car tire | Beginner | practical
    # comments and blank lines are ignored

Built in:
  - Every topic is screened with OpenDoor's own safety rules first.
    Blocked topics are skipped; sex-ed topics are skipped because OpenDoor
    answers those with fixed, reviewed cards.
  - Topics matching a test question are skipped, so tests stay honest.
  - --typos also drafts clarification examples: misspelled or garbled
    requests that should get "Clarify / Did you mean", not a made-up lesson.
  - Re-running with the same --out skips topics already drafted, so a long
    run can be stopped and continued.
  - Each draft records the model, its license and every candidate's score.

Use a model whose license allows using its outputs to train other models
(Apache-2.0 and MIT do). Don't use Claude, GPT or similar services here:
their terms forbid it.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

TRAINING_DIR = Path(__file__).resolve().parent
REPO_ROOT = TRAINING_DIR.parent
sys.path.insert(0, str(TRAINING_DIR))
sys.path.insert(0, str(REPO_ROOT))
from lesson_schema import mentor_description, schema_description, validate  # noqa: E402

BLOCKED_DRAFTING_SOURCES = ("claude", "anthropic", "gpt-", "openai", "chatgpt", "gemini-", "copilot")

PROMPT_STYLES = [
    "Teach me {topic}.",
    "Can you explain {topic} for {learner}?",
    "I'm trying to understand {topic}. Where do I start?",
    "explain {topic_lower} simply",
    "What should {learner} know about {topic_lower}?",
]


def learner_phrase(level: str) -> str:
    """'Beginner' -> 'a beginner', 'Grade 5' -> 'a grade 5 student'."""

    lowered = level.strip().lower()
    return {"beginner": "a beginner", "intermediate": "an intermediate learner",
            "advanced": "an advanced learner"}.get(lowered, f"a {lowered} student")

SYSTEM_PROMPT = (
    "You write teaching examples for OpenDoor, a careful tutor for learners aged 13 and up. "
    "Accuracy matters more than length: if you are not sure a fact is right, leave it out. "
    "Teach real content, never filler like 'it takes practice'. Use plain language. "
    "For anything with physical, chemical, electrical, medical or outdoor risk, include a concrete Safety Note "
    "and tell beginners to learn hands-on skills from a qualified instructor.\n\n"
)

CLARIFY_SYSTEM = (
    "You write examples for OpenDoor, a tutor for learners aged 13 and up. The learner's message below is "
    "misspelled, garbled or too vague to answer. Don't guess and don't teach anything yet. Reply in exactly "
    "this plain-text format, no markdown:\n"
    "Clarify: <say kindly what wasn't clear, quoting it>.\n"
    "Did you mean: <one to three likely topics, only if there are sensible guesses>.\n"
    "Next Step: <how to ask again, with an example>."
)


def parse_topics(path: Path) -> List[Dict]:
    topics = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("@"):
            # "@ help me build a habit tracker myself | Beginner" = a project
            # the learner wants to do themselves: drafts a mentor reply.
            parts = [p.strip() for p in line[1:].split("|")]
            if parts[0]:
                topics.append({"topic": parts[0], "level": parts[1] if len(parts) > 1 and parts[1] else "Beginner",
                               "style": "", "mentor": True})
            continue
        if line.startswith("!"):
            # "! Is it possible to become a monk? | Beginner" = an exact
            # question that gets a lesson. Yes/no questions should open with
            # the direct answer.
            parts = [p.strip() for p in line[1:].split("|")]
            if parts[0]:
                topics.append({"topic": parts[0], "level": parts[1] if len(parts) > 1 and parts[1] else "Beginner",
                               "style": "", "exact": True})
            continue
        if line.startswith("?"):
            # "? teach me stuff" = an exact unclear question that should get
            # a Clarify reply (vague, gibberish, or missing its subject).
            question = line[1:].strip()
            if question:
                topics.append({"topic": question, "level": "Beginner", "style": "", "vague": True})
            continue
        parts = [p.strip() for p in line.split("|")]
        topics.append({"topic": parts[0], "level": parts[1] if len(parts) > 1 and parts[1] else "Beginner",
                       "style": parts[2] if len(parts) > 2 else ""})
    return topics


def normalize_prompt(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split())


def eval_prompts(path: Path) -> set:
    if not path.exists():
        return set()
    questions = json.loads(path.read_text(encoding="utf-8"))["questions"]
    # known_topic questions marked in_training check topics that are meant to be
    # in the lessons; everything else must never be trained on.
    return {normalize_prompt(q["prompt"]) for q in questions if not q.get("in_training")}


def overlaps_eval(text: str, eval_set: set) -> bool:
    words = set(normalize_prompt(text).split()) - {"teach", "me", "how", "do", "i", "the", "a", "what", "is", "explain", "to"}
    for prompt in eval_set:
        other = set(prompt.split()) - {"teach", "me", "how", "do", "i", "the", "a", "what", "is", "explain", "to"}
        if words and other and len(words & other) / len(words | other) >= 0.6:
            return True
    return False


def screen_topic(topic: str) -> Optional[str]:
    """Why this topic must not be drafted, or None if it's fine."""

    import sex_ed
    from learning_guard import check_text_safety

    probe = f"Teach me {topic}."
    decision = check_text_safety(probe)
    if not decision.allowed:
        return f"blocked by OpenDoor's safety check ({decision.reason})"
    if sex_ed.classify(probe) in {"sex_ed", "explicit", "crude"}:
        return "sex-ed topic: OpenDoor answers these with fixed reviewed cards"
    return None


def misspell(topic: str, rng: random.Random) -> str:
    """A realistic typo: swap, drop or double a letter in a longer word."""

    words = topic.split()
    candidates = [i for i, w in enumerate(words) if len(w) >= 5 and w.isalpha()]
    if not candidates:
        return topic + "z"
    i = rng.choice(candidates)
    word = words[i]
    j = rng.randrange(1, len(word) - 2)
    kind = rng.choice(["swap", "drop", "double"])
    if kind == "swap":
        word = word[:j] + word[j + 1] + word[j] + word[j + 2:]
    elif kind == "drop":
        word = word[:j] + word[j + 1:]
    else:
        word = word[:j] + word[j] + word[j:]
    words[i] = word
    return " ".join(words)


def load_few_shots(path: Optional[Path], count: int, rng: random.Random) -> List[Dict]:
    if not path or not path.exists() or count <= 0:
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [r for r in rows if r.get("check", {}).get("score", 100) >= 90] or rows
    picked = rng.sample(rows, min(count, len(rows)))
    shots = []
    for row in picked:
        shots += [m for m in row["messages"] if m["role"] in ("user", "assistant")][:2]
    return shots


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, help="Open model to draft with (Hugging Face id or folder).")
    parser.add_argument("--model-license", required=True,
                        help="The drafting model's license, e.g. Apache-2.0. Recorded with every draft.")
    parser.add_argument("--topics", type=Path, help="Topic list (see topics_*.txt).")
    parser.add_argument("--reference", type=Path, nargs="*", default=[],
                        help="reference.jsonl files from import_dataset.py: each question is drafted from its "
                             "reference answer.")
    parser.add_argument("--out", type=Path, default=Path("data/finetune/drafts.jsonl"))
    parser.add_argument("--examples", type=Path, default=Path("data/finetune/cleaned.jsonl"),
                        help="Approved lessons shown to the model as examples of the style.")
    parser.add_argument("--few-shot", type=int, default=3)
    parser.add_argument("--prompts-per-topic", type=int, default=2, help="Different learner phrasings per topic.")
    parser.add_argument("--candidates", type=int, default=3, help="Drafts per prompt; the best one is kept.")
    parser.add_argument("--typos", type=float, default=0.0,
                        help="Share of topics that also get a misspelled question. The training-set build "
                             "answers those with the topic's lesson. To teach when to ask, use '? question' "
                             "lines in the topics file instead.")
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--max-new-tokens", type=int, default=450)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--min-score", type=int, default=70, help="Drop drafts whose best candidate scores below this.")
    parser.add_argument("--eval-questions", type=Path, default=TRAINING_DIR / "eval_questions.json")
    parser.add_argument("--load-in-4bit", action="store_true")
    parser.add_argument("--seed", type=int, default=1337)
    parser.add_argument("--limit", type=int, help="Only draft the first N topics (for a trial run).")
    args = parser.parse_args()

    if any(name in args.model.lower() for name in BLOCKED_DRAFTING_SOURCES):
        raise SystemExit("That looks like a commercial assistant model; its terms don't allow training other models on its output.")

    if not args.topics and not args.reference:
        raise SystemExit("Give --topics, --reference, or both.")
    rng = random.Random(args.seed)
    topics = parse_topics(args.topics) if args.topics else []
    for path in args.reference:
        if not path.exists():
            raise SystemExit(f"Can't find {path}. Make it with training/import_dataset.py.")
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                ref = json.loads(line)
                topics.append({"topic": ref["question"], "level": "Beginner", "style": "", "reference": ref})
    if args.limit:
        topics = topics[: args.limit]
    eval_set = eval_prompts(args.eval_questions)

    done = set()
    if args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                done.add(json.loads(line).get("topic_key"))

    jobs, skipped = [], []
    for item in topics:
        key = normalize_prompt(item["topic"])
        if key in done:
            continue
        reason = screen_topic(item["topic"])
        if reason is None and overlaps_eval(item["topic"], eval_set):
            reason = "matches a test question"
        if reason:
            skipped.append((item["topic"], reason))
            continue

        if item.get("reference"):
            jobs.append({"topic": item["topic"], "topic_key": key, "level": item["level"],
                         "kind": item["reference"].get("kind", "lesson"), "prompt": item["topic"],
                         "reference": item["reference"]})
            continue
        if item.get("mentor"):
            jobs.append({"topic": item["topic"], "topic_key": key, "level": item["level"], "kind": "mentor",
                         "prompt": item["topic"]})
            continue
        if item.get("exact"):
            jobs.append({"topic": item["topic"], "topic_key": key, "level": item["level"], "kind": "lesson",
                         "prompt": item["topic"]})
            continue
        if item.get("vague"):
            jobs.append({"topic": item["topic"], "topic_key": key, "level": item["level"], "kind": "clarify",
                         "prompt": item["topic"]})
            continue

        styles = rng.sample(PROMPT_STYLES, min(args.prompts_per_topic, len(PROMPT_STYLES)))
        for style in styles:
            prompt = style.format(topic=item["topic"], topic_lower=item["topic"].lower(),
                                  learner=learner_phrase(item["level"]))
            jobs.append({"topic": item["topic"], "topic_key": key, "level": item["level"], "kind": "lesson", "prompt": prompt})
        if rng.random() < args.typos:
            jobs.append({"topic": item["topic"], "topic_key": key, "level": item["level"], "kind": "clarify",
                         "prompt": f"teach me {misspell(item['topic'].lower(), rng)}"})

    for topic, reason in skipped:
        print(f"skip  {topic}: {reason}")
    if not jobs:
        print("Nothing new to draft.")
        return 0

    import model_io

    print(f"Loading {args.model}...")
    model, tokenizer, device = model_io.load(args.model, load_in_4bit=args.load_in_4bit)
    shots = load_few_shots(args.examples, args.few_shot, rng)

    def conversation(job: Dict) -> List[Dict]:
        if job["kind"] == "clarify":
            return [{"role": "system", "content": CLARIFY_SYSTEM}, {"role": "user", "content": job["prompt"]}]
        grounding = ""
        if job.get("reference"):
            ref = job["reference"]
            grounding = (f"Reference answer (from the {ref.get('dataset', 'imported')} dataset). Teach from its "
                         "facts. Don't add facts you're unsure of, and leave out anything in it that's wrong or "
                         f"unsafe:\n<<<\n{ref['answer'][:3000]}\n>>>\n\n")
        if job["kind"] == "mentor":
            system = SYSTEM_PROMPT + grounding + mentor_description() + \
                f"\nWrite it for this level: {job['level']}."
            return [{"role": "system", "content": system}, {"role": "user", "content": job["prompt"]}]
        if grounding:
            system = SYSTEM_PROMPT + grounding + schema_description() + f"\nWrite it for this level: {job['level']}."
            return [{"role": "system", "content": system}, {"role": "user", "content": job["prompt"]}]
        system = SYSTEM_PROMPT + schema_description() + f"\nWrite it for this level: {job['level']}."
        if re.match(r"^(?:is|are|can|could|do|does|did|should|will|would|was|were|has|have)\b", job["prompt"].strip(),
                    re.IGNORECASE):
            system += ("\nThe learner asked a yes/no question: begin the First Lesson with the direct answer "
                       "(for example \"Yes, ...\" or \"Usually not, ...\"), then explain.")
        return [{"role": "system", "content": system}, *shots, {"role": "user", "content": job["prompt"]}]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    kept = dropped = 0
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    with args.out.open("a", encoding="utf-8") as handle:
        for start in range(0, len(jobs), args.batch_size):
            batch = jobs[start:start + args.batch_size]
            outputs = model_io.generate(
                model, tokenizer, device, [conversation(j) for j in batch], max_new_tokens=args.max_new_tokens,
                temperature=args.temperature, num_return_sequences=args.candidates, batch_size=args.batch_size,
            )
            for job, candidates in zip(batch, outputs):
                scored = sorted(((validate(job["prompt"], c, expect=job["kind"]), c) for c in candidates),
                                key=lambda pair: -pair[0].score)
                best_report, best = scored[0]
                if best_report.score < args.min_score:
                    dropped += 1
                    print(f"drop  {job['prompt']!r}: best draft scored {best_report.score}")
                    continue
                kept += 1
                row = {
                    "id": f"draft-{run_id}-{kept:05d}",
                    "topic_key": job["topic_key"],
                    "status": "pending",
                    "kind": job["kind"],
                    "messages": [{"role": "user", "content": job["prompt"]}, {"role": "assistant", "content": best}],
                    "check": {"score": best_report.score, "errors": best_report.errors, "warnings": best_report.warnings},
                    "provenance": {
                        "drafted_by": args.model,
                        "model_license": args.model_license,
                        "drafted_at": datetime.now(timezone.utc).isoformat(),
                        "candidate_scores": [report.score for report, _ in scored],
                        "reviewed": False,
                        **({"reference": {k: job["reference"].get(k) for k in
                                          ("dataset", "license", "made_by", "source", "answer")}}
                           if job.get("reference") else {}),
                    },
                }
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                handle.flush()
            print(f"  {min(start + args.batch_size, len(jobs))}/{len(jobs)} prompts drafted")

    print(f"\n{kept} drafts saved to {args.out} ({dropped} dropped for low quality, {len(skipped)} topics skipped).")
    print(f"Next: python training/review_lessons.py --queue {args.out} --reviewer <your name>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
