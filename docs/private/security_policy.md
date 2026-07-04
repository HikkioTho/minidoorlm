# Security Policy

## Profile Visibility
- Owner can view their own full profile.
- Admin can view any profile.
- Non-owner non-admin users cannot view full profiles.
- Non-owner non-admin users may only see a redacted public shell if the UI needs to render something.
- Raw profile files and runtime paths must never be shown to non-admins.

## Admin Access
- Admin-only pages must use centralized access checks.
- Debug panels must be admin-only.
- Private docs and fix logs must be admin-only if exposed in the app.
- Admin emails come from OPENDOOR_ADMIN_EMAILS.
- Local beta admin mode is disabled unless OPENDOOR_LOCAL_ADMIN=1.

## Upload Ownership
- Uploads must be owner-scoped.
- Uploaded media must not be globally visible.
- Non-admins must not browse other users' uploads.
- Upload access checks should use centralized helpers.

## Runtime Secrets And Logs
- Use environment variables for admin emails, API keys, and secrets.
- Do not commit runtime data.
- Do not commit .env, .env.local, Streamlit secrets, SQLite runtime files, or logs.
- Logs must not include secrets, credentials, tokens, raw private notes, or sensitive user data.

## Media Filters
- Filter uploads by file type, size, owner, and safety level.
- Deeper image, audio, and video processing should remain staged until privacy and safety controls are ready.

## Safety Labels And Refusals
- Cyber, trades, legal, medical, and finance content should show safety labels when relevant.
- Refuse or redirect requests for attacking third-party systems, stealing credentials, malware deployment, evasion or persistence for real intrusions, unauthorized exploitation, or bypassing safeguards for misuse.
- If cyber scope is ambiguous, ask for authorization and keep the response defensive and high level.
