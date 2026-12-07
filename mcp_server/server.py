"""Property ops MCP server: Claude Desktop's way into the document library.

Claude Desktop starts this file as a child process and talks to it over
stdin/stdout using the Model Context Protocol (MCP). It offers three tools:

    search_policies   hybrid search (phase 3), each result with its source id,
                      document, section, page and text
    get_document      a whole document, section by section, with source ids
    verify_answer     checks a draft answer's citations and numbers

Run it by hand to check it starts (it then waits silently for Claude; stop
it with Ctrl+C):

    uv run mcp_server/server.py

Setup for Claude Desktop: docs/mcp.md. Nothing here calls the Claude API.
Never print() in this process: stdout carries the MCP messages, so logs go
to stderr (Claude Desktop saves them as mcp-server-property-ops.log).
"""

from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path
from typing import Annotated

# Claude Desktop starts this file from its own folder, so put the repo root
# on the import path to reach backend/ and mcp_server/.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp_types import ToolAnnotations  # noqa: E402
from pydantic import Field  # noqa: E402

from mcp_server.library import Library  # noqa: E402
from mcp_server.staff_login import SetupError, StaffLogin  # noqa: E402

logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("property-ops")

INSTRUCTIONS = (Path(__file__).parent / "project_instructions.md").read_text(encoding="utf-8")
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

mcp = MCPServer("property-ops", title="Property ops assistant", version="0.5.0", instructions=INSTRUCTIONS)

_library: Library | None = None
_library_error: str | None = None
_ready = threading.Event()


def _start() -> None:
    """Log in and load gte-small in the background, so Claude Desktop sees
    the server start at once. The first tool call waits for this."""
    global _library, _library_error
    try:
        library = Library(StaffLogin())
        library.login.client()
        library.embedder.embed(["warm up"])  # loads the model (a few seconds)
        _library = library
        log.info("Ready")
    except SetupError as exc:
        _library_error = str(exc)
        log.error(_library_error)
    except Exception as exc:  # shown to Claude, which shows the user
        _library_error = f"The server couldn't start: {exc!r}. See docs/mcp.md, Troubleshooting."
        log.exception("Startup failed")
    finally:
        _ready.set()


def safely(work) -> dict:
    """Turn an unexpected error into a message Claude can pass on, instead
    of MCP's bare "Error executing tool"."""
    try:
        return work()
    except Exception as exc:
        log.exception("Tool failed")
        return {"status": "error", "message": f"{type(exc).__name__}: {exc}",
                "answer_rule": "Tell the user the document tools failed; don't answer without them."}


def library() -> Library:
    if not _ready.wait(timeout=120):
        raise RuntimeError("Still loading the search model. Try again in a few seconds.")
    if _library is None:
        raise RuntimeError(_library_error or "The server failed to start.")
    return _library


@mcp.tool(annotations=READ_ONLY)
def search_policies(
    question: Annotated[str, Field(description="The user's question, in their words.")],
    property: Annotated[
        str | None,
        Field(description="Property name if the question is about one, e.g. 'Maple Court'. "
                          "Company-wide documents are always included."),
    ] = None,
    max_results: Annotated[int, Field(ge=1, le=10, description="How many sections to return.")] = 6,
) -> dict:
    """Search Northstar's policies, procedures, leases and vendor documents.

    Returns the best-matching sections, each with a source_id (like "S26") to
    cite in square brackets, the document, section, page, version and exact
    text. status "no_strong_match" means the documents don't cover the
    question: say so instead of answering. Only current document versions
    the logged-in staff member may read are searched."""
    return safely(lambda: library().search_policies(question, property, max_results))


@mcp.tool(annotations=READ_ONLY)
def get_document(
    source_id: Annotated[
        str | None, Field(description="A source id from search results, e.g. 'S26'. Returns its whole document.")
    ] = None,
    title: Annotated[str | None, Field(description="Or a document title, e.g. 'Pet policy'.")] = None,
) -> dict:
    """Read a whole document, section by section, each section with its own
    source_id. Use it for the context around a search result, or to read a
    policy end to end. Called with neither argument, it lists the documents."""
    return safely(lambda: library().get_document(source_id, title))


@mcp.tool(annotations=READ_ONLY)
def verify_answer(
    draft: Annotated[str, Field(description="Your full draft answer, with [S##] citations.")],
    cited_ids: Annotated[
        list[str] | None, Field(description="The source ids the draft cites, e.g. ['S26', 'S31'].")
    ] = None,
    question: Annotated[
        str | None, Field(description="The user's question. Numbers from it (their rent, days late) "
                                      "may appear in the draft without a source.")
    ] = None,
) -> dict:
    """Check a draft answer before sending it. Confirms every cited source id
    was really returned by search_policies or get_document, and that every
    number in the draft appears in the text of the source it cites (or in
    the user's question, when you pass it). Returns
    ok, plus problems to fix. Fix them and verify again before answering."""
    return safely(lambda: library().verify_answer(draft, cited_ids, question))


def main() -> None:
    threading.Thread(target=_start, name="startup", daemon=True).start()
    mcp.run("stdio")


if __name__ == "__main__":
    main()
