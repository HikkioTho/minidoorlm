# OpenDoor Privacy Policy

Version 2026-12-26 · Draft for the friends beta. [OPERATOR NAME] must review this with a lawyer before a public launch.

When you learn with OpenDoor, you tell it what you don't know yet. We treat that as private. This policy says exactly what OpenDoor keeps, why, and how you control it. It covers the OpenDoor web app and its API.

## The short version

- Saving your progress is **off** until you turn it on.
- Your email is never stored in our learning database. Your data is filed under a scrambled code made from your email.
- Only the device you set up can open your data. Another person who types your email can't.
- You can download everything we keep about you, or erase it all, at any time from your Profile page. Erasing happens right away.
- If you stop using OpenDoor, your learning history erases itself after 180 days, or sooner if you choose.
- No ads, no selling data, no tracking cookies, no third-party analytics.

## What OpenDoor keeps

**Always, while you have an account:**

- A scrambled code made from your email (an HMAC with a secret key). We use it to find your data. It can't be turned back into your email without that secret.
- A hash of your device key. We can check the key with it, but can't recover the key.
- Which version of these terms you accepted and when, your privacy settings, and when you last used OpenDoor.

**Only if you turn on "Remember my progress":**

- The topics you practise, your mastery and review schedule for each, and a record of each graded answer (right, partly right, or wrong).
- Notes about specific mistakes you made, so OpenDoor can help with them. These are encrypted.
- A short summary of your last session, so OpenDoor can pick up where you left off. This is encrypted.
- How many questions, lessons, homework reviews and saved sessions you've had, for achievements. Only the counts are kept, never what you asked.

**Feedback you choose to send** is stored with your scrambled code, not your email.

## What OpenDoor does not keep

- Your email address in its learning database, session files or logs.
- Your questions and answers, unless progress saving is on, and then only as the short summary above.
- Anything about you that isn't needed to teach you. We don't guess at your personality, health, beliefs or other sensitive traits.

## On your device

Your browser stores your device key, your email and your settings so OpenDoor can open your data. Clearing your browser data removes them. You would then need an admin to reset your account before you can set it up again.

## AI model providers

If the operator connects an outside AI model (for example Anthropic's Claude or an OpenAI-compatible service), the text of your question goes to that provider to produce the answer. Their own privacy terms apply to it. OpenDoor does not send your email or your learning history to them. The operator can instead run OpenDoor with a model on its own computers, or with no model at all.

When OpenDoor's notes don't cover a question, OpenDoor's own AI tutor may answer it. The tutor runs on computers the operator controls, not an outside company's. Only the text of your question is sent to it, with email addresses removed. It does not receive who you are, and questions are not stored or logged there.

## How long data is kept

- Learning history: until you erase it, turn saving off, or go 180 days without using OpenDoor (you can change this to 30, 90 or 365). Then it's erased automatically.
- Turning "Remember my progress" off erases what was already saved.
- Deleting your account erases your learning history and your device key at once. The security log keeps only a note that an erasure happened, under your scrambled code.

## Security

Session summaries and mistake notes are encrypted at rest. Your data can only be opened with your device key. Data never leaves the operator's server except as described under "AI model providers". No system is perfectly secure. If we learn of a breach that affects you, we'll tell you as the law requires.

## Children

OpenDoor is for people aged 13 and older. Before you set up, the app asks for your birth month and year. That date stays on your device: OpenDoor's server only learns whether you are 13 or older, and nothing is stored if you are not. If you are under 18, a parent or guardian must agree to these terms with you. If you believe a child under 13 is using OpenDoor, contact us at [CONTACT EMAIL] and we will erase their data.

## Your rights

Depending on where you live, you may have the right to see, correct, export or erase your data, and to object to how it is used. The Profile page lets you export and erase directly. For anything else, contact [CONTACT EMAIL].

## Changes

If this policy changes, OpenDoor shows you the new version and asks you to accept it before you continue.

Contact: [OPERATOR NAME], [CONTACT EMAIL]
