# Phase 7: hosting, free (Vercel + Supabase)

The whole app runs on free plans, with no server of our own:

| Part | Where | Free plan limits that matter |
|---|---|---|
| Web app (`web/`, static Next.js) | Vercel web project (https://corbel-property-ops.vercel.app) | Hobby plan: personal, non-commercial use |
| Web API (`backend/api`, FastAPI) | Vercel API project, one Python function | 4.5 MB per request, so uploads stop at 4 MB; 60 s per request |
| gte-small embeddings | Supabase Edge Function `embed` (Supabase's built-in gte-small) | 2 s CPU per call (the client sends 4 texts at a time), 500,000 calls a month |
| Database, logins, files | Supabase (unchanged) | 500 MB database, 1 GB files; pauses after 7 days without use |
| MCP server | Claude Desktop on your laptop, now without PyTorch | |
| n8n | your laptop (unchanged), pointed at the hosted API | |

Addresses:

- Web app: https://corbel-property-ops.vercel.app
- API: https://fuze-property-ops-api.vercel.app (health check: `/api/health`)

## Why the vectors still match

The 17 seed documents were embedded with sentence-transformers (PyTorch).
From now on questions and new uploads are embedded by the edge function.
CI proves the two agree on every push:

- `scripts/check_embedding_parity.py` re-embeds all 133 seed chunks with the
  edge function: lowest cosine similarity with the stored vectors 1.00000,
  and the tokenizer file counts tokens exactly like sentence-transformers.
- `scripts/eval_retrieval.py` with `EMBEDDER=edge`: 51 of 55 (93%), the same
  score as with PyTorch.

`EMBEDDER=local` (with `uv sync --group local`) still runs gte-small on your
computer if you ever need it offline.

## Who can call what

- The API acts as the logged-in person (their token + publishable key), so
  row-level security decides what they see, exactly as before. It uses the
  secret key only to save an upload the database already allowed, and for the
  n8n intake, as before.
- The `embed` function only answers a logged-in person's token or the secret
  key (it returns 401 to anyone else), so strangers can't use up the quota.

## Settings

Vercel reads these from each project's Settings > Environment Variables.
Already set: `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `EMBEDDER=edge`,
`WEB_ORIGINS`, `API_PUBLIC_URL`, `WEB_PUBLIC_URL` (API) and `WEB_API_URL`
(web). You add the secret ones yourself (they never go in git):

| Variable | Project | Value |
|---|---|---|
| `SUPABASE_SECRET_KEY` | API | from your `.env` |
| `INTAKE_API_KEY` | API | from your `.env` (made by `scripts/n8n.py setup`) |
| `APPROVAL_LINK_SECRET` | API | from your `.env` |
| `APPROVER_EMAIL`, `SMTP_USER` | API | from your `.env` |

After changing variables, redeploy (Deployments > ... > Redeploy), because
Vercel only reads them when a deployment starts.

## Deploying changes

Both Vercel projects deploy `main` automatically on every merge. The
Supabase GitHub integration applies migrations on merge; the `embed` function
was deployed by hand once. If it ever changes, redeploy it with:

```powershell
npx supabase functions deploy embed --no-verify-jwt --project-ref aiqdkydhbeluxeuqydmf
```
