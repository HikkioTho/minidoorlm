# OpenDoor Fix Log

## 2026-07-03

### project_rules_private_docs
- timestamp: 2026-07-03T00:00:00-04:00
- change_id: project_rules_private_docs
- title: Capture project rules, source policy, security policy, nitpicks, source watchlist, and model optimization plan.
- status: verified
- files_touched: docs/private/project_rules.md, docs/private/nitpick_rules.md, docs/private/source_policy.md, docs/private/security_policy.md, docs/private/source_watchlist.md, docs/private/model_optimization_plan.md
- problem: Product rules were spread across chat notes and were easy to lose.
- fix: Added private documentation files with the rules and known constraints.
- verification: Private docs were created and reviewed for the requested rule coverage.
- follow_up: Keep private docs free of secrets and update statuses honestly.

### centralized_security_privacy
- timestamp: 2026-07-03T00:00:00-04:00
- change_id: centralized_security_privacy
- title: Add centralized access control, audit logging, and profile redaction helpers.
- status: verified
- files_touched: security/access_control.py, security/audit_log.py, security/profile_privacy.py, security/__init__.py, opendoor_beta.py
- problem: Profile visibility and admin/debug access were not centralized.
- fix: Added helper modules and patched the Streamlit beta to use admin/profile checks.
- verification: py_compile passed, tests/security_smoke_test.py passed, and browser smoke checks confirmed Home, Chat, Profile, Study + Homework, Achievements, Build Rules, quick answer, and profile save behavior.
- follow_up: Add deeper integration tests when auth becomes real.

### model_optimization_scaffold
- timestamp: 2026-07-03T00:00:00-04:00
- change_id: model_optimization_scaffold
- title: Start model optimization honestly without claiming training happened.
- status: verified
- files_touched: model_optimization.py, tests/model_optimization_smoke_test.py
- problem: Optimization needed a concrete path before model training claims.
- fix: Added context budgeting, chunk trimming, training candidate ranking, eval prompt scaffolding, and eval result logging.
- verification: py_compile passed and tests/model_optimization_smoke_test.py passed.
- follow_up: Add measured eval baselines before claiming model quality improvement.

### nebula_cottagecore_ui_pass
- timestamp: 2026-07-03T00:00:00-04:00
- change_id: nebula_cottagecore_ui_pass
- title: Start warm pastel nebula and cottagecore visual direction.
- status: verified
- files_touched: opendoor_beta.py, yggdrasil_ui.py
- problem: The Streamlit beta still looked closer to the default shell than the requested warm purple pastel nebula/cottagecore direction.
- fix: Updated the global app theme, header, sidebar, buttons, inputs, Home action shell, and Yggdrasil branch cards with muted plum, lavender, rose, parchment, and moss tones.
- verification: py_compile passed for opendoor_beta.py and yggdrasil_ui.py; browser reload confirmed the new app and Yggdrasil computed backgrounds and visible branch card styling.
- follow_up: Continue with deeper visual assets, icons, and page-by-page layout polish.

### interactive_yggdrasil_tree_scene
- timestamp: 2026-07-03T00:00:00-04:00
- change_id: interactive_yggdrasil_tree_scene
- title: Add interactive Yggdrasil tree with moveable branch leaves.
- status: verified
- files_touched: yggdrasil_ui.py
- problem: Home had warm realm cards but did not yet show the requested tree/world UI with moveable branches.
- fix: Replaced the static tree intro with a Streamlit HTML component containing a warm pastel nebula Yggdrasil scene, animated SVG branches, and draggable branch leaves for the six realms.
- verification: py_compile passed for yggdrasil_ui.py and opendoor_beta.py; browser check confirmed one tree world, six leaves, six branches, and a successful drag position update.
- follow_up: Wire tree leaf selection directly into Streamlit routing when a custom bidirectional component is added.

### yggdrasil_shell_sidebar_home_flow
- timestamp: 2026-07-03T00:00:00-04:00
- change_id: yggdrasil_shell_sidebar_home_flow
- title: Improve Yggdrasil shell, sidebar styling, and Home flow.
- status: verified
- files_touched: yggdrasil_ui.py, opendoor_theme.py, opendoor_beta.py, docs/private/bug_backlog.md
- problem: The Home page had a good Start Here input, but the duplicate realm cards made the Yggdrasil UI feel cluttered and less premium.
- fix: Added a cleaner Yggdrasil map shell, compact door controls, selected-door panel, command-deck sidebar styling while keeping the Start Here input.
- verification: py_compile passed; browser check confirmed Start Here, selected door, command deck, six realm labels, no old duplicate realm cards, and Yggdrasil iframe markup with draggable nodes.
- follow_up: Wire direct tree-node selection through a custom bidirectional component later.

### react_frontend_api_bridge
- timestamp: 2026-07-03T00:00:00-04:00
- change_id: react_frontend_api_bridge
- title: Add React frontend shell and Python API bridge.
- status: verified
- files_touched: backend_api.py, frontend/
- problem: Streamlit can validate the product flow, but the requested motion-heavy Yggdrasil interface needs a React frontend.
- fix: Added a Vite React shell with a moving Yggdrasil map, command sidebar, Start Here flow, and FastAPI bridge to existing Python logic. Python remains the main application brain; React is an optional motion-capable preview shell.
- verification: API health endpoint passed, React dependency install passed, `npm.cmd run build` passed, and localhost checks returned 200 for Streamlit, FastAPI, and React preview.
- follow_up: Connect full profile editor, persistent achievements, source/RAG endpoint, homework review polish, and admin panels while keeping Python as the main logic layer.


### conversation_dataset_loader_enter_submit
- timestamp: 2026-07-03T00:00:00-04:00
- change_id: conversation_dataset_loader_enter_submit
- title: Add local conversation dataset retrieval and Enter-to-submit.
- status: verified
- files_touched: conversation_dataset_loader.py, datasets/conversation/, tests/conversation_dataset_smoke_test.py, opendoor_beta.py, backend_api.py, frontend/src/App.jsx
- problem: Chat and quick answers did not use local conversation examples, and the main Start Here input required clicking the run button.
- fix: Added a runtime dataset loader/retriever, seeded local examples, wired conversation context into quick-answer responses, surfaced dataset status, changed Chat to chat_input, added native Streamlit Enter autorun for Start Here, and added a query-param bridge fallback for the Home input.
- verification: py_compile passed, `tests/conversation_dataset_smoke_test.py` passed, API quick-answer returned local conversation context, browser check confirmed dataset status, and the Python autorun route returned a quick answer with local conversation context. Browser automation synthetic Enter was not used as the sole proof because Streamlit's widget event handling differs from direct user input.
- follow_up: Add curated user-approved datasets and measured conversation evals before claiming training gains.


### conversation_sql_store
- timestamp: 2026-07-03T00:00:00-04:00
- change_id: conversation_sql_store
- title: Add SQLite-backed conversation dataset store.
- status: verified
- files_touched: conversation_dataset_store.py, conversation_dataset_importer.py, conversation_dataset_loader.py, tests/conversation_sql_smoke_test.py
- problem: Conversation examples were file-backed only, but OpenDoor is also using SQL.
- fix: Added a runtime SQLite store, importer, SQL-first retrieval, and dataset status with database counts.
- verification: Imported 5 seed examples into `runtime/conversation/opendoor_conversation.sqlite3`, py_compile passed, `tests/conversation_sql_smoke_test.py` passed, `/api/conversation-datasets` reported 5 SQL examples, and quick-answer API returned conversation-context matches.
- follow_up: Add admin-only upload/import controls for curated datasets.


### friends_beta_deploy_kit
- timestamp: 2026-07-03T00:00:00-04:00
- change_id: friends_beta_deploy_kit
- title: Add friends-beta deployment configuration.
- status: verified
- files_touched: .streamlit/config.toml, .env.example, render.yaml, README.md, docs/private/friends_beta_deploy.md
- problem: The repo had deployable Python code but no clear beta deployment wiring for friend testing.
- fix: Added Streamlit config, Render blueprint, environment example, README deploy notes, and a private friends-beta checklist.
- verification: py_compile passed for opendoor_beta.py, beta_config.py, and backend_api.py; deployment files were reviewed for Streamlit Cloud and Render friend-beta paths.
- follow_up: Add real auth and persistent storage before broad public launch.


### foundation_learning_seed_pack
- timestamp: 2026-07-03T00:00:00-04:00
- change_id: foundation_learning_seed_pack
- title: Add foundation learning-object seed pack.
- status: verified
- files_touched: data/learning_packs/opendoor_foundation_seed.json, learning_search.py, quick_answer_engine.py, tests/learning_seed_smoke_test.py
- problem: OpenDoor's quick-answer brain still felt too small for friend beta testing.
- fix: Added a curated local learning-object pack, auto-imported seed packs into the SQLite learning store on first search, weighted topic/alias matches, and wired quick answers to query the learning database before falling back.
- verification: `learning_pack_importer.py` imported 29 learning objects, py_compile passed, `tests/learning_seed_smoke_test.py` passed, `what is fastapi` returned a learning-database quick answer, and `what is a python dictionary` ranked Python dictionary first.
- follow_up: Add measured evals and larger curated subject packs before claiming model-level intelligence gains.

## 2026-07-03 - Dark Yggdrasil UI pass without AI tells
- Reworked the Streamlit shell and Yggdrasil component toward the darker cinematic tree/map reference.
- Removed the emoji page icon and replaced sidebar status alerts with plain designed panels.
- Kept crafted glyph details in the world map while removing generated-sounding helper copy.
- Preserved the Start Here input flow and Enter-submit behavior.
- Added sidebar today metrics for sessions, questions, and streaks.

Verification:
- `.venv\Scripts\python.exe -m py_compile opendoor_beta.py opendoor_theme.py yggdrasil_ui.py`

## 2026-07-04 - Richer Yggdrasil world detail pass
- Added more of the reference detail back in: layered tree atmosphere, realm-specific CSS glyphs, branch twigs, active pins, status tags, and selected-door portal art.
- Expanded the Home screen with dashboard cards for continuing learning, recent sessions, and achievements.
- Kept crafted icons and warmth while avoiding mojibake, pasted emoji badges, and generated-sounding helper copy.

Verification:
- `.venv\Scripts\python.exe -m py_compile opendoor_beta.py opendoor_theme.py yggdrasil_ui.py`

## 2026-07-04 - Replace boxed Yggdrasil with CSS living tree
- Status: applied after `npm run build` verification.
- Replaced the boxed React Yggdrasil map with a CSS/SVG living tree hero, visible roots, cosmic ring, particle orb, starfield, nebula gradients, selected branch glow, and realm-node controls.
- Removed the duplicate exposed door-button row by making realm nodes the only tree controls.
- Fixed the stale selected-realm flow by storing only `selectedRealmId` and deriving `selectedRealm` from the realm list.
- Kept the React/Vite frontend, Python backend API, sidebar, Start Here input, selected-door panel, quick answers, lesson builder, and achievements shell.

## 2026-07-04 - Add motion foundation for futuristic interface
- Status: applied after `npm run build` verification.
- Installed Framer Motion for the React/Vite frontend without adding Three.js, GSAP, image assets, or stock assets.
- Added quiet page fade/slide transitions, hero entrance motion, realm node hover/tap motion, selected-door panel reveal, Start Here reveal, scroll reveal for lower preview cards, and active navigation continuity.
- Preserved Python API calls, Start Here, selectedRealmId as the single source of truth, and the CSS/SVG Yggdrasil tree.

## 2026-07-04 - Add app security functions
- Status: applied after Python compile, security smoke test, and React build verification.
- Added FastAPI security middleware for request-size limits, optional API-key enforcement, in-memory rate limiting, CORS origin configuration, and standard security headers.
- Added API input hardening for user email, text fields, conversation history, feedback metadata, homework review, quick answers, and lesson requests.
- Added frontend support for sending `VITE_OPENDOOR_API_KEY` when stricter API auth is enabled.
- Kept security beta-friendly by leaving API-key enforcement off unless `OPENDOOR_REQUIRE_API_KEY=true` and `OPENDOOR_API_KEY` are configured.

## 2026-07-05 - Stabilize friends beta shell
- Status: applied after React build, backend compile, app-security smoke test, and diff check.
- Added a sidebar Python API status indicator with connected, offline, security-required, and error states.
- Added a quiet friends-beta banner and clearer offline guidance for starting `uvicorn backend_api:app --reload --port 8000`.
- Cleaned frontend API errors so normal users see what failed, what to try next, and no raw stack traces or local file paths.
- Improved Start Here with visible loading state, duplicate-submit prevention, Enter/Ctrl+Enter submit, persistent input, and suggested next actions.
- Clarified local relaxed security vs API-key-required mode without adding Three.js, GSAP, a new database, or a rewrite.
- Added local scratch patterns to `.gitignore` instead of committing `apply_opendoor_full_private_push.py`.
