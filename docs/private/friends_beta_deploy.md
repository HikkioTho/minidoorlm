# Friends Beta Deploy

## Recommendation

Deploy the Streamlit Python app first. It is the main OpenDoor beta surface and keeps Python as the product brain.

## Streamlit Community Cloud

Use:
- repo: `HikkioTho/minidoorlm`
- branch: `main`
- main file: `opendoor_beta.py`

Set secrets or environment values:

```text
OPENDOOR_ENV=public_beta
OPENDOOR_SHOW_DEBUG_ERRORS=false
OPENDOOR_SHOW_ADMIN_DIAGNOSTICS=false
OPENDOOR_LOCAL_ADMIN=false
OPENDOOR_ADMIN_EMAILS=your_email@example.com
OPENDOOR_ALLOW_ASSIGNMENT_EXPORTS=false
```

## Render

The repo includes `render.yaml`.

After creating the service from the blueprint, add:

```text
OPENDOOR_ADMIN_EMAILS=your_email@example.com
```

## Beta Limits

- No real login yet.
- Runtime profiles/uploads/SQLite are host-local unless persistent storage is attached.
- Use trusted testers.
- Do not invite users to enter sensitive student data yet.
- Admin/debug views must stay off unless intentionally testing admin behavior.

## Smoke Test After Deploy

1. Open Home.
2. Confirm the Yggdrasil map loads.
3. Type a quick question in Start Here.
4. Press Enter or click Run OpenDoor.
5. Create a throwaway profile.
6. Build one lesson.
7. Start a new session.
