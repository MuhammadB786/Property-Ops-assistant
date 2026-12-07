# MCP server (phase 5)

Claude Desktop's way into the document library. Three read-only tools:
`search_policies`, `get_document`, `verify_answer`.

| File | What |
|---|---|
| `server.py` | the MCP server (official `mcp` SDK, stdio). Claude Desktop starts this file. |
| `library.py` | the work behind the tools: search with source ids, whole documents, coverage warnings, gap log |
| `verify.py` | verify_answer's checks: cited ids were retrieved, numbers are in the cited text |
| `staff_login.py` | signs in to Supabase as one staff login from `.env`, so row-level security applies |
| `project_instructions.md` | the Claude Project instructions (also sent as the server's instructions) |
| `logs/unanswered.jsonl` | questions the documents may not cover (git-ignored, made on first use) |

Setup and how it works: [docs/mcp.md](../docs/mcp.md).

```powershell
uv run scripts/mcp_check.py               # does it work? (no Claude needed)
uv run scripts/install_claude_desktop.py  # connect Claude Desktop
uv run scripts/eval_answer_layer.py       # coverage warnings and verify_answer on the 55 test questions
```
