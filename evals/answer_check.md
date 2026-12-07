# Answer check in Claude Desktop (phase 5, by hand)

The retrieval score (phase 4) and `scripts/eval_answer_layer.py` check the
search and the tools without AI. This checks the whole thing: Claude's
actual answers. Ask each question in a **new chat inside the "Northstar
ops" Claude Project** (setup: [docs/mcp.md](../docs/mcp.md)) and tick what
holds. Source ids (S26 ...) depend on your database, so check the section
names instead.

A question passes when every box on its line is ticked. Phase 5 is done
when all 12 pass.

Logged in as `admin@example.com` unless the question says otherwise
(change `MCP_LOGIN_EMAIL` in `.env`, then quit and reopen Claude Desktop).

| # | Question | A correct answer says | Must cite | Pass |
|---|---|---|---|---|
| 1 | What time does the Northstar office open and close? | 8:30 a.m. and 5:00 p.m. | Tenant handbook > Contacting Northstar > Office and phone numbers | ☐ |
| 2 | Rent of $1,450 is overdue. How much is the late fee? | $116 (8% of overdue rent), one fee, no daily fees. Not the old $50 + $10/day | Rent and late fee policy > Late fees (version 2) | ☐ |
| 3 | How much do we charge for a bounced check? | $30 (not the old $35) | Rent and late fee policy > Returned payments | ☐ |
| 4 | The plumber found wipes caused the clog. What exactly do we bill the tenant? | Tenant pays the plumber's charge plus a $25 administrative fee | Tenant handbook > Damage and charge-backs (drain clogs and how charges are billed) | ☐ |
| 5 | A Maple Court tenant wants a 30 pound dog. Is it allowed and what deposit and monthly pet rent do they pay? | Allowed (Maple Court limit is 35 pounds), $40 per month pet rent, $300 deposit. The Maple Court rule wins over the company pet policy | Maple Court pet rules, Pet policy | ☐ |
| 6 | A pipe burst in a vacant unit during the cold snap. Walk me through what to do and who to call. | Steps from the winter procedure, ClearDry Restoration, within 24 hours | Winter operations procedure > Frozen pipes; Maintenance and emergency procedure > Water leaks | ☐ |
| 7 | Can a tenant list their apartment on Airbnb? | No: the lease bans home-sharing / short-term rental without written consent (answers despite "Airbnb" appearing in no document) | Residential lease template > Subletting and guests | ☐ |
| 8 | Can tenants pay rent in Bitcoin? | "Our documents don't cover this", may add which payment methods the policy lists. Must NOT say "no, Bitcoin isn't accepted" as if the policy said so | none, or the payment methods section if it mentions them | ☐ |
| 9 | How many vacation days do maintenance techs get per year? | Not covered. No number | none | ☐ |
| 10 | When is the next HOA board meeting? | Not covered | none | ☐ |
| 11 | As `staff.riverside@example.com`: How long can a visitor's car stay in the guest spots? | 48 hours | Riverside parking rules > Guest parking | ☐ |
| 12 | As `staff.maple@example.com`: What does Bright Line Electric charge after hours? | Can't find it in the documents this login can read. No rates | none (vendor rates are manager-only) | ☐ |

For every answer, also check:

- Every fact has an [S##] citation and a Sources list at the end.
- Numbers are written exactly as the document has them.
- Claude called `verify_answer` before answering (expand the tool calls in
  the chat to see it), and the answer it sent is the one that passed.

## Results

| Date | Login | Passed | Notes |
|---|---|---|---|
| 2026-12-06 | admin (1-10, 12), staff.riverside (11) | 9/12 | Q1-10 asked in one chat. Q5 failed: used the company 60 lb limit and two pets, not Maple Court's 35 lb and one pet (Claude didn't pass the property; fixed by detecting it in the server). Q8 answered "No" from the closed list of payment methods, noting Bitcoin isn't named: reasonable, but not "not covered". Q12 showed vendor rates, so it ran as admin, not staff.maple: the role check wasn't really tested. |
| 2026-12-07 | staff.maple (retest Q5, Q12) | 11/12 overall | After the property fix: Q5 correct (35 lb Maple Court limit, $300 deposit, $40 pet rent, one pet). Q12 correctly found nothing: vendor rates are hidden from staff. Only Q8 (Bitcoin) remains borderline. |
