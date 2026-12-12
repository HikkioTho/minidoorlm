"""Turn large text sources into token shards for training.

    python training/prepare_data.py --manifest training/sources.json --out data/shards/run1

Reads every source listed in the manifest (text files, folders of text
files, or JSONL), cleans and de-duplicates documents, trains a byte-level
BPE tokenizer (or reuses one), and writes the tokens as numbered binary
shards the trainer reads straight from disk. Memory use stays flat no
matter how big the sources are: documents are streamed, and only a 16-byte
fingerprint per document is kept for de-duplication.

Rules this script enforces:
  - Every source must name its license. Train only on data you may use.
  - Learner data is never training data: paths under runtime/, uploads/,
    data/profiles/, logs/ or tmp/ are refused (the Terms promise this).

Output folder:
  tokenizer.json         the tokenizer (load with tokenizers.Tokenizer)
  train_00000.bin ...    uint16 tokens, documents separated by <|endoftext|>
  val_00000.bin          held-out documents (about 0.5%), never trained on
  meta.json              vocab size, token counts, sources and licenses
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, List, Optional

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
END_OF_TEXT = "<|endoftext|>"
TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".text"}
JSONL_SUFFIXES = {".jsonl", ".ndjson"}

# Folders that hold learner data. Never train on them.
FORBIDDEN_DIRS = ("runtime", "uploads", "data/profiles", "logs", "tmp")
UNACCEPTABLE_LICENSES = {"", "unknown", "none", "n/a", "na", "?", "todo"}


@dataclass
class Source:
    name: str
    path: Path
    license: str
    format: str = "auto"  # auto | text | jsonl
    text_field: str = "text"
    split_on: Optional[str] = None  # split text files into documents on this marker


@dataclass
class Stats:
    documents_seen: int = 0
    documents_kept: int = 0
    duplicates: int = 0
    too_short: int = 0
    train_tokens: int = 0
    val_tokens: int = 0
    per_source: dict = field(default_factory=dict)


# ---------- manifest ----------


def load_manifest(path: Path) -> List[Source]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    sources = []

    for entry in payload.get("sources", []):
        source_path = Path(entry["path"])
        if not source_path.is_absolute():
            source_path = (path.parent / source_path).resolve()

        source = Source(
            name=str(entry.get("name") or source_path.name),
            path=source_path,
            license=str(entry.get("license", "")).strip(),
            format=str(entry.get("format", "auto")),
            text_field=str(entry.get("text_field", "text")),
            split_on=entry.get("split_on"),
        )
        check_source_allowed(source)
        sources.append(source)

    if not sources:
        raise SystemExit("The manifest lists no sources.")
    return sources


def check_source_allowed(source: Source) -> None:
    if source.license.lower() in UNACCEPTABLE_LICENSES:
        raise SystemExit(
            f"Source '{source.name}' has no license. Add the license you're using it under "
            "(for example 'CC BY 4.0' or 'public domain'). Train only on data you may use."
        )

    resolved = source.path.resolve()
    for folder in FORBIDDEN_DIRS:
        forbidden = (REPO_ROOT / folder).resolve()
        if resolved == forbidden or forbidden in resolved.parents:
            raise SystemExit(
                f"Source '{source.name}' points into {folder}/, which holds learner data. "
                "OpenDoor never trains on learner data."
            )

    if not resolved.exists():
        raise SystemExit(f"Source '{source.name}' not found: {resolved}")


# ---------- reading and cleaning ----------

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BLANK_RUNS = re.compile(r"\n{3,}")
_SPACE_RUNS = re.compile(r"[ \t]+\n")


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = _CONTROL.sub("", text)
    text = _SPACE_RUNS.sub("\n", text)
    text = _BLANK_RUNS.sub("\n\n", text)
    # The document separator must never appear inside a document.
    return text.replace(END_OF_TEXT, "").strip()


def iter_files(path: Path, suffixes: set) -> Iterator[Path]:
    if path.is_file():
        yield path
        return
    for file in sorted(path.rglob("*")):
        if file.is_file() and file.suffix.lower() in suffixes:
            yield file


def iter_documents(source: Source) -> Iterator[str]:
    fmt = source.format
    if fmt == "auto":
        if source.path.is_file():
            fmt = "jsonl" if source.path.suffix.lower() in JSONL_SUFFIXES else "text"
        else:
            fmt = "mixed"

    if fmt in ("jsonl", "mixed"):
        for file in iter_files(source.path, JSONL_SUFFIXES):
            with file.open(encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        value = json.loads(line).get(source.text_field, "")
                    except (json.JSONDecodeError, AttributeError):
                        continue
                    if isinstance(value, str):
                        yield value

    if fmt in ("text", "mixed"):
        for file in iter_files(source.path, TEXT_SUFFIXES):
            text = file.read_text(encoding="utf-8", errors="replace")
            if source.split_on:
                for part in text.split(source.split_on):
                    yield part
            else:
                yield text


def fingerprint(text: str) -> bytes:
    normalized = " ".join(text.lower().split())
    return hashlib.blake2b(normalized.encode("utf-8"), digest_size=16).digest()


def is_validation(digest: bytes, val_fraction: float) -> bool:
    # Deterministic: the same document always lands in the same split.
    return int.from_bytes(digest[:4], "big") / 0xFFFFFFFF < val_fraction


def iter_clean_documents(sources: List[Source], min_chars: int, stats: Optional[Stats] = None):
    """Yield (source name, document, digest) for kept documents, skipping
    duplicates across all sources."""

    seen = set()
    for source in sources:
        for raw in iter_documents(source):
            if stats:
                stats.documents_seen += 1
            text = clean_text(raw)
            if len(text) < min_chars:
                if stats:
                    stats.too_short += 1
                continue
            digest = fingerprint(text)
            if digest in seen:
                if stats:
                    stats.duplicates += 1
                continue
            seen.add(digest)
            if stats:
                stats.documents_kept += 1
                stats.per_source[source.name] = stats.per_source.get(source.name, 0) + 1
            yield source.name, text, digest


# ---------- tokenizer ----------


def train_tokenizer(sources: List[Source], vocab_size: int, min_chars: int, sample_chars: int):
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers

    tokenizer = Tokenizer(models.BPE())
    tokenizer.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tokenizer.decoder = decoders.ByteLevel()
    trainer = trainers.BpeTrainer(
        vocab_size=vocab_size,
        special_tokens=[END_OF_TEXT],
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
        show_progress=False,
    )

    def sample() -> Iterator[str]:
        used = 0
        for _, text, _ in iter_clean_documents(sources, min_chars):
            yield text
            used += len(text)
            if used >= sample_chars:
                return

    tokenizer.train_from_iterator(sample(), trainer=trainer)
    return tokenizer


# ---------- shards ----------


class ShardWriter:
    """Buffers tokens and writes uint16 shards of a fixed size."""

    def __init__(self, out_dir: Path, prefix: str, shard_tokens: int):
        self.out_dir = out_dir
        self.prefix = prefix
        self.shard_tokens = shard_tokens
        self.buffer = np.empty(shard_tokens, dtype=np.uint16)
        self.filled = 0
        self.index = 0
        self.total = 0
        self.files: List[str] = []

    def add(self, tokens: List[int]) -> None:
        array = np.asarray(tokens, dtype=np.uint16)
        while len(array):
            room = self.shard_tokens - self.filled
            take = array[:room]
            self.buffer[self.filled:self.filled + len(take)] = take
            self.filled += len(take)
            array = array[room:]
            if self.filled == self.shard_tokens:
                self.flush()

    def flush(self) -> None:
        if not self.filled:
            return
        name = f"{self.prefix}_{self.index:05d}.bin"
        self.buffer[: self.filled].tofile(self.out_dir / name)
        self.files.append(name)
        self.total += self.filled
        self.index += 1
        self.filled = 0


def write_shards(sources, tokenizer, out_dir: Path, args, stats: Stats) -> dict:
    eot = tokenizer.token_to_id(END_OF_TEXT)
    train = ShardWriter(out_dir, "train", args.shard_tokens)
    val = ShardWriter(out_dir, "val", args.shard_tokens)

    batch_texts, batch_targets = [], []
    started = time.time()

    def encode_batch():
        for encoding, writer in zip(tokenizer.encode_batch(batch_texts), batch_targets):
            writer.add(encoding.ids + [eot])
        batch_texts.clear()
        batch_targets.clear()

    for _, text, digest in iter_clean_documents(sources, args.min_chars, stats):
        batch_texts.append(text)
        batch_targets.append(val if is_validation(digest, args.val_fraction) else train)
        if len(batch_texts) >= 512:
            encode_batch()
            if stats.documents_kept % 50_000 < 512:
                elapsed = max(time.time() - started, 1e-6)
                print(f"  {stats.documents_kept:,} documents, {train.total + train.filled:,} train tokens, "
                      f"{stats.documents_kept / elapsed:,.0f} docs/s", flush=True)
    if batch_texts:
        encode_batch()

    train.flush()
    val.flush()

    # Tiny corpora can leave validation empty; borrow the last train shard's
    # tail so evaluation always has something held out from the start.
    if val.total == 0 and train.files:
        last = out_dir / train.files[-1]
        tokens = np.fromfile(last, dtype=np.uint16)
        cut = max(len(tokens) // 10, 1)
        tokens[-cut:].tofile(out_dir / "val_00000.bin")
        tokens[:-cut].tofile(last)
        val.files, val.total = ["val_00000.bin"], cut
        train.total -= cut

    stats.train_tokens, stats.val_tokens = train.total, val.total
    return {"train": train.files, "val": val.files}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", required=True, type=Path, help="JSON file listing sources and licenses.")
    parser.add_argument("--out", required=True, type=Path, help="Output folder for tokenizer and shards.")
    parser.add_argument("--tokenizer", type=Path, help="Reuse this tokenizer.json instead of training one.")
    parser.add_argument("--vocab-size", type=int, default=32000)
    parser.add_argument("--tokenizer-sample-mb", type=float, default=500, help="Text used to train the tokenizer.")
    parser.add_argument("--min-chars", type=int, default=50, help="Drop documents shorter than this.")
    parser.add_argument("--val-fraction", type=float, default=0.005)
    parser.add_argument("--shard-tokens", type=int, default=100_000_000, help="Tokens per shard (~200 MB).")
    args = parser.parse_args(argv)

    if args.vocab_size > 65535:
        raise SystemExit("--vocab-size must be at most 65535 (tokens are stored as uint16).")

    sources = load_manifest(args.manifest)
    args.out.mkdir(parents=True, exist_ok=True)
    if any(args.out.glob("*.bin")):
        raise SystemExit(f"{args.out} already has shards. Use a new folder for each prepared dataset.")

    print(f"Sources: {', '.join(f'{s.name} ({s.license})' for s in sources)}")

    if args.tokenizer:
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(args.tokenizer))
        print(f"Using tokenizer {args.tokenizer}")
    else:
        print(f"Training a {args.vocab_size:,}-token BPE tokenizer on up to {args.tokenizer_sample_mb:g} MB...")
        tokenizer = train_tokenizer(sources, args.vocab_size, args.min_chars, int(args.tokenizer_sample_mb * 1_000_000))
    if tokenizer.token_to_id(END_OF_TEXT) is None:
        raise SystemExit(f"The tokenizer has no {END_OF_TEXT} token.")
    if tokenizer.get_vocab_size() > 65535:
        raise SystemExit("The tokenizer's vocabulary is larger than 65535 tokens.")
    tokenizer.save(str(args.out / "tokenizer.json"))

    print("Cleaning, de-duplicating and writing shards...")
    stats = Stats()
    files = write_shards(sources, tokenizer, args.out, args, stats)

    meta = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "tokenizer": "tokenizer.json",
        "vocab_size": tokenizer.get_vocab_size(),
        "end_of_text_id": tokenizer.token_to_id(END_OF_TEXT),
        "dtype": "uint16",
        "files": files,
        "train_tokens": stats.train_tokens,
        "val_tokens": stats.val_tokens,
        "documents": {
            "seen": stats.documents_seen,
            "kept": stats.documents_kept,
            "duplicates_removed": stats.duplicates,
            "too_short": stats.too_short,
            "per_source": stats.per_source,
        },
        "sources": [{"name": s.name, "path": str(s.path), "license": s.license} for s in sources],
    }
    (args.out / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(
        f"Done: {stats.documents_kept:,} documents kept ({stats.duplicates:,} duplicates, "
        f"{stats.too_short:,} too short), {stats.train_tokens:,} train / {stats.val_tokens:,} val tokens "
        f"in {len(files['train'])} + {len(files['val'])} shards."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
