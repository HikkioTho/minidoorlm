"""Search OpenDoor's trusted material so the model answers from it.

Sources, each labeled so answers can say where facts came from:
  - OpenDoor's notes (data/learning_packs), written and checked by hand
  - lessons a person reviewed and approved (data/finetune/approved.jsonl and
    the cleaned originals)
  - imported datasets (data/datasets/*/reference.jsonl), with their licenses

Ranking is BM25 over words: no extra packages, fast for tens of thousands of
notes, and predictable. `grounding_prompt` turns the best matches into the
instructions the model sees.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent

STOPWORDS = set("""
a an and are as at be by can could do does for from had has have how i if in into is it its me my of on or our
should so that the their them then there these they this to was we were what when where which who why will with
would you your about tell teach explain learn know want need help please give show make get much many any some
""".split())


def tokenize(text: str) -> List[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    tokens = []
    for word in words:
        if word in STOPWORDS or len(word) < 2:
            continue
        if len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        tokens.append(word)
    return tokens


@dataclass
class Note:
    text: str
    source: str  # e.g. "OpenDoor notes", "approved lesson", "dataset gsm8k (MIT)"
    title: str


@dataclass
class Match:
    note: Note
    score: float


def pack_notes(root: Path) -> Iterable[Note]:
    for path in sorted(root.glob("**/*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for obj in data.get("learning_objects", []):
            parts = [obj.get("content", ""), obj.get("answer", "")]
            parts += [f"Common mistake: {m}" for m in obj.get("misconceptions", [])]
            text = " ".join(p for p in parts if p).strip()
            if text:
                yield Note(text=text, source="OpenDoor notes", title=obj.get("topic", ""))


def lesson_notes(path: Path, label: str) -> Iterable[Note]:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("status") not in (None, "approved"):
            continue
        provenance = row.get("provenance", {})
        if provenance.get("drafted_by") and not provenance.get("reviewed"):
            continue
        messages = row.get("messages", [])
        question = next((m["content"] for m in messages if m["role"] == "user"), "")
        answer = next((m["content"] for m in messages if m["role"] == "assistant"), "")
        if answer and not answer.lstrip().startswith("Clarify"):
            yield Note(text=answer, source=label, title=question)


def dataset_notes(root: Path) -> Iterable[Note]:
    for path in sorted(root.glob("*/reference.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                ref = json.loads(line)
                yield Note(text=ref["answer"], title=ref["question"],
                           source=f"dataset {ref.get('dataset', path.parent.name)} ({ref.get('license', '?')})")


class NotesIndex:
    def __init__(self, notes: List[Note], k1: float = 1.4, b: float = 0.75):
        self.notes = notes
        self.k1, self.b = k1, b
        self.docs = [Counter(tokenize(f"{n.title} {n.title} {n.text}")) for n in notes]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg_length = (sum(self.lengths) / len(self.lengths)) if self.lengths else 1.0
        df = Counter(term for doc in self.docs for term in doc)
        total = len(self.docs)
        self.idf = {term: math.log(1 + (total - count + 0.5) / (count + 0.5)) for term, count in df.items()}

    @classmethod
    def from_repo(cls, root: Path = REPO_ROOT, extra_lessons: Optional[List[Path]] = None) -> "NotesIndex":
        notes = list(pack_notes(root / "data" / "learning_packs"))
        for path in [root / "data/finetune/approved.jsonl", root / "data/finetune/cleaned.jsonl",
                     *(extra_lessons or [])]:
            notes += list(lesson_notes(path, "approved lesson"))
        notes += list(dataset_notes(root / "data" / "datasets"))
        # The same text can arrive from more than one file; keep it once.
        unique = {}
        for note in notes:
            unique.setdefault(note.text.strip().lower(), note)
        return cls(list(unique.values()))

    def search(self, query: str, top: int = 3, min_score: float = 2.5, min_coverage: float = 0.6) -> List[Match]:
        asked = set(tokenize(query))
        terms = [t for t in tokenize(query) if t in self.idf]
        if not terms:
            return []
        # Words no note contains count as the rarest of all: if the question
        # is about "solar systems", a note that only shares "system" and
        # "form" must not win.
        unknown_weight = math.log(1 + len(self.docs) + 0.5)
        weight = {t: self.idf.get(t, unknown_weight) for t in asked}
        total_weight = sum(weight.values()) or 1.0
        scored = []
        for index, doc in enumerate(self.docs):
            score = 0.0
            for term in terms:
                tf = doc.get(term)
                if tf:
                    norm = tf + self.k1 * (1 - self.b + self.b * self.lengths[index] / self.avg_length)
                    score += self.idf[term] * tf * (self.k1 + 1) / norm
            # A note has to cover most of the question's important words.
            coverage = sum(weight[t] for t in asked if t in doc) / total_weight
            if score >= min_score and coverage >= min_coverage:
                scored.append(Match(self.notes[index], round(score, 2)))
        scored.sort(key=lambda m: -m.score)
        return scored[:top]


def grounding_prompt(matches: List[Match], max_chars: int = 2400) -> Optional[str]:
    """System instructions that hand the model the matching notes, or None
    when nothing relevant was found (the model then answers as trained)."""
    if not matches:
        return None
    blocks, used = [], 0
    for number, match in enumerate(matches, 1):
        text = " ".join(match.note.text.split())
        text = text[: max(200, max_chars - used)]
        used += len(text)
        blocks.append(f"[{number}] {match.note.title} ({match.note.source}): {text}")
        if used >= max_chars:
            break
    return ("You are OpenDoor, a careful tutor for learners aged 13 and up. These notes were checked by "
            "OpenDoor. Use them for facts and never contradict them. If they don't cover part of the question, "
            "only say what you are sure of, and never invent numbers, laws or quotes. Answer in OpenDoor's "
            "usual format.\n\n" + "\n".join(blocks))
