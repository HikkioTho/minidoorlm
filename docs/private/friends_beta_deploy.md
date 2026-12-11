# Friends Beta Deploy

## Recommendation

Deploy the React app and Python API together with the included `Dockerfile` and `render.yaml`. This is the surface with per-device learner keys, consent and the full privacy model. The Streamlit app is for local use only now: it trusts whatever email is typed into it.

## Render

1. In Render, choose New > Blueprint and pick `HikkioTho/minidoorlm`, branch `main`.
2. Render builds the Docker image (React build, then the Python API) and starts one web service, `opendoor`.
3. Add `OPENDOOR_ADMIN_EMAILS` in the dashboard if you need admin views.
4. Open `/api/health` and check `privacy.secrets_configured` is `true`.
5. Free plan: no persistent disk, so accounts reset on each deploy. Paid plan: uncomment the `disk:` block in `render.yaml`. The container runs as a non-root user; if the mounted disk isn't writable by it, check Render's disk permissions before inviting testers.

## Privacy secrets

Set these once per deployment and never change them (`render.yaml` generates them on Render):

```text
OPENDOOR_PSEUDONYM_SECRET=<long random value>
OPENDOOR_DATA_KEY=<long random value>
```

Without them, keys are generated into `runtime/secrets/`, which is fine locally but is lost whenever a host wipes its disk.

## Beta Limits

- Learner identity is a per-device key, not a full login: a learner who clears their browser needs an admin reset (`python -m security.learner_privacy reset EMAIL`), which erases their saved progress.
- Runtime profiles/uploads/SQLite are host-local unless persistent storage is attached.
- Use trusted testers.
- Do not invite users to enter sensitive student data yet.
- Admin/debug views must stay off unless intentionally testing admin behavior.

## Smoke Test After Deploy

1. Open the site. The "Before you start" screen appears.
2. Open the Terms and Privacy links; both load.
3. Agree, tick "Remember my progress", start.
4. Ask a quick question and run it.
5. Open Profile: download your data, then erase everything. The start screen comes back.
6. Check `/api/health` shows `privacy.secrets_configured: true`.
