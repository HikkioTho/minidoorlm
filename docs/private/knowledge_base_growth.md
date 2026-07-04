# Knowledge Base Growth

## Current Step

OpenDoor now has a curated foundation learning-object pack under `data/learning_packs/opendoor_foundation_seed.json`.

This is not model training. It is a local knowledge-base expansion that is imported into SQLite and searched by Python.

## Runtime Flow

1. `learning_search.py` checks the SQLite learning store.
2. If the store is empty, it imports JSON packs from `data/learning_packs/`.
3. `quick_answer_engine.py` searches the learning database before falling back to the generic unknown route.
4. The same store can later support lesson building, weak spot repair, and achievement recommendations.

## Domains Seeded

- Python programming
- SQL and SQLite
- APIs and FastAPI
- Streamlit
- Networking basics
- Science basics
- Electronics basics
- Plumbing/trades basics
- Study skills
- Career readiness

## Guardrail

Do not call this training. The better claim is: OpenDoor has a larger local retrieval-backed knowledge base.
