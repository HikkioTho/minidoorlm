# OpenDoor Project Rules

## Product Identity
- OpenDoor is a learner-modeling platform, not a simple chatbot with courses.
- The AI tutor is the surface layer, not the core.
- The core is learner state, source trust, learning objects, unlocks, RAG, and feedback loops.
- Product equation: OpenDoor = vetted sources + learning objects + learner memory + unlock engine + tutor conversation + visual learning world.
- Brand line: Open the door. Find your house.
- Most AI tutors answer questions. OpenDoor models the learner.
- The product should feel like the AI gets stronger as the user goes deeper because it has more verified context, better learner memory, stronger source grounding, harder unlocks, better review timing, visible weak spots, visible progress, and less guessing.

## Build Direction
- Do not overbuild.
- Do not rewrite the app in React or Next.js yet.
- Keep Streamlit working unless explicitly instructed otherwise.
- React and Next.js are later for the full Yggdrasil motion UI, not today.
- Use SQLite first.
- Runtime files must not be committed.
- Private docs must not contain secrets, API keys, real user private data, private medical or mental health notes, credentials, or sensitive logs.
- Do not create fake code-change logs.
- Honest log statuses are planned, scaffolded, applied, verified, failed, skipped, and blocked.
- If a fix is scaffolded, say scaffolded. If it is not implemented, say planned.

## First Screen Rules
- The first screen must show where to type.
- The user should never land on a confusing dashboard with no obvious input.
- Home should be an action center first.
- Home may show the Yggdrasil or door interface, but it must still include a clear input.
- The UI should not load every heavy section at once.
- Use active routing and lazy rendering.

## Tone Rules
- No hollow praise.
- Do not say "Great question" by default.
- Do not sound like a corporate chatbot.
- Avoid generic AI copy and phrases like "unlock your potential", "seamless experience", "cutting-edge", "revolutionary", "digital landscape", "empower learners", and "robust solution".
- Use specific, earned, honest feedback.
- Good tone example: "That answer shows you understand the formula but not the physical meaning yet."
- Celebrate only earned progress.
- When the learner is frustrated, slow down and reduce difficulty.
- When the learner is overconfident, add a reality check.
- When the learner is underconfident, show evidence of what they did correctly.

## Fake Confidence Rules
- OpenDoor must never pretend it knows.
- Known answer: answer directly.
- Unknown answer: admit missing content and offer next actions.
- Unclear input: ask for clarification.
- Do not turn a topic route into an answer.
- Do not build lessons from uncertain typos.
- Do not invent concepts from misspellings.
- Do not over-answer with unnecessary sections.

## Learning Rules
- Every lesson should have learning questions, active recall, why it matters, prerequisites, and a next action.
- Lessons should not repeat the chosen topic uselessly.
- Avoid massive walls of text.
- Provide one usable next step.
- Let the learner choose whether to repair a weak prerequisite or continue anyway.
- Log the learner choice.

## Source Rules
- Trusted source classes: OpenStax, MIT OCW, official docs, university courses, NIST/CISA, government sources, public domain books, OER, user-owned uploads, and approved manually curated notes.
- Lower-trust source classes: random blogs, social media, forums, unsourced AI answers, and content farms.
- Store source metadata and source notes.
- Do not pretend unsourced material is verified.
- Show source visibility when used.
- Avoid copying full copyrighted courses or books into generated content.
- Prefer source summaries and citations.
- Add freshness checks for fast-changing domains such as AI, cybersecurity, cloud tools, law, medicine, finance, and current events.

## RAG Rules
- RAG must not be added later as an afterthought.
- RAG is part of the core architecture.
- RAG should ingest approved text files and user-owned uploads.
- RAG should chunk sources cleanly.
- RAG should retrieve source chunks for lessons and quick answers.
- RAG should show when no source chunks were used.
- RAG should not blindly trust retrieved text.
- RAG should support source quality ranking.

## Learning Object Rules
- Learning content should be structured into learning objects.
- Learning object types: quick_answer, concept_seed, prerequisite, misconception, learning_question, practice_task, project_seed, source_note, safety_warning, career_path_seed, and next_step.
- Every object should include id, domain, category, subcategory, topic, object_type, difficulty, content, answer when applicable, aliases, prerequisites, unlocks, misconceptions, learning_questions, practice_tasks, source_notes, safety_level, and metadata.
- Do not dump thousands of random text entries.

## Learner Model Rules
- Track what the learner touched, passed, struggled with, skipped, reviewed, unlocked, forgot, repaired, overestimated, and underestimated.
- Track weak topics, strong topics, current goals, preferred examples, mastery estimates, confidence estimates, forgetting risk, next review date, completed projects, misconceptions, achievements, and session summaries.

## Engagement Rules
- Add guided onboarding, intent capture, first-door summary cards, mastery map preview, since-last-session summary, forgetting alerts, real-learning streaks, frustration detection, confidence versus mastery gap tracking, stuck detection, mood and energy check-ins, misconception repair moments, door opened moments, project completion moments, weekly recaps, lapse recovery, five-minute warm-up mode, prerequisite gates, mid-lesson checkpoints, a different-explanation option, persistent why-this-matters, source visibility, privacy clarity, and learner graph override.

## Yggdrasil UI Rules
- The Yggdrasil tree and door idea is product identity, not decoration.
- The first version should be lightweight in Streamlit.
- Use branch cards first.
- Keep sidebar fallback navigation.
- Do not require full animated JavaScript UI yet.
- Branches route to Alfheim: Quick Answer, Midgard: Study Path, Niflheim: Weak Spots, Asgard: Achievements, Svartalfheim: Homework Forge, and Jotunheim: Challenge Path.
- Branches should eventually unlock as mastery grows.

## Input Mode Rules
- Plan or scaffold paste-anything ingestion, user-owned document upload, image or sketch upload, voice input and transcription, audio/video upload later, media filtering, source filtering, privacy filtering, and access blocks around uploaded material.
- Uploaded media must not be globally visible.
- Non-admins must not browse other users' uploads.

## Security And Privacy Rules
- Profiles must not be visible to non-admins.
- Normal users can only see their own profile.
- Admin-only pages must be gated.
- Debug views must be admin-only.
- Private docs must not leak into public UI.
- Runtime data must not be committed.
- Logs must not include secrets.
- Uploaded files must be owner-scoped.
- Admin checks must be centralized.
- Use environment variables for admin emails and keys.
- Do not rely on scattered if-statements for access control.

## Cyber And Safety Rules
- Allowed for authorized defensive work: log analysis, threat modeling, secure code review, vulnerability explanation, CTF or lab exercises, high-level malware reverse engineering, detection engineering, hardening advice, incident response, YARA/Sigma/detection logic, and exploit concept explanations for remediation.
- Not allowed: attacking third-party systems, stealing credentials, malware deployment, evasion or persistence for real intrusions, unauthorized exploitation instructions, or bypassing safeguards for misuse.
- If ambiguous, ask for scope and authorization.
- Keep cyber, trades, legal, medical, and finance content safety-labeled.

## Local Model Rules
- Do not train a foundation model from scratch right now.
- Use open model hosting plus fine-tuning or post-training later.
- For small local experiments, target Qwen Coder, Llama, or Phi class models.
- Use LoRA or QLoRA later for fine-tuning.
- Do not train on malware deployment, credential theft, stealth, persistence, or evasion.
- Authorized cyber datasets may include secure code review, log analysis, detection engineering, hardening checklists, incident response Q&A, CTF or lab explanations, and sanitized reports.
- Optimize the neural network by improving data, retrieval, prompts, caching, quantization, and evaluation before training.
- Do not claim the neural network is optimized unless tests show improvement.

## Common AI Build Mistake Rules
- Avoid technology-first work, overengineering the MVP, missing evaluation metrics, poor data quality, set-it-and-forget-it AI, poor tool documentation, generic AI UI, hollow copy, pretending a demo is production, unbounded background learning, uncontrolled internet roaming, and overnight learning loops.

## Overnight Learning Rules
- Overnight learning must be bounded.
- It must use an allowlist of sources.
- It must have max documents, max runtime, and loop guards.
- It must log every source.
- It must not publish automatically.
- It must not train directly without review.
- It must stage candidates for review.
- It must not allow uncontrolled browsing.

## Fix Log Rules
- Each log entry should include timestamp, change_id, title, status, files_touched, problem, fix, verification, and follow_up.
- Allowed statuses are planned, scaffolded, applied, verified, failed, skipped, and blocked.
- If no code changed, status must be planned or scaffolded.
