# OpenDoor

**Open the door. Find your house.**

OpenDoor is an adaptive AI learning engine. It is not meant to be just another chatbot.

The goal is to model how a learner learns, then use that model to generate personalized lessons, homework, learning questions, review schedules, projects, and next-best-action recommendations.

## Current beta

The public beta includes:

- Quick chat
- Learner profile creation
- Study and homework generation
- Intent normalization
- Learning questions
- Homework response review
- Local source retrieval when a knowledge base exists
- SQLite-backed learning-object seed knowledge base
- Guarded public beta mode
- Separate local-only clean lab mode



## Local React + Python run

Backend:

```bash
pip install -r requirements.txt
uvicorn backend_api:app --reload --port 8000
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Open:

```text
http://127.0.0.1:5173
```

## Core idea

Most AI tutors answer questions.

OpenDoor should model the learner.

The system is being built around:

- learner profiles
- concept graphs
- misconception tracking
- retention scheduling
- source-grounded learning
- project-based assessment
- next-best-action learning paths

## Public beta vs clean lab

`opendoor_beta.py` is the guarded public beta.

`opendoor_clean.py` is a local-only no-filter clean lab used for development and rebuilding. It should not be deployed publicly.

To run clean lab locally:

```powershell
$env:OPENDOOR_ALLOW_CLEAN_LAB="local"
streamlit run opendoor_clean.py --server.port 8503
```

## Friends beta deploy

The fastest beta path is the Python Streamlit app:

```bash
streamlit run opendoor_beta.py
```

For Streamlit Community Cloud:

- Repository: `HikkioTho/minidoorlm`
- Branch: `main`
- Main file: `opendoor_beta.py`
- Python dependencies: `requirements.txt`

Recommended beta environment:

```text
OPENDOOR_ENV=public_beta
OPENDOOR_SHOW_DEBUG_ERRORS=false
OPENDOOR_SHOW_ADMIN_DIAGNOSTICS=false
OPENDOOR_LOCAL_ADMIN=false
OPENDOOR_ADMIN_EMAILS=you@example.com
OPENDOOR_ALLOW_ASSIGNMENT_EXPORTS=false
```

For Render, use the included `render.yaml` blueprint. Add `OPENDOOR_ADMIN_EMAILS` in the Render dashboard before inviting testers.

Friend-beta warning: there is not real account login yet. Use trusted testers and avoid collecting sensitive student data until auth and persistent storage are hardened.
