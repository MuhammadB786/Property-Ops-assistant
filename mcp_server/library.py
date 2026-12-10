"""The work behind the three tools, kept apart from the MCP plumbing in
server.py so it can be tested and called from scripts.

Source ids: every chunk is cited as S + its database id ("S26"). The id
never changes while that version of the document exists, so a citation
written today still points at the same text tomorrow.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

from backend.ingest.embedding import get_embedder
from backend.search import Hit, find_property_id, search

from .staff_login import REPO_ROOT, StaffLogin
from .verify import Source, verify

log = logging.getLogger("property-ops")

GAP_LOG = REPO_ROOT / "mcp_server" / "logs" / "unanswered.jsonl"
MAX_DOCUMENT_CHUNKS = 60
REMEMBERED_SOURCES = 5000

# Words that say nothing about what a question is about.
STOPWORDS = set("""
a about above after again against all am an and any are as at be because been before being
below between both but by can could did do does doing down during each few for from further
get gets got had has have having he her here hers him his how i if in into is it its itself
just me more most my no nor not now of off on once only or other our ours out over own same
she should so some such than that the their theirs them then there these they this those
through to too under until up very was we were what when where which while who whom why will
with would you your yours yourself ever also may might must shall need needs per still yet
many much tell know want like okay ok please anyone someone something thing things way get
allowed allow okay let lets us does dont don't can't cant isn't whats what's who's
""".split()) | set("""
able actually already always another anything around away back best better big called come
comes coming deal dealing done else enough even every exactly example fine first found give
given going gone good half happen happens help keep last later least less little long look
make makes making mean means next nothing often options other others part people possible
quick quickly real really right said same says see seem small special start still sure take
takes taking than thanks today tomorrow told usually wants wanted well whole within without
work works wrong year years yesterday
""".split())


def make_source_id(chunk_id: int) -> str:
    return f"S{chunk_id}"


def pages_label(start: int | None, end: int | None) -> str:
    if start is None:
        return ""
    return f"p. {start}" if end in (None, start) else f"pp. {start}-{end}"


class Library:
    """One per server process. Remembers what it has shown Claude, so
    verify_answer can tell a real citation from an invented one."""

    def __init__(self, login: StaffLogin, embedder=None) -> None:
        self.login = login
        # Phase 7: gte-small runs in the Supabase edge function "embed" (no
        # PyTorch), called as this login. EMBEDDER=local runs it here instead.
        self.embedder = embedder or get_embedder(bearer=login.access_token, apikey=login.key)
        self.retrieved: dict[str, Source] = {}
        self._lock = threading.Lock()

    # ---------------------------------------------------------------- search

    def search_policies(self, question: str, property_name: str | None = None, max_results: int = 6) -> dict:
        question = (question or "").strip()
        if not question:
            return {"status": "error", "message": "Ask a question."}
        max_results = max(1, min(int(max_results or 6), 10))
        client = self.login.client()

        property_id = None
        if property_name:
            property_id = find_property_id(client, property_name)
            if property_id is None:
                names = [r["name"] for r in client.table("properties").select("name").order("name").execute().data]
                return {
                    "status": "unknown_property",
                    "message": f"No single property matches '{property_name}' for this login.",
                    "properties_this_login_can_see": names,
                }
        else:
            # Claude doesn't always pass the property, even when the question
            # names it ("A Maple Court tenant wants a dog..."). Without the
            # filter the company-wide rule can outrank the stricter property
            # rule, so detect the name here.
            found = property_in_question(question, client.table("properties").select("id, name").execute().data)
            if found:
                property_id, property_name = found["id"], found["name"]

        result = search(client, question, self.embedder, property_id=property_id, match_count=max_results)
        if not result.strong:
            self._log_gap(question, property_name, "no_strong_match", [])
            return {
                "status": "no_strong_match",
                "question": question,
                "property": property_name,
                "results": [],
                "answer_rule": (
                    "Nothing in the documents this login can read matches this question strongly. "
                    "Tell the user our documents don't cover it. Don't answer from general knowledge."
                ),
            }

        results = [self._remember_hit(h) for h in result.hits]
        local_docs = sorted({h.document_title for h in result.hits if h.property_name})
        candidates = words_not_in(question, [h.section_path + " " + h.content for h in result.hits])
        missing = [w for w in candidates if not self._library_mentions(client, w)]
        if missing:
            self._log_gap(question, property_name, "words_not_in_any_document", missing)
        answer = {
            "status": "found",
            "question": question,
            "property": property_name,
            "results": results,
            "answer_rule": (
                "Answer only from these results. Put the source id in square brackets after each "
                "claim, like [S26]. Quote numbers, fees and deadlines exactly. If none of the results "
                "actually answers the question, say our documents don't cover it."
            ),
        }
        if local_docs:
            answer["property_rule"] = (
                f"Some results come from property-specific documents ({', '.join(local_docs)}). Where they "
                "differ from a company-wide document (limits, fees, counts), the property document wins: "
                "answer with its numbers and say the company-wide rule doesn't apply there."
            )
        if missing:
            answer["words_not_in_any_document"] = missing
            answer["coverage_warning"] = (
                f"No document this login can read mentions: {', '.join(missing)}. These results may be "
                "about a nearby topic rather than this question. If a result covers the same thing under "
                "another name (a 'returned check' is a 'bounced check'), answer from it. If the answer "
                "depends on something no document mentions, say our documents don't cover it."
            )
        return answer

    def _remember_hit(self, h: Hit) -> dict:
        sid = make_source_id(h.chunk_id)
        scope = h.property_name or "All properties (company-wide)"
        self._remember(Source(
            source_id=sid,
            citation=h.citation,
            text=" ".join([h.document_title, h.section_path, h.content, h.effective_date or "",
                           f"version {h.document_version}", h.pages]),
        ))
        return {
            "source_id": sid,
            "document": h.document_title,
            "section": h.section_path,
            "pages": h.pages or None,
            "version": h.document_version,
            "effective_date": h.effective_date,
            "applies_to": scope,
            "match_strength": round(h.similarity, 3),
            "text": h.content,
        }

    @staticmethod
    def _library_mentions(client, word: str) -> bool:
        """Does any current document chunk this login can read contain the
        word? Uses Postgres's English stemming, like the keyword search."""
        rows = (client.table("chunks").select("id, documents!inner(is_current)")
                .eq("documents.is_current", True)
                .text_search("fts", word, options={"config": "english", "type": "plain"})
                .limit(1).execute().data)
        return bool(rows)

    # ---------------------------------------------------------- get_document

    def get_document(self, source_id: str | None = None, title: str | None = None) -> dict:
        client = self.login.client()
        cols = "id, title, version, is_current, effective_date, doc_type, audience, min_role, page_count, status, properties(name)"

        if source_id:
            m = re.search(r"\d+", source_id)
            if not m:
                return {"status": "error", "message": f"'{source_id}' is not a source id like S26."}
            rows = client.table("chunks").select("document_id").eq("id", int(m.group())).execute().data
            if not rows:
                return {"status": "not_found",
                        "message": f"{source_id} doesn't exist or this login can't read it."}
            docs = client.table("documents").select(cols).eq("id", rows[0]["document_id"]).execute().data
        elif title:
            docs = (client.table("documents").select(cols).ilike("title", f"%{title.strip()}%")
                    .eq("is_current", True).order("title").execute().data)
            if not docs:
                return {"status": "not_found",
                        "message": f"No current document with '{title}' in its title that this login can read.",
                        "documents_this_login_can_read": self._titles(client)}
            if len(docs) > 1:
                exact = [d for d in docs if d["title"].lower() == title.strip().lower()]
                if len(exact) != 1:
                    return {"status": "several_matches",
                            "message": "Several documents match. Call again with the exact title.",
                            "titles": [self._label(d) for d in docs]}
                docs = exact
        else:
            return {"status": "error", "message": "Give a source_id (like S26) or a document title.",
                    "documents_this_login_can_read": self._titles(client)}

        doc = docs[0]
        chunks = (client.table("chunks").select("id, chunk_index, section_path, page_start, page_end, content")
                  .eq("document_id", doc["id"]).order("chunk_index").limit(MAX_DOCUMENT_CHUNKS + 1)
                  .execute().data)
        truncated = len(chunks) > MAX_DOCUMENT_CHUNKS
        chunks = chunks[:MAX_DOCUMENT_CHUNKS]
        sections = []
        for c in chunks:
            sid = make_source_id(c["id"])
            pages = pages_label(c["page_start"], c["page_end"])
            self._remember(Source(
                source_id=sid,
                citation=f"{sid}: {c['section_path']}" + (f", {pages}" if pages else ""),
                text=" ".join([doc["title"], c["section_path"], c["content"], doc["effective_date"] or "",
                               f"version {doc['version']}", pages]),
                is_current=doc["is_current"],
            ))
            sections.append({"source_id": sid, "section": c["section_path"], "pages": pages or None,
                             "text": c["content"]})

        out = {
            "status": "found",
            "document": doc["title"],
            "version": doc["version"],
            "is_current": doc["is_current"],
            "effective_date": doc["effective_date"],
            "applies_to": (doc.get("properties") or {}).get("name") or "All properties (company-wide)",
            "doc_type": doc["doc_type"],
            "audience": doc["audience"],
            "page_count": doc["page_count"],
            "sections": sections,
        }
        if not doc["is_current"]:
            current = (client.table("documents").select("title, version").ilike("title", doc["title"])
                       .eq("is_current", True).execute().data)
            out["warning"] = (
                "This is a RETIRED version. Don't answer from it. "
                + (f"The current one is version {current[0]['version']}." if current else "")
            )
        if truncated:
            out["note"] = f"Only the first {MAX_DOCUMENT_CHUNKS} sections are shown."
        return out

    @staticmethod
    def _label(doc: dict) -> str:
        prop = (doc.get("properties") or {}).get("name")
        return f"{doc['title']} (v{doc['version']}{', ' + prop if prop else ''})"

    def _titles(self, client) -> list[str]:
        docs = (client.table("documents").select("title, version, properties(name)")
                .eq("is_current", True).order("title").execute().data)
        return [self._label(d) for d in docs]

    # --------------------------------------------------------- verify_answer

    def verify_answer(self, draft: str, cited_ids: list[str] | None = None, question: str | None = None) -> dict:
        with self._lock:
            retrieved = dict(self.retrieved)
        return verify(draft, cited_ids, retrieved, question).as_dict()

    # ---------------------------------------------------------------- helpers

    def _remember(self, src: Source) -> None:
        with self._lock:
            self.retrieved.pop(src.source_id, None)
            self.retrieved[src.source_id] = src
            while len(self.retrieved) > REMEMBERED_SOURCES:
                self.retrieved.pop(next(iter(self.retrieved)))

    def _log_gap(self, question: str, property_name: str | None, kind: str, missing: list[str]) -> None:
        """Questions the documents may not answer, for finding missing policies."""
        try:
            GAP_LOG.parent.mkdir(parents=True, exist_ok=True)
            with GAP_LOG.open("a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "login": self.login.email,
                    "question": question,
                    "property": property_name,
                    "kind": kind,
                    "words_not_in_results": missing,
                }) + "\n")
        except OSError as exc:  # never fail a search because of the log
            log.warning("Could not write %s: %s", GAP_LOG, exc)


GENERIC_PROPERTY_WORDS = {"apartments", "apartment", "townhomes", "townhouses", "homes", "condos",
                          "the", "at", "of", "building", "residences", "lofts"}


def property_in_question(question: str, properties: list[dict]) -> dict | None:
    """The one property the question names, by full name or by its
    distinctive part ("Maple Court" for "Maple Court Apartments")."""
    q = " " + re.sub(r"[^a-z0-9]+", " ", question.lower()) + " "
    hits = []
    for p in properties:
        words = re.sub(r"[^a-z0-9]+", " ", p["name"].lower()).split()
        core = [w for w in words if w not in GENERIC_PROPERTY_WORDS]
        if f" {' '.join(words)} " in q or (core and f" {' '.join(core)} " in q):
            hits.append(p)
    return hits[0] if len(hits) == 1 else None


def _stem(word: str) -> str:
    for suffix in ("ing", "ies", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def words_not_in(question: str, texts: list[str]) -> list[str]:
    """Question words that appear in none of the result texts (a quick first
    pass; search_policies then asks the database whether ANY document
    mentions them).

    This is the hint for near-topic matches: "Can tenants pay rent in
    Bitcoin?" finds the rent payment section, but no document anywhere says
    "bitcoin". It can't catch synonyms, so it's a warning for Claude to
    weigh, not a verdict."""
    haystack = " ".join(texts).lower()
    missing = []
    for word in dict.fromkeys(re.findall(r"[a-z][a-z'-]+", question.lower())):
        word = re.sub(r"'s$", "", word).strip("'-")
        if len(word) < 4 or word in STOPWORDS:
            continue
        if _stem(word) not in haystack:
            missing.append(word)
    return missing
