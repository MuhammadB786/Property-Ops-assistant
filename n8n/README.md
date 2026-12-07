# n8n workflows (phase 8)

Exported from n8n 2.49 and tested end to end against the API.

- `tenant-maintenance-request.json`: a tenant form at
  http://localhost:5678/form/maintenance-request. Sends the request to
  `POST /api/intake`, emails the approver the work order the API drafted
  (pending review), then shows the tenant their WO number, plus safety steps
  for an emergency.
- `morning-digest.json`: weekdays at 7:00 a.m. (Minneapolis time), gets
  `GET /api/digest` and emails open emergencies, overdue work orders and the
  review backlog. Running daily also keeps the free Supabase project awake.

The API writes the email text, so the workflows stay small; n8n does the
trigger, the schedule, the sending and the tenant's confirmation page.

Set up and run: `uv run scripts/n8n.py setup`, then `uv run scripts/n8n.py start`.
Full steps: [docs/work-orders.md](../docs/work-orders.md).

The files hold no secrets: the intake key and your email login are n8n
credentials, created from `.env` by `scripts/n8n.py setup`.
