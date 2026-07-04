# OpenDoor Future Timeline

## Current Strategy

Do not switch to JavaScript only because the future UI sounds interactive.
First prove the interaction model in Streamlit.

The correct migration path:

1. Streamlit beta proves product logic.
2. SQLite learning object engine scales content.
3. Session memory and achievements prove engagement.
4. Yggdrasil shell proves navigation model.
5. React/Next.js rebuild happens only after the UX is proven.

---

## Phase 0: Stabilize Beta

Timeline: Now

Goals:
- No deploy crashes
- No fake quick-answer confidence
- Low-confidence clarification gate
- Compile before push
- Private backlog and timeline created

Deliverables:
- `docs/private/day0_reported_issues.md`
- `docs/private/bug_backlog.md`
- `docs/private/future_timeline.md`
- stable Git push process

---

## Phase 1: Learning Object Engine

Timeline: Immediate

Goals:
- SQLite learning object database
- Learning pack importer
- Search layer
- Seed test harness

Deliverables:
- `learning_object_schema.py`
- `learning_object_store.py`
- `learning_object_validator.py`
- `learning_search.py`
- `learning_pack_importer.py`
- `learning_seed_test.py`
- `data/learning_packs/core/core_seed_pack.json`

Success:
- 6 seed objects import cleanly
- quick answer searches learning objects
- database is ignored, packs are committed

---

## Phase 2: Memory-Safe Sessions + Achievements

Timeline: Next push

Goals:
- Start New Session button
- Snapshot old session
- Clear heavy chat state
- Preserve profile and next-best action
- Add achievements

Deliverables:
- `session_memory.py`
- `achievement_engine.py`
- Achievements page
- New Session sidebar action

Success:
- Chat clears but snapshot remains.
- User can see latest session summary.
- Achievements unlock.

---

## Phase 3: Yggdrasil Shell

Timeline: After Phase 2 passes

Goals:
- Door/tree-inspired Home shell
- Branch cards route to sections
- Sidebar remains fallback
- No heavy full-page loading

Deliverables:
- `yggdrasil_ui.py`
- Home branch router
- realm mapping:
  - Alfheim: Quick Answer
  - Midgard: Study Path
  - Niflheim: Weak Spots
  - Asgard: Achievements
  - Svartalfheim: Homework Forge
  - Jotunheim: Challenge Path

Success:
- User knows where to start.
- Interface feels distinct but still usable.
- Mobile does not break.

---

## Phase 4: Mass Learning Pack Expansion

Timeline: After learning object import is stable

Target:
- 500 quick-answer cards
- 500 concept seeds
- 500 misconception cards
- 500 learning question objects
- 250 project seeds
- 250 career path seeds

Domains:
- programming
- electronics
- cybersecurity
- math
- physics
- general science
- plumbing/trades
- mechanics
- career paths
- writing/worldbuilding

Success:
- Unknown quick-answer cases drop.
- Build Lesson feels less templated.
- Misconception repair improves.

---

## Phase 5: JS/React Migration Decision

Timeline: Later, not now

Trigger:
Only migrate when Streamlit can no longer support the proven interaction model.

Reasons to migrate:
- Real draggable branches
- Animated door/tree intro
- Persistent client-side state
- Better mobile layout
- Better performance for graph UI

Do not migrate if:
- The product logic is still unstable
- The learning object system is not integrated
- The beta still has fake-confidence bugs
