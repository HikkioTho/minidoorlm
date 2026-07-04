import csv
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Mapping, Sequence

from conversation_dataset_store import DEFAULT_CONVERSATION_DB, ConversationDatasetStore


SUPPORTED_EXTENSIONS = {".csv", ".json", ".jsonl", ".md", ".txt"}
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "but",
    "by",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "me",
    "my",
    "of",
    "on",
    "or",
    "that",
    "the",
    "this",
    "to",
    "what",
    "when",
    "with",
    "you",
}
FOLLOW_UP_MARKERS = {
    "again",
    "also",
    "that",
    "those",
    "this",
    "it",
    "its",
    "they",
    "them",
    "simpler",
    "example",
    "more",
    "why",
    "explain",
    "continue",
}


@dataclass(frozen=True)
class ConversationExample:
    source: str
    title: str
    text: str
    tags: tuple[str, ...] = ()


def _repo_root() -> Path:
    return Path(__file__).resolve().parent


def _configured_dirs(extra_dirs: Sequence[str | Path] | None = None) -> list[Path]:
    root = _repo_root()
    dirs = [
        root / "datasets" / "conversation",
        root / "data" / "conversation",
    ]

    env_value = os.getenv("OPENDOOR_CONVERSATION_DATASETS", "")
    for item in env_value.split(os.pathsep):
        if item.strip():
            dirs.append(Path(item.strip()))

    if extra_dirs:
        dirs.extend(Path(item) for item in extra_dirs)

    seen: set[str] = set()
    unique_dirs: list[Path] = []
    for directory in dirs:
        resolved = str(directory.expanduser().resolve())
        if resolved not in seen:
            seen.add(resolved)
            unique_dirs.append(Path(resolved))
    return unique_dirs


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def _clean_text(value: object) -> str:
    return " ".join(str(value or "").replace("\r", "\n").split())


def _tokenize(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9][a-z0-9_'-]*", text.lower())
        if len(token) > 1 and token not in STOPWORDS
    }


def _coerce_tags(value: object) -> tuple[str, ...]:
    if isinstance(value, list):
        return tuple(_clean_text(item) for item in value if _clean_text(item))
    if isinstance(value, str):
        return tuple(item.strip() for item in value.split(",") if item.strip())
    return ()


def _record_to_example(record: Mapping[str, object], path: Path, index: int) -> ConversationExample | None:
    title = _clean_text(
        record.get("title")
        or record.get("name")
        or record.get("intent")
        or record.get("topic")
        or f"{path.stem} #{index + 1}"
    )
    tags = _coerce_tags(record.get("tags") or record.get("tag") or record.get("labels"))

    messages = record.get("messages")
    if isinstance(messages, list):
        lines = []
        for message in messages:
            if isinstance(message, Mapping):
                role = _clean_text(message.get("role") or "message")
                content = _clean_text(message.get("content") or message.get("text"))
                if content:
                    lines.append(f"{role}: {content}")
            elif _clean_text(message):
                lines.append(_clean_text(message))
        text = "\n".join(lines)
    else:
        prompt = _clean_text(
            record.get("prompt")
            or record.get("question")
            or record.get("user")
            or record.get("input")
        )
        response = _clean_text(
            record.get("response")
            or record.get("answer")
            or record.get("assistant")
            or record.get("output")
        )
        text = _clean_text(record.get("text") or record.get("content"))
        if prompt and response:
            text = f"User: {prompt}\nAssistant: {response}"
        elif prompt and not text:
            text = f"User: {prompt}"
        elif response and not text:
            text = f"Assistant: {response}"

    if not text:
        return None

    return ConversationExample(
        source=str(path.relative_to(_repo_root()) if path.is_relative_to(_repo_root()) else path),
        title=title[:120],
        text=text[:1800],
        tags=tags,
    )


def _load_json(path: Path) -> list[ConversationExample]:
    raw = json.loads(_read_text(path))
    if isinstance(raw, dict):
        if isinstance(raw.get("examples"), list):
            records = raw["examples"]
        elif isinstance(raw.get("items"), list):
            records = raw["items"]
        else:
            records = [raw]
    elif isinstance(raw, list):
        records = raw
    else:
        records = []

    examples: list[ConversationExample] = []
    for index, record in enumerate(records):
        if isinstance(record, Mapping):
            example = _record_to_example(record, path, index)
            if example:
                examples.append(example)
    return examples


def _load_jsonl(path: Path) -> list[ConversationExample]:
    examples: list[ConversationExample] = []
    for index, line in enumerate(_read_text(path).splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, Mapping):
            example = _record_to_example(record, path, index)
            if example:
                examples.append(example)
    return examples


def _load_csv(path: Path) -> list[ConversationExample]:
    examples: list[ConversationExample] = []
    with path.open("r", encoding="utf-8-sig", newline="", errors="replace") as handle:
        for index, record in enumerate(csv.DictReader(handle)):
            example = _record_to_example(record, path, index)
            if example:
                examples.append(example)
    return examples


def _load_text_chunks(path: Path) -> list[ConversationExample]:
    chunks = [
        _clean_text(chunk)
        for chunk in re.split(r"\n\s*\n+", _read_text(path))
        if _clean_text(chunk)
    ]
    examples: list[ConversationExample] = []
    for index, chunk in enumerate(chunks):
        examples.append(
            ConversationExample(
                source=str(path.relative_to(_repo_root()) if path.is_relative_to(_repo_root()) else path),
                title=f"{path.stem} #{index + 1}",
                text=chunk[:1800],
                tags=(),
            )
        )
    return examples


def _load_file(path: Path) -> list[ConversationExample]:
    if path.suffix.lower() == ".json":
        return _load_json(path)
    if path.suffix.lower() == ".jsonl":
        return _load_jsonl(path)
    if path.suffix.lower() == ".csv":
        return _load_csv(path)
    if path.suffix.lower() in {".md", ".txt"}:
        return _load_text_chunks(path)
    return []


def iter_conversation_files(extra_dirs: Sequence[str | Path] | None = None) -> Iterable[Path]:
    for directory in _configured_dirs(extra_dirs):
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*")):
            if path.name.lower() == "readme.md":
                continue
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
                yield path


def load_conversation_examples(
    extra_dirs: Sequence[str | Path] | None = None,
    max_examples: int = 1200,
) -> list[ConversationExample]:
    examples: list[ConversationExample] = []
    for path in iter_conversation_files(extra_dirs):
        try:
            examples.extend(_load_file(path))
        except Exception:
            continue
        if len(examples) >= max_examples:
            break
    return examples[:max_examples]


def _example_to_mapping(example: ConversationExample) -> dict[str, object]:
    return {
        "source": example.source,
        "title": example.title,
        "text": example.text,
        "tags": list(example.tags),
    }


def ensure_conversation_store_loaded(extra_dirs: Sequence[str | Path] | None = None) -> ConversationDatasetStore:
    store = ConversationDatasetStore(DEFAULT_CONVERSATION_DB)
    store.initialize()

    if store.count() == 0:
        store.bulk_upsert(_example_to_mapping(item) for item in load_conversation_examples(extra_dirs=extra_dirs))

    return store


def build_contextual_query(message: str, history: Sequence[Mapping[str, str]] | None = None) -> str:
    clean_message = _clean_text(message)
    history = history or []
    tokens = _tokenize(clean_message)
    looks_like_followup = len(tokens) <= 6 or bool(tokens & FOLLOW_UP_MARKERS)

    if not looks_like_followup:
        return clean_message

    recent_user_turns = [
        _clean_text(item.get("content"))
        for item in history[-8:]
        if item.get("role") == "user" and _clean_text(item.get("content"))
    ]

    if not recent_user_turns:
        return clean_message

    return f"Previous user context: {' '.join(recent_user_turns[-2:])}\nCurrent user: {clean_message}"


def _score_example(query_tokens: set[str], history_tokens: set[str], example: ConversationExample) -> float:
    example_tokens = _tokenize(" ".join([example.title, example.text, " ".join(example.tags)]))
    if not example_tokens:
        return 0.0
    query_overlap = len(query_tokens & example_tokens)
    history_overlap = len(history_tokens & example_tokens)
    tag_overlap = len(query_tokens & _tokenize(" ".join(example.tags)))
    return (query_overlap * 3.0) + history_overlap + (tag_overlap * 1.5)


def retrieve_conversation_context(
    message: str,
    history: Sequence[Mapping[str, str]] | None = None,
    limit: int = 3,
    extra_dirs: Sequence[str | Path] | None = None,
) -> list[dict[str, object]]:
    contextual_query = build_contextual_query(message, history=history)
    store = ensure_conversation_store_loaded(extra_dirs=extra_dirs)
    sql_hits = store.search(contextual_query, history=history, limit=limit)

    if sql_hits:
        return sql_hits

    query_tokens = _tokenize(contextual_query)
    history_tokens = _tokenize(" ".join(_clean_text(item.get("content")) for item in (history or [])[-8:]))

    scored: list[tuple[float, ConversationExample]] = []
    for example in load_conversation_examples(extra_dirs=extra_dirs):
        score = _score_example(query_tokens, history_tokens, example)
        if score > 0:
            scored.append((score, example))

    scored.sort(key=lambda item: item[0], reverse=True)
    hits: list[dict[str, object]] = []
    for score, example in scored[:limit]:
        hits.append(
            {
                "score": round(score, 2),
                "source": example.source,
                "title": example.title,
                "text": example.text,
                "tags": list(example.tags),
            }
        )
    return hits


def format_conversation_context(hits: Sequence[Mapping[str, object]]) -> str:
    lines: list[str] = []
    for hit in hits:
        text = _clean_text(hit.get("text"))
        if len(text) > 280:
            text = text[:277].rstrip() + "..."
        title = _clean_text(hit.get("title") or "Conversation example")
        source = _clean_text(hit.get("source") or "local dataset")
        lines.append(f"- {title} ({source}): {text}")
    return "\n".join(lines)


def conversation_dataset_status(extra_dirs: Sequence[str | Path] | None = None) -> dict[str, object]:
    files = list(iter_conversation_files(extra_dirs=extra_dirs))
    examples = load_conversation_examples(extra_dirs=extra_dirs)
    sources = sorted({example.source for example in examples})
    active_dirs = [str(path) for path in _configured_dirs(extra_dirs) if path.exists()]
    store = ensure_conversation_store_loaded(extra_dirs=extra_dirs)
    sql_examples = store.count()
    return {
        "directories": active_dirs,
        "files": len(files),
        "examples": sql_examples or len(examples),
        "file_examples": len(examples),
        "sql_examples": sql_examples,
        "db_path": str(DEFAULT_CONVERSATION_DB),
        "sources": sources,
    }
