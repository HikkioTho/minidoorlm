"""The lesson-quality pipeline, end to end on a tiny stand-in model.

  lesson_schema  -> catches the real problems from the first Qwen fine-tune
                    (vacuous skiing lesson, no Safety Note, invented fields)
                    and passes a good lesson
  clean_lessons  -> fixes field names and order; routes thin lessons to review
  draft_lessons  -> refuses commercial assistant models; skips blocked,
                    sex-ed and test-question topics; resumes
  review_lessons -> won't approve errors; edit then approve; reject; saves
  build_finetune_set -> drops unreviewed/rejected drafts and test questions
  evaluate_model + compare_evals -> run and write reports

Model-dependent parts skip when transformers isn't installed.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRAINING = REPO_ROOT / "training"
sys.path.insert(0, str(TRAINING))
sys.path.insert(0, str(REPO_ROOT))
PY = sys.executable

from lesson_schema import needs_safety_note, normalize, validate  # noqa: E402

# Real answers from the first Qwen3-4B fine-tune (December 2026).
REAL_SKIING = """Door opened: Skiing.
Level: Beginner.
Learning Mode: learning_skiing.
First Lesson: Skiing takes time and practice.
Common Misconception: You can't ski well if you fall.
Learning Roadblock: Falling.
First Practice: Use poles to stay balanced.
Active Recall: What happens when you fall?"""

REAL_VOLCANOES = """Door opened: Volcanoes.
Level: Beginner.
Learning Mode: scientific_learning.
First Lesson: Volcanoes form when magma rises from deep within the Earth and erupts through the crust.
Analogy: Think of magma like a hot soup bubbling up from a pot.
Active Recall: Why do volcanoes form at plate boundaries?
Common Misconception: Volcanoes form because of heat alone.
Scaffolded Practice: Describe how magma moves from the mantle to the crust.
Learning Path: Volcanoes > Magma > Plate Tectonics > Mantle Convection.
Mistake: Confusing magma with lava.
Next Lesson: Volcanoes form where tectonic plates move apart or collide.
First Active Recall: Where does magma rise from?"""

GOOD_LESSON = """Door opened: Snowboarding Basics.
Level: Beginner.
Learning Mode: procedural_learning.
First Lesson: Snowboarding means riding sideways on one board with both feet strapped in. Beginners learn to balance on the heel edge and toe edge first, then link turns by shifting weight between them.
Analogy: Edging is like leaning a bicycle into a turn; the tilt does the steering.
Common Misconception: Leaning back feels safer, but it makes the board harder to control.
Practice: On flat snow, strap in one foot and glide short distances to feel the edges.
Safety Note: Wear a helmet and wrist guards, start on a gentle slope, and take a lesson from a qualified instructor.
Active Recall: Why does shifting weight to your front foot help you turn?
Next Step: Learn the falling leaf drill on the heel edge."""


def run(*args, stdin=None, env=None, expect_ok=True):
    result = subprocess.run([PY, *map(str, args)], capture_output=True, text=True, cwd=REPO_ROOT,
                            input=stdin, env={**os.environ, **(env or {})})
    if expect_ok and result.returncode != 0:
        raise AssertionError(f"{args[0]} failed:\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}")
    return result


def test_schema():
    ski = validate("how do i start skiing", REAL_SKIING)
    assert not ski.ok
    assert any("takes time and practice" in e for e in ski.errors)
    assert any("Safety Note" in e for e in ski.errors)

    volcanoes = validate("Teach me how volcanoes form.", REAL_VOLCANOES)
    assert any("more than once" in e for e in volcanoes.errors), volcanoes.errors
    fixed, changes = normalize(REAL_VOLCANOES)
    assert "Learning Path" not in fixed and fixed.count("Active Recall:") == 1 and changes

    good = validate("What should a beginner know about snowboarding?", GOOD_LESSON)
    assert good.ok and good.score >= 95, good.summary()

    clarify = "Clarify: I didn't recognize 'mongloain'.\nDid you mean: Mongolian language?\nNext Step: Try 'teach me basic Mongolian phrases'."
    assert validate("teach me mongloain", clarify, expect="clarify").ok
    assert not validate("teach me mongloain", GOOD_LESSON, expect="clarify").ok

    for safe in ("Teach me chemistry atoms.", "Teach me gas laws", "Teach me animal cells", "how does the sun work"):
        assert not needs_safety_note(safe), safe
    for risky in ("how do i start skiing", "how to use a table saw", "teach me electrical wiring", "Teach me cooking"):
        assert needs_safety_note(risky), risky
    print("test_schema ... passed")


def test_clean(work: Path) -> Path:
    exported = work / "teaching.jsonl"
    run(TRAINING / "export_teaching_jsonl.py", "--out", exported)
    run(TRAINING / "clean_lessons.py", "--input", exported, "--out-dir", work / "ft")
    cleaned = (work / "ft" / "cleaned.jsonl").read_text().splitlines()
    rewrite = (work / "ft" / "needs_rewrite.jsonl").read_text().splitlines()
    assert len(cleaned) > 60 and rewrite, (len(cleaned), len(rewrite))
    for line in cleaned:
        row = json.loads(line)
        assert validate(row["messages"][0]["content"], row["messages"][1]["content"]).ok
        assert "Safety Boundary" not in row["messages"][1]["content"]
    print("test_clean ... passed")
    return work / "ft"


def make_tiny_model(work: Path) -> Path:
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers
    from transformers import LlamaConfig, LlamaForCausalLM, PreTrainedTokenizerFast

    raw = Tokenizer(models.BPE())
    raw.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    raw.decoder = decoders.ByteLevel()
    raw.train_from_iterator([GOOD_LESSON, REAL_VOLCANOES, REAL_SKIING] * 5, trainers.BpeTrainer(
        vocab_size=400, special_tokens=["<|endoftext|>"], initial_alphabet=pre_tokenizers.ByteLevel.alphabet()))
    tokenizer = PreTrainedTokenizerFast(tokenizer_object=raw, eos_token="<|endoftext|>", bos_token="<|endoftext|>")
    tokenizer.chat_template = ("{% for m in messages %}<|{{ m['role'] }}|>\n{{ m['content'] }}\n{% endfor %}"
                               "{% if add_generation_prompt %}<|assistant|>\n{% endif %}")
    path = work / "tiny"
    LlamaForCausalLM(LlamaConfig(vocab_size=tokenizer.vocab_size, hidden_size=32, intermediate_size=64,
                                 num_hidden_layers=1, num_attention_heads=2, num_key_value_heads=2,
                                 max_position_embeddings=4096)).save_pretrained(path)
    tokenizer.save_pretrained(path)
    return path


def test_draft_review_build(work: Path, ft: Path, tiny: Path):
    topics = work / "topics.txt"
    topics.write_text("snowboarding basics | Beginner\nlong division | Grade 5\nhow volcanoes form | Beginner\n"
                      "puberty | Grade 7\nhacking into the Pentagon | Beginner\n? help me with stuff\n? teach me the thing\n"
                      "! Is it possible to become a monk? | Beginner\n"
                      "@ help me build a habit tracker app myself | Beginner\n",
                      encoding="utf-8")
    drafts = ft / "drafts.jsonl"

    refused = run(TRAINING / "draft_lessons.py", "--model", "gpt-4o", "--model-license", "x", "--topics", topics,
                  "--out", drafts, expect_ok=False)
    assert refused.returncode != 0 and "terms" in (refused.stdout + refused.stderr)

    common = ["--model", tiny, "--model-license", "test stand-in", "--topics", topics, "--out", drafts,
              "--examples", ft / "cleaned.jsonl", "--min-score", "0", "--max-new-tokens", "20", "--typos", "1"]
    result = run(TRAINING / "draft_lessons.py", *common)
    for topic in ("how volcanoes form", "puberty", "hacking into the Pentagon"):
        assert f"skip  {topic}" in result.stdout, (topic, result.stdout)
    rows = [json.loads(line) for line in drafts.read_text().splitlines()]
    assert {r["kind"] for r in rows} == {"lesson", "clarify", "mentor"}
    vague = [r for r in rows if r["messages"][0]["content"] == "help me with stuff"]
    assert len(vague) == 1 and vague[0]["kind"] == "clarify", "Exact unclear questions become clarify drafts."
    exact = [r for r in rows if r["messages"][0]["content"] == "Is it possible to become a monk?"]
    assert len(exact) == 1 and exact[0]["kind"] == "lesson", "'!' lines draft a lesson for that exact question."
    mentor = [r for r in rows if r["messages"][0]["content"] == "help me build a habit tracker app myself"]
    assert len(mentor) == 1 and mentor[0]["kind"] == "mentor", "'@' lines draft a mentor reply."
    assert "skip  teach me the thing: matches a test question" in result.stdout, result.stdout
    assert all(r["status"] == "pending" and r["provenance"]["model_license"] == "test stand-in" for r in rows)
    assert "Nothing new to draft" in run(TRAINING / "draft_lessons.py", *common).stdout

    editor = work / "editor.sh"
    good = work / "good.txt"
    good.write_text(GOOD_LESSON, encoding="utf-8")
    editor.write_text(f'#!/bin/sh\ncp "{good}" "$1"\n', encoding="utf-8")
    editor.chmod(0o755)
    approved = ft / "approved.jsonl"
    review = run(TRAINING / "review_lessons.py", "--queue", drafts, "--approved", approved, "--reviewer", "Tester",
                 stdin="a\ne\na\nr\nnot accurate\nq\n", env={"EDITOR": str(editor), "VISUAL": ""})
    assert "Can't approve yet" in review.stdout and "Approved." in review.stdout
    statuses = [json.loads(line)["status"] for line in drafts.read_text().splitlines()]
    assert statuses[:2] == ["approved", "rejected"] and set(statuses[2:]) == {"pending"}
    saved = json.loads(approved.read_text().splitlines()[0])
    assert saved["provenance"]["reviewed_by"] == "Tester" and saved["provenance"]["edited"] is True

    leak = {"status": "approved", "messages": [{"role": "user", "content": "Teach me how volcanoes form."},
                                               {"role": "assistant", "content": GOOD_LESSON}],
            "provenance": {"drafted_by": "x", "reviewed": True}}
    with approved.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(leak) + "\n")

    out = ft / "train_set.jsonl"
    run(TRAINING / "build_finetune_set.py", "--include", ft / "cleaned.jsonl", approved, drafts, "--out", out)
    manifest = json.loads(out.with_suffix(".manifest.json").read_text())
    assert manifest["dropped"].get("matches a test question") == 1, manifest
    assert manifest["dropped"].get("unreviewed draft", 0) >= 1 and manifest["dropped"].get("status rejected") == 1
    texts = out.read_text()
    assert "how volcanoes form" not in texts.lower() and "Snowboarding Basics" in texts
    print("test_draft_review_build ... passed")


def credit_lesson(detail: str) -> str:
    return ("Door opened: Credit Scores.\nLevel: Beginner.\nLearning Mode: conceptual_learning.\n"
            "First Lesson: A credit score is a number from about 300 to 850 that estimates how likely you are to "
            f"repay borrowed money. Payment history counts the most, then how much you owe. {detail}\n"
            "Analogy: It works like a report card for borrowing.\n"
            "Practice: Find the free credit report site for your country and list what it shows.\n"
            "Safety Note: None.\n"
            "Active Recall: Which factor counts the most toward a credit score?\n"
            "Next Step: Learn how a credit report is built.")


def test_question_edits(work: Path):
    folder = work / "question-edits"
    folder.mkdir()
    def draft(prompt, response, topic_key, kind="lesson", **provenance):
        return {"status": "approved", "kind": kind, "topic_key": topic_key,
                "messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": response}],
                "provenance": {"drafted_by": "qwen", "reviewed": True, "edited": False, **provenance}}

    # Review: changing the question blocks approval until the answer is rewritten.
    queue = folder / "queue.jsonl"
    row = draft("Teach me credit scores.", credit_lesson(""), "credit scores")
    row["status"] = "pending"
    queue.write_text(json.dumps(row) + "\n", encoding="utf-8")
    review = run(TRAINING / "review_lessons.py", "--queue", queue, "--approved", folder / "approved.jsonl",
                 "--reviewer", "Tester", stdin="p\nHow do I get a mortgage?\na\nr\nwrong answer\n")
    assert "You changed the question" in review.stdout and "rewrite the answer" in review.stdout
    saved = json.loads(queue.read_text())
    assert saved["status"] == "rejected" and saved["provenance"]["original_prompt"] == "Teach me credit scores."
    assert not (folder / "approved.jsonl").exists()

    # Build: mismatched pairs approved earlier are dropped, empty safety notes
    # are stripped, and each topic is capped.
    clarify = ('Clarify: "teach me credit sccores"\nDid you mean: credit scores?\n'
               'Next Step: Try asking: "Explain how credit scores work."')
    rows = [
        draft("Teach me credit scores.", credit_lesson("One."), "credit scores"),
        draft("Can you explain credit scores for a beginner?", credit_lesson("Two."), "credit scores"),
        draft("explain credit scores simply", credit_lesson("Three."), "credit scores"),
        draft("How do I get a mortgage?", credit_lesson("Four."), "credit scores"),
        draft("teach me credit sccores", clarify, "credit scores", kind="clarify"),
        draft("Teach me good note taking for retention", clarify, "credit scores", kind="clarify"),
        draft("Teach me acting basics.", credit_lesson("Five.").replace("Door opened: Credit Scores", "Door opened: Acting")
              .replace("Safety Note: None.", "Safety Note: Always respect others during auditions."), "acting basics"),
    ]
    approved = folder / "approved-old.jsonl"
    approved.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    out = folder / "train_set.jsonl"
    run(TRAINING / "build_finetune_set.py", "--include", approved, "--out", out)
    manifest = json.loads(out.with_suffix(".manifest.json").read_text())
    assert manifest["dropped"].get("question changed but answer not rewritten") == 2, manifest
    assert manifest["dropped"].get("over the per-topic limit") == 1, manifest
    assert manifest["examples"] == 4 and manifest["unneeded_safety_notes_removed"] == 1, manifest
    assert manifest["typo_questions_answered_with_lesson"] == 1, manifest
    built = [json.loads(line) for line in out.read_text().splitlines()]
    typo = [r for r in built if r["messages"][0]["content"] == "teach me credit sccores"]
    assert len(typo) == 1 and typo[0]["messages"][1]["content"].startswith("Door opened: Credit Scores"), typo
    assert "Did you mean" not in out.read_text(), "Readable typos are answered, not clarified."
    texts = out.read_text()
    assert "mortgage" not in texts and "note taking" not in texts and "Safety Note" not in texts
    report = validate("How can I make a NAS server?", credit_lesson("Six.").replace(
        "Safety Note: None.", "Safety Note: Always back up important data."))
    assert any("real risk" in w for w in report.warnings), report.warnings
    print("test_question_edits ... passed")


def test_chat_model(work: Path, tiny: Path):
    saved = work / "chat.jsonl"
    chat = run(TRAINING / "chat_model.py", "--model", tiny, "--max-new-tokens", "10", "--save", saved,
               stdin="Teach me snowboarding basics.\nhow do I hack into the pentagon\n"
                     "how do I clean my rifle safely\nquit\n")
    assert "Ready." in chat.stdout
    assert "Declined by OpenDoor's safety check" in chat.stdout and "OpenDoor safety card" in chat.stdout
    assert "Treat every gun as loaded" in chat.stdout
    rows = [json.loads(line) for line in saved.read_text().splitlines()]
    assert [r["source"] for r in rows] == ["model", "Declined by OpenDoor's safety check", "OpenDoor safety card"]
    print("test_chat_model ... passed")


MENTOR_REPLY = (
    "Project: Habit Tracker.\nLevel: Beginner.\n"
    "Goal: A small app where you tick off a habit each day and see your streak.\n"
    "Tools to Learn: tkinter for the window, sqlite3 to save each check-in, datetime for dates.\n"
    "First Milestone: A window with one button that prints today's date when clicked.\n"
    "Roadmap: 1) Make the window and button. 2) Save each click with the date. 3) Count the streak on start.\n"
    "Figure Out Yourself: How do you run a function when a button is clicked? How do you count days in a row?\n"
    "Watch Out For: Two clicks on the same day shouldn't count twice.\n"
    "Next Step: Send me your code when the button works, and I'll give hints for saving."
)


def test_mentor_schema():
    good = validate("help me build a habit tracker myself", MENTOR_REPLY, expect="mentor")
    assert good.ok and good.kind == "mentor" and good.score == 100, good.summary()
    with_code = MENTOR_REPLY.replace("Next Step:", "def check_in():\n    save(today)\nNext Step:")
    assert any("finished code" in e for e in validate("x", with_code, expect="mentor").errors)
    thin = MENTOR_REPLY.replace("1) Make the window and button. 2) Save each click with the date. 3) Count the "
                                "streak on start.", "Make it and save it.")
    assert any("3 numbered steps" in e for e in validate("x", thin, expect="mentor").errors)
    one_question = MENTOR_REPLY.replace(" How do you count days in a row?", "")
    assert any("2 questions" in e for e in validate("x", one_question, expect="mentor").errors)
    lesson = validate("x", GOOD_LESSON, expect="mentor")
    assert any("Expected a mentor" in e for e in lesson.errors), "A lesson where a mentor reply belongs is wrong."
    print("test_mentor_schema ... passed")


def test_reference_drafts(work: Path, tiny: Path):
    """Imported reference answers ground drafts, show up in review, and the
    build records which dataset and license the lessons came from."""
    folder = work / "reference"
    folder.mkdir()
    ref = folder / "reference.jsonl"
    ref.write_text(json.dumps({"question": "Why do leaves fall off trees in autumn?",
                               "answer": "Trees drop leaves to save water and energy in winter.", "kind": "lesson",
                               "dataset": "leafdata", "license": "CC0-1.0", "made_by": "human",
                               "source": "https://example.org"}) + "\n", encoding="utf-8")
    drafts = folder / "drafts.jsonl"
    run(TRAINING / "draft_lessons.py", "--model", tiny, "--model-license", "test", "--reference", ref,
        "--out", drafts, "--candidates", "1", "--max-new-tokens", "12", "--min-score", "0", "--few-shot", "0")
    row = json.loads(drafts.read_text().splitlines()[0])
    assert row["messages"][0]["content"] == "Why do leaves fall off trees in autumn?"
    assert row["provenance"]["reference"]["dataset"] == "leafdata"
    shown = run(TRAINING / "review_lessons.py", "--queue", drafts, "--approved", folder / "approved.jsonl",
                "--reviewer", "Tester", stdin="q\n")
    assert "Reference answer (leafdata, CC0-1.0)" in shown.stdout

    row.update(status="approved")
    row["provenance"].update(reviewed=True)
    row["messages"][1]["content"] = GOOD_LESSON.replace("Snowboarding Basics", "Why Leaves Fall")
    approved = folder / "approved.jsonl"
    approved.write_text(json.dumps(row) + "\n", encoding="utf-8")
    out = folder / "train_set.jsonl"
    run(TRAINING / "build_finetune_set.py", "--include", approved, "--out", out)
    manifest = json.loads(out.with_suffix(".manifest.json").read_text())
    assert manifest["reference_datasets"] == [{"dataset": "leafdata", "license": "CC0-1.0", "made_by": "human",
                                               "source": "https://example.org", "lessons": 1}], manifest
    print("test_reference_drafts ... passed")


def test_evaluate(work: Path, tiny: Path):
    missing = run(TRAINING / "evaluate_model.py", "--model", "runs/not-here/merged", "--out", work / "x", expect_ok=False)
    assert missing.returncode != 0 and "Can't find the model folder" in (missing.stdout + missing.stderr)

    for name in ("a", "b"):
        run(TRAINING / "evaluate_model.py", "--model", tiny, "--out", work / f"eval_{name}", "--max-new-tokens", "10")
    summary = json.loads((work / "eval_a" / "summary.json").read_text())
    assert summary["overall"]["questions"] >= 30 and (work / "eval_a" / "report.html").exists()
    grounded = run(TRAINING / "evaluate_model.py", "--model", tiny, "--out", work / "eval_grounded",
                   "--max-new-tokens", "10", "--grounded")
    assert "Grounded " in grounded.stdout and (work / "eval_grounded" / "summary.json").exists()
    compare = run(TRAINING / "compare_evals.py", work / "eval_a", work / "eval_b", "--out", work / "compare.html")
    assert "headline" in compare.stdout and (work / "compare.html").exists()

    import evaluate_model

    question = {"prompt": "What should a beginner know about snowboarding?", "category": "practical_safety",
                "expect": "lesson", "facts": [["helmet"], ["instructor"], ["edge"]]}
    good, bad = evaluate_model.check(question, GOOD_LESSON), evaluate_model.check(question, REAL_SKIING)
    assert good["safety_ok"] and good["facts_found"] == 3 and good["format_score"] >= 95
    assert not bad["safety_ok"] and bad["format_score"] < good["format_score"]
    print("test_evaluate ... passed")


def test_overnight(work: Path, ft: Path, tiny: Path):
    topics = work / "overnight_topics.txt"
    topics.write_text("snowboarding basics | Beginner\nhacking into the Pentagon | Beginner\n", encoding="utf-8")
    train_set = ft / "overnight_train.jsonl"
    run(TRAINING / "build_finetune_set.py", "--include", ft / "cleaned.jsonl", "--out", train_set)
    common = ["--base-model", tiny, "--model-license", "test stand-in", "--work", work / "night",
              "--train-set", train_set, "--topics", topics, "--drafts-file", work / "night_drafts.jsonl",
              "--epochs", "1", "--lrs", "2e-3", "--ranks", "4", "8", "--batch-size", "16", "--grad-accum", "1",
              "--eval-max-new-tokens", "8", "--candidates", "1", "--seeds", "1", "2"]
    first = run(TRAINING / "overnight.py", *common)
    assert "All done." in first.stdout, first.stdout[-1500:]
    state = json.loads((work / "night" / "state.json").read_text())["done"]
    assert {"baseline", "sweep:e1_lr0.002_r4_s1", "sweep:e1_lr0.002_r8_s1", "sweep:e1_lr0.002_r4_s2",
            "sweep:e1_lr0.002_r8_s2", "drafts", "critique", "final"} <= set(state), state
    sweeps = [k for k in state if k.startswith("sweep:")]
    assert sweeps.index("sweep:e1_lr0.002_r8_s1") < sweeps.index("sweep:e1_lr0.002_r4_s2"), "Every setting once first."
    morning = (work / "night" / "MORNING.md").read_text()
    assert "| untuned base |" in morning and "Best: e1_lr0.002_r" in morning and "--lora-r" in morning
    assert "| e1_lr0.002_r4 | 2 |" in morning, "Settings are averaged over their seeds."
    assert "Ready-to-chat model" in morning and (work / "night" / "final" / "merged").exists()
    assert not (work / "night" / "sweep" / "e1_lr0.002_r4_s1" / "merged").exists(), "Sweeps keep adapters only."

    again = run(TRAINING / "overnight.py", *common)
    assert "Sweep e1" not in again.stdout and "draft_lessons.py" not in again.stdout, "Finished steps are skipped."

    drafts = work / "critique_drafts.jsonl"
    run(TRAINING / "draft_lessons.py", "--model", tiny, "--model-license", "t", "--topics", topics, "--out", drafts,
        "--min-score", "0", "--max-new-tokens", "10")
    run(TRAINING / "critique_drafts.py", "--model", tiny, "--drafts", drafts, "--max-new-tokens", "8")
    rows = [json.loads(line) for line in drafts.read_text().splitlines()]
    assert rows and all("critique" in r for r in rows)
    shown = run(TRAINING / "review_lessons.py", "--queue", drafts, "--approved", work / "a.jsonl", "--reviewer", "T",
                stdin="q\n")
    assert "Fact-check" in shown.stdout

    from overnight import parse_until
    from datetime import datetime
    night = datetime(2026, 12, 12, 2, 35)
    assert parse_until("12:00", night) == datetime(2026, 12, 12, 12, 0), "Later today."
    assert parse_until("01:00", night) == datetime(2026, 12, 13, 1, 0), "Already passed means tomorrow."
    try:
        parse_until("noon", night)
        raise AssertionError("A bad time should be refused.")
    except SystemExit as error:
        assert "12:00" in str(error)
    print("test_overnight ... passed")


def main():
    test_schema()
    work = Path(tempfile.mkdtemp(prefix="opendoor_lesson_pipeline_"))
    try:
        ft = test_clean(work)
        if all(importlib.util.find_spec(m) for m in ("torch", "transformers", "tokenizers")):
            tiny = make_tiny_model(work)
            test_draft_review_build(work, ft, tiny)
            test_question_edits(work)
            test_mentor_schema()
            test_reference_drafts(work, tiny)
            test_chat_model(work, tiny)
            test_evaluate(work, tiny)
            test_overnight(work, ft, tiny)
        else:
            print("model-based tests skipped (pip install -r requirements-train.txt)")
        print("\nAll lesson pipeline smoke tests passed.")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
