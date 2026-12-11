"""Feeding loop: expands OpenDoor's knowledge base ecosystem from approved
local sources before a MiniDoorLM training run.

Pipeline (every step is idempotent -- safe to re-run at any time):

  1. Import every learning pack under data/learning_packs/ into the
     learning_objects SQLite store (upsert by id, never duplicates).
  2. Chunk approved local source files under data/sources/public/ into
     data/knowledge/knowledge_chunks.json (retrieval material for the
     quick-answer/RAG path).
  3. Convert every content-bearing learning object (concept_seed,
     quick_answer) into a MiniDoorLM training example in the same
     User:/OpenDoor: format the hand-written dataset already uses, and
     merge it with the existing corpus, de-duplicating by normalized
     text so re-running this never grows the file with repeats.
  4. Write the merged corpus to data/training/opendoor_teaching_examples_v4.txt
     and print a report of what changed.

This is deliberately the ONLY automated path that grows the training
corpus. It never invents content -- everything it adds already exists as
a reviewed learning pack (data/learning_packs/*.json) or an approved local
source file (data/sources/public/). To truly "feed" MiniDoorLM more
knowledge, add a learning pack or a source file and re-run this script;
it will pick it up. Nothing here calls out to the open web.

Run this before train_overnight.py / train.py so each run trains on the
latest knowledge base rather than a stale snapshot:

    python3 feed_knowledge_base.py
    python3 train_overnight.py --data data/training/opendoor_teaching_examples_v4.txt --hours 6
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List

from beta_config import get_beta_config, safe_display_path
from ingest_sources import build_chunks
from learning_object_schema import LearningObject
from learning_object_store import DEFAULT_LEARNING_DB, LearningObjectStore
from learning_pack_importer import DEFAULT_PACK_DIR, collect_pack_files, import_packs

BASE_DIR = Path(__file__).resolve().parent
BASE_DATASET = BASE_DIR / "data" / "training" / "opendoor_teaching_examples_v3.txt"
OUTPUT_DATASET = BASE_DIR / "data" / "training" / "opendoor_teaching_examples_v4.txt"
KNOWLEDGE_CHUNKS_OUT = BASE_DIR / "data" / "knowledge" / "knowledge_chunks.json"

CONTENT_OBJECT_TYPES = ["concept_seed", "quick_answer"]

DIFFICULTY_LABELS = {
    "beginner": "Beginner",
    "beginner_plus": "Beginner+",
    "intermediate": "Intermediate",
    "advanced": "Advanced",
    "expert": "Expert",
}


def parse_args():
    parser = argparse.ArgumentParser(
        description="Expand the MiniDoorLM knowledge base from learning packs and approved sources."
    )
    parser.add_argument(
        "--base-dataset",
        type=Path,
        default=BASE_DATASET,
        help="Existing hand-written dataset to merge new examples into.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=OUTPUT_DATASET,
        help="Output path for the merged dataset.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_LEARNING_DB,
        help="SQLite path for the learning_objects store.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail if any learning pack has validation warnings.",
    )
    return parser.parse_args()


def normalize_block(block: str) -> str:
    return " ".join(block.split()).lower()


def prompt_key(block: str) -> str:
    """The learner prompt an example answers ("User: Teach me X."),
    normalized, so two different lessons for the same prompt are seen as
    duplicates rather than conflicting training targets."""

    for line in block.splitlines():
        if line.strip().lower().startswith("user:"):
            return " ".join(line.split(":", 1)[1].lower().rstrip(" .!?").split())
    return normalize_block(block)


def dedupe_by_prompt(examples: List[str]) -> List[str]:
    """One example per prompt. Keeps the fullest version (most text), in
    the position the prompt first appeared, so the order stays stable."""

    chosen: Dict[str, str] = {}
    order: List[str] = []

    for example in examples:
        key = prompt_key(example)
        if key not in chosen:
            order.append(key)
            chosen[key] = example
        elif len(normalize_block(example)) > len(normalize_block(chosen[key])):
            chosen[key] = example

    return [chosen[key] for key in order]


def in_pack_reference_problems(store: LearningObjectStore) -> List[str]:
    """Prerequisites/unlocks are free-text topic names by convention, but a
    reference that names another object's topic should use that object's
    id, so the two can be linked. Returns one message per mismatch."""

    objects = []
    for object_type in CONTENT_OBJECT_TYPES:
        objects.extend(store.list_by_type(object_type, limit=2000))

    ids = {item.id for item in objects}
    by_slug = {"_".join(item.topic.lower().split()): item.id for item in objects if item.topic}
    problems = []

    for item in objects:
        for field_name in ("prerequisites", "unlocks"):
            for reference in getattr(item, field_name, []) or []:
                slug = "_".join(str(reference).lower().split())
                if reference not in ids and slug in by_slug and by_slug[slug] != item.id:
                    problems.append(f"{item.id}.{field_name}: {reference!r} should be {by_slug[slug]!r}")

    return problems


def parse_examples(text: str) -> List[str]:
    """Split a dataset file back into its individual '### EXAMPLE START' blocks."""

    examples: List[str] = []

    for chunk in text.split("### EXAMPLE START"):
        chunk = chunk.strip()
        if chunk:
            examples.append("### EXAMPLE START\n" + chunk)

    return examples


def learning_object_to_example(item: LearningObject) -> str:
    """Render one content-bearing learning object as a training example.

    Returns "" when the object has no real teaching content -- callers
    should skip those rather than emit an empty/fabricated lesson.
    """

    content = item.content.strip()
    if not content:
        return ""

    topic = (item.topic or item.id or "this topic").strip()
    level = DIFFICULTY_LABELS.get(item.difficulty, "Beginner")
    mode_source = (item.category or item.domain or "concept").strip().lower()
    mode = "_".join(mode_source.split()) + "_learning" if mode_source else "concept_learning"

    lines = [
        "### EXAMPLE START",
        f"User: Teach me {topic}.",
        "OpenDoor:",
        f"Door opened: {topic}.",
        f"Level: {level}.",
        f"Learning Mode: {mode}.",
        f"First Lesson: {content}",
    ]

    if item.misconceptions:
        lines.append(f"Common Misconception: {item.misconceptions[0].strip()}")

    analogy = ""
    if isinstance(item.metadata, dict):
        analogy = str(item.metadata.get("analogy", "")).strip()
    if analogy:
        lines.append(f"Analogy: {analogy}")

    if item.learning_questions:
        question = item.learning_questions[0].strip()
        if question:
            lines.append(f"Active Recall: {question}")

    lines.append("<END>")
    return "\n".join(lines)


def collect_new_examples(store: LearningObjectStore) -> List[str]:
    generated: List[str] = []

    for object_type in CONTENT_OBJECT_TYPES:
        for item in store.list_by_type(object_type, limit=2000):
            example = learning_object_to_example(item)
            if example:
                generated.append(example)

    return generated


def run(args) -> Dict[str, object]:
    config = get_beta_config()

    # 1. Import every learning pack (idempotent upsert by id).
    pack_files = collect_pack_files(None, DEFAULT_PACK_DIR)
    imported_count = 0
    if pack_files:
        imported_count = import_packs(pack_files=pack_files, db_path=args.db, strict=args.strict)

    store = LearningObjectStore(args.db)
    store.initialize()
    total_objects = store.count()

    # 2. Chunk approved local sources for the RAG/quick-answer path.
    chunks = build_chunks(config.public_source_dir, max_chars=900, overlap_chars=120)
    KNOWLEDGE_CHUNKS_OUT.parent.mkdir(parents=True, exist_ok=True)
    KNOWLEDGE_CHUNKS_OUT.write_text(
        json.dumps(
            {
                "chunk_count": len(chunks),
                "source_dir": safe_display_path(config.public_source_dir),
                "chunks": [asdict(chunk) for chunk in chunks],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # 3. Convert content-bearing learning objects into training examples
    #    and merge with the existing hand-written dataset, de-duplicating.
    base_text = args.base_dataset.read_text(encoding="utf-8") if args.base_dataset.exists() else ""
    existing_examples = parse_examples(base_text)
    generated_examples = collect_new_examples(store)

    # One example per learner prompt: the base set and the generated set
    # both repeat prompts with different lessons, which would train two
    # conflicting answers to the same question.
    merged_examples = dedupe_by_prompt(existing_examples + generated_examples)
    existing_kept = dedupe_by_prompt(existing_examples)
    added_examples = [example for example in merged_examples if example not in existing_examples]
    reference_problems = in_pack_reference_problems(store)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n\n".join(merged_examples) + "\n", encoding="utf-8")

    return {
        "learning_packs_found": len(pack_files),
        "learning_objects_imported_this_run": imported_count,
        "learning_objects_total": total_objects,
        "source_chunks": len(chunks),
        "existing_examples": len(existing_examples),
        "duplicate_prompts_removed": len(existing_examples) + len(generated_examples) - len(merged_examples),
        "base_duplicates": len(existing_examples) - len(existing_kept),
        "in_pack_reference_problems": reference_problems,
        "new_examples_added": len(added_examples),
        "total_examples": len(merged_examples),
        "output_dataset": str(args.out),
        "knowledge_chunks_file": str(KNOWLEDGE_CHUNKS_OUT),
    }


def main() -> int:
    args = parse_args()
    report = run(args)

    print("")
    print("OpenDoor Knowledge Base Feeding Loop")
    print("-------------------------------------")
    for key, value in report.items():
        print(f"{key}: {value}")

    if report["in_pack_reference_problems"] and args.strict:
        print("")
        print("Strict mode: fix the references above so linked objects use each other's ids.")
        return 1

    if report["new_examples_added"] == 0:
        print("")
        print("No new examples this run. Add a learning pack under data/learning_packs/")
        print("or a source file under data/sources/public/, then run this again.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
