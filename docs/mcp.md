# Phase 5: cited answers in Claude Desktop (MCP server)

Claude Desktop answers staff questions by calling this project's MCP server,
which searches the document library and checks Claude's draft before it is
sent. Nothing calls the Claude API: the answers use your normal Claude plan.

```
You ask in Claude Desktop
   │
   ▼
Claude ──search_policies──▶ mcp_server/server.py ──match_chunks──▶ Supabase
   │   ◀── sections, each with a source id [S26], title, section, page
   │
   ├──get_document──▶ the whole document, when it needs more context
   │
   └──verify_answer──▶ every cited id was really retrieved? every number
                       in the draft is in the cited text? ──▶ fix or send
```

## Setup on Windows (about 10 minutes)

Open PowerShell and go to the repo folder:

```powershell
cd $HOME\OneDrive\Desktop\property-ops-assistant
```

### 1. Get the code and packages

To try it before the pull request is merged, use its branch:

```powershell
git fetch origin
git checkout claude/project-thread-von92h
uv sync
```

(After merging: `git checkout main`, `git pull`, `uv sync`.)

### 2. Tell the server which login to use

Add one line to `.env` (the backtick-n starts a new line first):

```powershell
Add-Content .env "`nMCP_LOGIN_EMAIL=admin@example.com"
```

That's all for a demo login: its password is the `DEMO_USER_PASSWORD`
already in `.env`. For a real staff login, also add
`MCP_LOGIN_PASSWORD=...` with that person's password. Open the file with
`notepad .env` to check it.

### 3. Check the server works on its own

```powershell
uv run scripts/mcp_check.py
```

It starts the server the same way Claude Desktop will, runs a search, reads
a document, and checks one correct and one made-up answer. The last line
should be **All good**. The first run takes about 10 seconds while the
search model loads.

### 4. Connect Claude Desktop

```powershell
uv run scripts/install_claude_desktop.py
```

This adds a `property-ops` entry to Claude Desktop's config file and keeps
everything else in it (a backup is saved next to it as `.bak`). The file
is `%APPDATA%\Claude\claude_desktop_config.json`; if your Claude Desktop
came from the Microsoft Store or the newer installer, it reads a private
copy under `%LOCALAPPDATA%\Packages\Claude_...\LocalCache\Roaming\Claude\`,
and the newest versions read `%LOCALAPPDATA%\Claude-Data\claude_...\`.
The script writes to every one of these it finds. To see the file the app
really reads: Settings > Desktop app > Extensions > Manage > Local MCP
servers > Edit config.

Then **quit Claude Desktop completely**: right-click its icon in the system
tray (bottom right, by the clock; it may be under the ^ arrow) and choose
Quit. Closing the window isn't enough while "Keep Claude running in the
system tray" is on. Or, in PowerShell:
`Get-Process | Where-Object { $_.Path -like "*Claude*" } | Stop-Process -Force`.
Open it again.

Check: Settings > Desktop app > Extensions > Manage, under **Local MCP
servers**, should list `property-ops` as Running. (Older versions:
Settings > Developer.) In a regular chat, the **+** under the message box
lists property-ops with 3 tools.

Use a regular Claude Desktop chat or a Project from the sidebar. A cloud
project with threads runs on Anthropic's servers and can't reach a server
on your laptop.

### 5. Make the Claude Project

1. In Claude Desktop, Projects > New project, name it `Northstar ops`.
2. Copy the instructions to the clipboard:
   ```powershell
   Get-Content mcp_server\project_instructions.md -Raw | Set-Clipboard
   ```
3. In the project, open *Set project instructions*, paste, save.

Start every test chat inside that project. The first time Claude uses a
tool it asks for permission: choose **Always allow** (the three tools only
read).

### 6. Test it

Ask the questions in [evals/answer_check.md](../evals/answer_check.md) and
tick the boxes. That's the phase 5 "done" check.

### Troubleshooting

| What you see | Fix |
|---|---|
| property-ops not listed under Local MCP servers, or "failed" | Read the log: `notepad "$env:APPDATA\Claude\logs\mcp-server-property-ops.log"`. Most often a missing `.env` line (the log says which). |
| "Supabase login failed" | Wrong `MCP_LOGIN_EMAIL` or password in `.env`. |
| "is not an active staff login" | That login exists but an admin hasn't activated it. |
| The search takes long the first time | Normal: the model loads once per Claude Desktop start (about 10 s). |
| You moved the repo folder | Run step 4 again. |
| Supabase says the project is paused | Free projects pause after a week idle: Restore it in the dashboard. |

## How it works

### The three tools

| Tool | What Claude gets |
|---|---|
| `search_policies(question, property?)` | Up to 6 sections from `match_chunks` (phase 3), each with `source_id` (S + the chunk's database id), document, section path, pages, version, effective date, which property it applies to, and the exact text. Or `no_strong_match` with the rule "say our documents don't cover it". |
| | If Claude doesn't pass `property` but the question names one ("A Maple Court tenant..."), the server detects it and filters anyway, and adds a `property_rule` note: the property document wins over the company-wide one. Added after the first Claude Desktop run, where Claude answered the Maple Court dog question with the company's 60-pound limit instead of Maple Court's 35. |
| `get_document(source_id or title)` | A whole document, section by section, each with its own source id. With no argument, the list of documents this login can read. Warns when the document is a retired version. |
| `verify_answer(draft, cited_ids, question)` | `ok`, plus problems to fix: a cited id that never came back from the other two tools, a retired version, a number that isn't in the cited text (and where it actually is). |

All three are marked read-only. They're defined in
[`mcp_server/server.py`](../mcp_server/server.py); the work is in
[`library.py`](../mcp_server/library.py) and
[`verify.py`](../mcp_server/verify.py).

### Who the server is logged in as (and why)

The server signs in to Supabase **as a staff login** (`MCP_LOGIN_EMAIL`),
with the publishable key, exactly like a person in the web app would. It
never reads or needs the secret key. So the phase 1 row-level security
applies to everything Claude sees: set `MCP_LOGIN_EMAIL=staff.riverside@example.com`
and Claude can't find vendor rates, Maple Court's rules or the Riverside
key-access procedure, because that login can't read them. Checked: as
staff.riverside, `get_document` lists 13 documents and "Vendor rates" is
not found.

Why not the secret key: it bypasses row-level security, so one bug or one
clever question would expose every document. Why one fixed login: Claude
Desktop runs the server on one person's computer, so the server acts as
that person. When the server moves to the VM in phase 7 for several
people, each person signs in with their own token instead.

Supabase logins last an hour. Before each tool call the server refreshes
the session, and signs in again if that fails, so Claude Desktop can stay
open all day.

### Source ids

`S26` is chunk 26 in the database. It's short (Claude copies it reliably),
unique, and stable: re-uploading a document makes new chunks with new ids,
so an old citation never silently points at new text. Every result also
carries the human label (document > section, page) for the Sources list.

### verify_answer, plainly

For each sentence of the draft it finds the citation (or the next one in
the same paragraph, for "... $50. After that $10 a day. [S26]"), pulls out
every number (`$1,200.00`, `5th`, `8:30`, `30%`, also "two" and "twelve" in
the source), and checks each one is in the cited source's text or its
title, page and date, or in the user's question (their rent amount, how
many days late). Formatting differences pass (`$50.00` = `$50`,
`two` = `2`). A number found in a different retrieved source fails with
"it appears in S27, cite that". A calculation shown with `=` is allowed:
the money amounts it starts from must be in the source; plain counts like
"3 days late" may come from the question and only get a warning.

What it can't do: judge meaning. "$50" passes if the cited text says $50,
even if the text says it's a deposit, not a fee. The Project instructions
and the by-hand check cover that.

### Near-topic questions ("Bitcoin rent", "vacation days")

Phase 4 found two questions the score floor can't catch: they sound like
rent and maintenance questions, so the search returns rent and maintenance
sections with good scores. Phase 5 adds a cheap, deterministic signal:
`search_policies` lists question words that appear in **no document the
login can read** (checked with Postgres's English stemming), as a
`coverage_warning`. "Bitcoin" and "vacation" appear nowhere, so Claude is
told the results may be about a nearby topic. The instructions tell Claude
to answer "not covered" when the answer depends on those words, but to
answer anyway when a result covers the same thing under another name (a
"returned check" is a "bounced check").

Measured with `uv run scripts/eval_answer_layer.py` on the 55 test
questions:

| Check | Result |
|---|---|
| Not-covered questions caught (no strong match, or a coverage warning) | **8 of 8** (phase 4's search alone: 6 of 8) |
| Answerable questions that also get a warning | 5 of 45: Airbnb (the lease says "home-sharing"), bounced, paperwork, visitor/spots, raising. All synonyms the warning text tells Claude to accept. |
| verify_answer passes a correct draft built from a key fact | 38 of 38 |
| verify_answer rejects the same draft with the number changed | 38 of 38 |

Honest caveat: the list of everyday words the warning ignores ("quickly",
"wants", "exactly" ...) was extended after seeing this test set, so 5 of 45
is a little flattering. GitHub Actions runs this script on every push and
fails if verify_answer ever gets a draft wrong.

### Gap log

Questions with no strong match, or with a coverage warning, are appended
to `mcp_server/logs/unanswered.jsonl` (git-ignored) with time, login and
the missing words. That's the list of policies the company may be missing.
The web app (phase 6) can show it.

### Why the instructions live in two places

The same text is sent as the MCP server's own instructions (some clients
show it to Claude automatically) and goes in the Claude Project (which
Claude Desktop always applies). The Project copy is the one that counts.
