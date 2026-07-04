# Python-First Architecture

## Decision

Python stays the main meat of OpenDoor.

Streamlit remains the primary local beta surface. The learning logic, privacy controls, SQL storage, retrieval, quick-answer routing, homework review, and future model optimization work should live in Python first.

## React Role

React is allowed as an optional visual shell for motion-heavy UI that Streamlit cannot comfortably provide, especially the Yggdrasil world/map experience. React must call back into Python APIs for product logic.

## Current Split

Python:
- Streamlit beta app
- FastAPI bridge
- conversation dataset loader/importer/store
- SQLite runtime stores
- quick answers
- profile/privacy/security helpers
- lessons, homework, achievements, RAG, and eval scaffolding

React:
- optional visual preview
- motion-heavy Yggdrasil shell
- command-deck UI exploration
- Start Here preview wired to Python API

## Rule

Do not move core learning intelligence out of Python unless there is a specific, logged product reason.
