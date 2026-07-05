# OpenDoor Bug Backlog

## Severity Levels

- P0: App crash or deployment blocker
- P1: Trust-breaking product behavior
- P2: Confusing UX or weak output
- P3: Polish, style, or future improvement

---

## P0 Bugs

### P0-001: Streamlit deploy crashes on missing modules
Status: Watch
Cause: New files created locally but not committed.
Fix:
- Compile before push.
- `git status`
- `git ls-files | findstr /i "<filename>"`

### P0-002: Learning object importer schema mismatch
Status: Fix in progress
Cause: constants/function names mismatch between schema/store/validator.
Fix:
- Standardize names:
  - `VALID_OBJECT_TYPES`
  - `VALID_DIFFICULTIES`
  - `VALID_SAFETY_LEVELS`
  - `learning_object_from_dict`
  - `learning_object_to_dict`

---

## P1 Bugs

### P1-001: Fake confidence in Quick Answer
Status: Active
Problem:
OpenDoor sometimes routes unknown quick questions into a learning placeholder instead of admitting it lacks the card.

Expected:
Known answer -> direct answer.
Unknown answer -> say content is not loaded yet and offer Build Lesson.
Unclear input -> clarification.

### P1-002: Bad typo interpretation
Status: Active
Problem:
OpenDoor may convert misspelled unknown input into fake topics.

Expected:
Low-confidence requests ask clarification.

### P1-003: Unsupported factual questions feel dead-ended
Status: Active
Problem:
Unknown quick questions say "not in quick-answer mode yet" but do not feel engaging.

Expected:
Offer:
- Build lesson
- Add missing card
- Explain related topic
- Ask clarification

---

## P2 Bugs

### P2-001: Home page still feels form-heavy
Status: Planned
Fix:
Add Yggdrasil branch shell above action center.

### P2-002: Achievements missing
Status: Planned
Fix:
Add achievement engine and page.

### P2-003: No visible new-session flow
Status: Planned
Fix:
Add sidebar "Start New Session" that snapshots state and clears heavy session data.

### P2-004: Build Lesson still feels templated
Status: Active
Fix:
Use learning objects, source chunks, misconceptions, and profile context.

### P2-005: Mobile visual density
Status: Planned
Fix:
Shorter cards, smaller sections, collapsible branches.

---

## P3 Bugs / Improvements

### P3-001: Full Yggdrasil motion UI
Status: Later
Reason:
Needs JS/React or custom component. Do not block beta.

### P3-002: React/Next.js migration
Status: Later
Reason:
Migrate after interaction model is proven.

### P3-003: Source citation layer
Status: Later
Reason:
Needed for trust once source ingestion grows.

### P3-004: Public beta feedback form
Status: Planned
Fix:
Add structured feedback form with:
- input
- expected
- actual
- severity
- screenshot link

## P2-006: Yggdrasil hero feels like a graphic, not a map.

Severity: P2
Status: applied

Fix:
- add realm nodes into tree
- remove duplicate bottom cards
- add selected realm panel

## P2-007: Sidebar feels default/bland.

Severity: P2
Status: applied

Fix:
- add command-deck styling
- show user/profile/realm status
- hide admin/debug from non-admin

## P3-005: True scroll-driven 3D interface.

Severity: P3
Status: planned

Reason:
Requires React/Next.js or a custom component after Streamlit flow is validated.


## P2-008: Conversation memory is too shallow.

Severity: P2
Status: applied

Fix:
- load local conversation datasets
- retrieve relevant examples for quick answers and chat
- add smoke tests before adding larger datasets

## P2-009: Start Here requires mouse submit.

Severity: P2
Status: applied

Fix:
- use Enter-submit behavior for Start Here
- keep button submit and clear controls

## P2-010: Yggdrasil map feels boxed and tacky.

Severity: P2
Status: applied

Fix:
- replace boxed diagram with CSS/SVG living tree
- add roots, cosmic ring, branch nodes, selected-branch glow, and scroll preview cards
- keep selectedRealmId as the single selected realm state

## P1-004: API needs app security before wider beta.

Severity: P1
Status: applied

Fix:
- add request-size limits, optional API-key auth, CORS allowlist, rate limiting, security headers, and API input validation
- keep stricter API-key enforcement opt-in for local beta
