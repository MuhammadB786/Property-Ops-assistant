"""Cut a document's Blocks into chunks, one section at a time.

Why by section and not every N characters: a fixed cut can split "Tenants pay
for drain clogs" from "...caused by grease" and the search then finds half an
answer. A section is the unit the author wrote about one topic, so it is the
natural thing to retrieve and cite.

Rules:
1. Each heading starts a new section. The section's path is the chain of
   headings above it, e.g. "Maintenance and emergency procedure >
   Emergencies > Water leaks". The document title is always the first part.
2. A section that fits in MAX_TOKENS is one chunk.
3. A longer section is split between blocks (paragraphs, lists, tables), and
   only splits a block when that one block is too big on its own: lists
   between items, tables between rows (repeating the header row), paragraphs
   between sentences.
4. Every chunk is embedded as "path + blank line + text", so even a chunk
   that says "Call the on-call line within 15 minutes" carries the words
   "Water leaks" for the search to match.

Tokens are counted with the embedding model's own tokenizer. gte-small reads
at most 512 tokens and silently ignores the rest, so MAX_TOKENS (450) leaves
room to spare; most sections land around 100-450.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

from .blocks import Block

MAX_TOKENS = 450

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"(])")


@dataclass
class Chunk:
    chunk_index: int
    section_path: str
    page_start: int | None
    page_end: int | None
    content: str
    token_count: int

    @property
    def embed_text(self) -> str:
        return embed_text(self.section_path, self.content)


def embed_text(section_path: str, content: str) -> str:
    return f"{section_path}\n\n{content}"


def _is_title_heading(blocks: list[Block], document_title: str) -> bool:
    """Is the first block the document's own title printed at the top?

    Yes if it says the same as the title, or if it's bigger than every other
    heading in the file (like "Northstar Tenant Handbook 2026" above sections).
    The path already starts with the title, so this heading is skipped to avoid
    "Tenant handbook > Tenant handbook > ...".
    """
    if not blocks or blocks[0].kind != "heading":
        return False
    first = blocks[0]
    if first.text.strip().lower() == document_title.strip().lower() or first.level == 0:
        return True
    others = [b for b in blocks[1:] if b.kind == "heading"]
    return bool(others) and all(h.level > first.level for h in others)


def _sections(blocks: list[Block], document_title: str) -> list[tuple[list[str], list[Block]]]:
    """Group blocks under their heading path."""
    if _is_title_heading(blocks, document_title):
        blocks = blocks[1:]

    sections: list[tuple[list[str], list[Block]]] = []
    stack: list[Block] = []
    for block in blocks:
        if block.kind == "heading":
            while stack and stack[-1].level >= block.level:
                stack.pop()
            stack.append(block)
            continue
        path = [h.text for h in stack]
        if sections and sections[-1][0] == path:
            sections[-1][1].append(block)
        else:
            sections.append((path, [block]))
    return sections


def _split_block(block: Block, fits: Callable[[str], bool]) -> list[Block]:
    """Break one too-big block into pieces that each fit."""
    if block.kind == "table":
        lines = block.text.split("\n")
        header, rows = lines[0], lines[1:]
        units, joiner, repeat = rows, "\n", header
    elif block.kind == "list":
        units, joiner, repeat = block.text.split("\n"), "\n", None
    else:
        units, joiner, repeat = SENTENCE_SPLIT.split(block.text), " ", None

    # A single unit that still doesn't fit (a giant sentence): cut by words.
    small_units: list[str] = []
    for unit in units:
        if fits(unit):
            small_units.append(unit)
            continue
        words, piece = unit.split(), []
        for word in words:
            if piece and not fits(" ".join(piece + [word])):
                small_units.append(" ".join(piece))
                piece = []
            piece.append(word)
        if piece:
            small_units.append(" ".join(piece))

    pieces: list[Block] = []
    current: list[str] = []

    def text_of(parts: list[str]) -> str:
        return joiner.join(([repeat] if repeat else []) + parts)

    for unit in small_units:
        if current and not fits(text_of(current + [unit])):
            pieces.append(Block(block.kind, text_of(current), page_start=block.page_start, page_end=block.page_end))
            current = []
        current.append(unit)
    if current:
        pieces.append(Block(block.kind, text_of(current), page_start=block.page_start, page_end=block.page_end))
    return pieces


def _pages(blocks: list[Block]) -> tuple[int | None, int | None]:
    starts = [b.page_start for b in blocks if b.page_start is not None]
    ends = [b.page_end for b in blocks if b.page_end is not None]
    return (min(starts) if starts else None, max(ends) if ends else None)


def chunk_blocks(
    blocks: list[Block],
    document_title: str,
    count_tokens: Callable[[str], int],
    max_tokens: int = MAX_TOKENS,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path, section_blocks in _sections(blocks, document_title):
        section_path = " > ".join([document_title, *path])

        def fits(text: str) -> bool:
            return count_tokens(embed_text(section_path, text)) <= max_tokens

        pieces: list[Block] = []
        for block in section_blocks:
            pieces.extend([block] if fits(block.text) else _split_block(block, fits))

        group: list[Block] = []

        def emit() -> None:
            content = "\n\n".join(b.text for b in group)
            page_start, page_end = _pages(group)
            chunks.append(
                Chunk(
                    chunk_index=len(chunks),
                    section_path=section_path,
                    page_start=page_start,
                    page_end=page_end,
                    content=content,
                    token_count=count_tokens(embed_text(section_path, content)),
                )
            )

        for piece in pieces:
            if group and not fits("\n\n".join(b.text for b in group + [piece])):
                emit()
                group = []
            group.append(piece)
        if group:
            emit()
    return chunks
