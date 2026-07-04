# Conversation Dataset SQL Layer

## Purpose

OpenDoor can improve conversational continuity by retrieving approved local examples at runtime. This is retrieval and context enrichment, not model training.

## Storage

- Seed/source files live under `datasets/conversation/`.
- Runtime SQL lives at `runtime/conversation/opendoor_conversation.sqlite3`.
- Runtime databases are ignored by git.

## Supported Import Formats

- `.jsonl`
- `.json`
- `.csv`
- `.txt`
- `.md`

`README.md` files are skipped during import.

## Python-First Flow

1. `conversation_dataset_loader.py` reads approved dataset files.
2. `conversation_dataset_importer.py` imports examples into SQLite.
3. `conversation_dataset_store.py` searches SQL examples.
4. `opendoor_beta.py` and `backend_api.py` retrieve conversation context before formatting quick answers.

## Verification

- `python conversation_dataset_importer.py`
- `python tests/conversation_dataset_smoke_test.py`
- `python tests/conversation_sql_smoke_test.py`
- `GET /api/conversation-datasets`

## Guardrail

Do not claim training or fine-tuning has happened from this layer alone. Add measured evals before claiming conversation quality improvement.
