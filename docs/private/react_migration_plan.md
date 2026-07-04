

# OpenDoor React Migration Plan

## Decision

Move premium motion experiments to React while keeping the Python OpenDoor brain. Python remains the main meat of OpenDoor.

Do not delete the Streamlit beta yet. Streamlit remains the local validation shell.
React becomes the motion-capable frontend shell.

## Split

React frontend:
- Yggdrasil map
- command sidebar
- Start Here input
- selected realm panel
- achievements shell
- future profile UI

Python API:
- quick answer engine
- lesson builder
- homework review
- RAG and learning objects later
- security/privacy helpers
- audit logs

## Do Not Fake Progress

The React shell is not the full product yet. Profile editor, persistent achievements,
source/RAG search, admin panels, and deeper privacy UI are staged follow-up work.
