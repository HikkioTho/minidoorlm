# OpenDoor Day 0 Reported Issues

This file is internal product memory. Do not put secrets, user personal details, API keys, private health info, or private messages here.

## Day 0 beta issues

### 1. Home flow was confusing
- Users landed on Home and did not know where to type.
- Home showed learner model sections before making the starting action clear.
- Fix direction: Home should be an action center first, dashboard second.

### 2. Quick Answer was fake-smart
Examples:
- "what is 2+2" routed into a learning topic instead of answering.
- "whats the 1st law of therodnynamics" failed unless exact phrase matched.
- "what is the first rule of stock car racing" became a fake lesson-route answer.

Fix direction:
- Quick Answer must search calculator, learning objects, quick-answer cards, source chunks, and only then fall back.
- Unknown topics should not pretend to be answered.

### 3. Typo confidence bug
Examples:
- "how do i conlnog" became a made-up "Cohlnong" lesson.

Fix direction:
- Low-confidence input must trigger clarification.
- No lesson should be built from uncertain input.

### 4. Missing deployment module
- Streamlit Cloud crashed because `minidoor_persona.py` was not committed.

Fix direction:
- Compile before push.
- Use `git status` and `git ls-files` to verify new files are tracked.

### 5. Learning object Push 1 had naming mismatches
Examples:
- `learning_object_to_dict` missing.
- `VALID_DIFFICULTIES` vs `VALID_DIFFICULTY_LEVELS`.

Fix direction:
- Use stable schema names and compatibility aliases.
- Compile every new module before commit.

### 6. UI direction needs identity
Problem:
- Standard AI SaaS UI risks feeling generic.
- Need a distinct OpenDoor identity.

Fix direction:
- Door opens into Yggdrasil-inspired learning tree.
- Sidebar remains as fallback navigation.
- Branches route to sections without loading every heavy component.

### 7. Memory/session load
Problem:
- Long sessions can bog down user device and clutter state.

Fix direction:
- Add lightweight session snapshots.
- New Session clears heavy chat state but preserves learner memory.
