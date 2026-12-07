# Work orders and n8n (phase 8)

A tenant fills in a maintenance form. n8n sends it to the API, which matches
the request against the urgency rules in the Maintenance and emergency
procedure and saves a work order as **pending review**. n8n then emails the
approver, who approves or rejects it from the email or the web app's
approval queue. Every weekday at 7:00 a.m. n8n emails a digest of open
emergencies and overdue work orders. Staff can also look up units and draft
work orders from Claude Desktop. Nothing is approved without a person.

```
Tenant form (n8n, localhost:5678/form/maintenance-request)
   │  POST /api/intake  (X-Intake-Key)
   ▼
API: find property, unit, tenant on file ─► urgency rules ─► work order "pending review"
   │  returns the approval email + the tenant's confirmation text
   ▼
n8n: email the approver (SMTP) ─► tenant sees "Request received, WO-1042"
   │
   ▼
Approver: email button ─► confirm page (/api/review)  or  web app approval queue
   ▼
approved → assigned → completed      (or rejected, with a reason)

n8n schedule, weekdays 7:00 ─► GET /api/digest ─► email the digest
```

## How it decides urgency

`backend/intake/rules.py` turns the procedure's urgency table into word
patterns: emergency (water leak, no heat from Oct 1 to Apr 30, gas smell,
sewage backup, no water, electrical hazard, alarm sounding, door or window
won't lock), urgent (no hot water, fridge not cooling, unit below 68°F with
heat on, alarm chirping, toilet not working, AC out) and routine (dripping
faucet, running toilet, blinds, appliance noise, cabinet doors, lights).
All rules are checked and the highest level wins, because the procedure says
"when unsure, choose the higher level". A request no rule matches is routine
and flagged "set the level by hand".

Why rules, not AI: the same words always get the same level, every work
order names the rule it matched, and it costs nothing. Each rule points at
its section of the procedure, and the work order stores that section's
source id (for example `S35`, Emergencies > Gas smell), so a reviewer can
read the exact rule. For emergencies the approval email includes the
procedure's first steps, and the tenant's confirmation page tells them what
to do now (for a gas smell: leave the building and call 911).

Response targets come from the same table and are worked out by the
database (`public.response_targets`): emergency 1 hour to respond and 4 to
be on site, urgent 4 and 24 hours, routine 1 and 5 business days. A work
order is overdue when it misses either target, as the Work order lifecycle
document defines it.

## Who can do what

| | Staff | Manager | Admin |
|---|---|---|---|
| See units, tenants, work orders | own properties | own properties | all |
| Draft a work order (web, Claude) | own properties, pending review | same | all |
| Approve, reject, assign, complete | no | own properties | all |

Logins never write the tables directly. Two database functions are the only
way in, and both check the role, the property and the lifecycle:
`create_work_order` (always pending review) and `set_work_order_status`
(pending review → approved or rejected, approved → assigned or rejected,
assigned → completed; a rejection needs a reason). Every change is logged in
`work_order_events`. Tested by `supabase/tests/work_orders.test.sql`.

The tenant form has no login, so the intake endpoint uses the secret key,
behind a shared key (`INTAKE_API_KEY`) that only n8n has. The email buttons
are signed links (`APPROVAL_LINK_SECRET`), valid for 7 days and only while
the work order is still pending review. They open a confirm page instead of
acting straight away, because mail scanners open links on their own.

## Run it on your laptop

You need the API and web app from phase 6, and Node.js 24 or newer for n8n.
Commands are for PowerShell, from the repo folder.

1. **Get the code and the sample data.** The new tables reach your hosted
   Supabase when the pull request is merged (the GitHub integration applies
   the migration).

   ```powershell
   cd $env:USERPROFILE\OneDrive\Desktop\property-ops-assistant
   git checkout main
   git pull
   uv sync
   uv run scripts/seed_work_orders.py
   node --version
   ```

   If `node --version` shows less than v24:

   ```powershell
   winget install OpenJS.NodeJS.LTS
   ```

2. **Email login for n8n.** With Gmail: turn on 2-Step Verification, then
   create an app password at https://myaccount.google.com/apppasswords and
   copy the 16 letters. Add these lines to `.env` (`notepad .env`), with
   your address and the app password:

   ```
   APPROVER_EMAIL=you@gmail.com
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=465
   SMTP_USER=you@gmail.com
   SMTP_PASSWORD=abcdabcdabcdabcd
   ```

   iCloud Mail works too: `SMTP_HOST=smtp.mail.me.com`, `SMTP_PORT=587`,
   and an app-specific password from https://account.apple.com.

3. **Set up n8n** (the first run downloads n8n, a few minutes):

   ```powershell
   uv run scripts/n8n.py setup
   ```

4. **Start the three parts**, each in its own PowerShell window:

   ```powershell
   cd $env:USERPROFILE\OneDrive\Desktop\property-ops-assistant
   uv run uvicorn backend.api.app:app --port 8000
   ```

   ```powershell
   cd $env:USERPROFILE\OneDrive\Desktop\property-ops-assistant\web
   npm run dev
   ```

   ```powershell
   cd $env:USERPROFILE\OneDrive\Desktop\property-ops-assistant
   uv run scripts/n8n.py start
   ```

5. **Try it.** Open http://localhost:5678/form/maintenance-request, pick
   Maple Court Apartments, unit 305, name Elena Rodriguez, email
   elena.rodriguez@example.com, and write "I smell gas in the kitchen".
   The page answers with a WO number and safety steps, the approval email
   arrives, and the work order waits at http://localhost:3000/approvals/
   (log in as manager.maple@example.com).

To see the workflows, open http://localhost:5678 (the first time it asks you
to create an n8n login, kept on your laptop). To send the digest now, open
"Morning digest" and click "Execute workflow".

## Claude Desktop

Three more tools, after restarting Claude Desktop: `lookup_unit` (tenant,
lease dates, work orders), `list_work_orders` (open, overdue, or by status)
and `create_work_order` (always pending review). Try: "Who lives in Maple
Court 204, and are there open work orders?" or "Draft a work order for
Riverside A1: the smoke alarm keeps going off."

## Files

- `supabase/migrations/20261210000100_work_orders.sql`: tables, targets, rules
- `backend/intake/`: urgency rules, intake, emails, digest, signed links
- `backend/api/work_orders.py`: the endpoints
- `web/src/app/approvals/page.tsx`: the approval queue
- `mcp_server/work_orders.py`: the Claude Desktop tools
- `n8n/*.json`: the two workflows; `scripts/n8n.py` sets them up and runs n8n
- `seed/work_orders.yaml`, `scripts/seed_work_orders.py`: fictional units, tenants, samples
- Tests: `tests/test_rules.py`, `tests/test_work_orders_db.py`,
  `tests/test_n8n_workflows.py`, `supabase/tests/work_orders.test.sql`
