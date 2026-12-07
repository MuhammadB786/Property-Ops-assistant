"""Section-based chunking rules."""

from backend.ingest.blocks import Block
from backend.ingest.chunking import chunk_blocks
from backend.ingest.extract import extract
from conftest import SEED, rough_tokens


def test_one_chunk_per_section_with_full_path_and_pages():
    doc = extract(SEED / "tenant-handbook.pdf")
    chunks = chunk_blocks(doc.blocks, "Tenant handbook", rough_tokens)
    paths = [c.section_path for c in chunks]
    assert "Tenant handbook > Damage and charge-backs > Drain clogs" in paths
    # The title printed at the top isn't repeated in the path.
    assert not any(p.startswith("Tenant handbook > Tenant handbook") for p in paths)
    emergency = next(c for c in chunks if c.section_path.endswith("What counts as an emergency"))
    assert (emergency.page_start, emergency.page_end) == (1, 2)  # list runs onto page 2
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_embed_text_starts_with_the_path():
    blocks = [Block("heading", "Water leaks", level=2, page_start=1), Block("paragraph", "Shut off the valve.", page_start=1)]
    (chunk,) = chunk_blocks(blocks, "Maintenance", rough_tokens)
    assert chunk.embed_text == "Maintenance > Water leaks\n\nShut off the valve."


def test_long_section_splits_between_paragraphs_and_stays_under_the_limit():
    paragraphs = [Block("paragraph", f"Paragraph {i}. " + "word " * 60, page_start=i) for i in range(1, 9)]
    blocks = [Block("heading", "Long section", level=1, page_start=1), *paragraphs]
    chunks = chunk_blocks(blocks, "Doc", rough_tokens, max_tokens=200)
    assert len(chunks) > 1
    assert all(c.token_count <= 200 for c in chunks)
    assert all(c.section_path == "Doc > Long section" for c in chunks)
    # Nothing lost, nothing repeated.
    joined = "\n\n".join(c.content for c in chunks)
    assert all(joined.count(f"Paragraph {i}.") == 1 for i in range(1, 9))
    # Page ranges follow the paragraphs in each chunk.
    assert chunks[0].page_start == 1 and chunks[-1].page_end == 8


def test_big_table_splits_by_rows_and_repeats_the_header():
    rows = "\n".join(f"Vendor {i} | $1{i}0 per hour | notes " + "x " * 10 for i in range(30))
    table = Block("table", "Vendor | Rate | Notes\n" + rows, page_start=1)
    chunks = chunk_blocks([table], "Rates", rough_tokens, max_tokens=150)
    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.content.startswith("Vendor | Rate | Notes\n")
        assert chunk.token_count <= 150
    assert sum(c.content.count("per hour") for c in chunks) == 30


def test_big_list_splits_between_items():
    items = "\n".join(f"- Step {i}: " + "do the thing " * 8 for i in range(20))
    chunks = chunk_blocks([Block("list", items)], "Doc", rough_tokens, max_tokens=120)
    assert len(chunks) > 1
    for chunk in chunks:
        assert all(line.startswith("- Step") for line in chunk.content.split("\n"))


def test_a_giant_sentence_is_cut_by_words():
    chunks = chunk_blocks([Block("paragraph", "word " * 1000)], "Doc", rough_tokens, max_tokens=100)
    assert all(c.token_count <= 100 for c in chunks)
    assert sum(len(c.content.split()) for c in chunks) == 1000


def test_text_before_the_first_heading_belongs_to_the_document():
    blocks = [Block("paragraph", "Intro."), Block("heading", "A", level=1), Block("paragraph", "Body."),
              Block("heading", "B", level=1), Block("paragraph", "More.")]
    chunks = chunk_blocks(blocks, "Doc", rough_tokens)
    assert [c.section_path for c in chunks] == ["Doc", "Doc > A", "Doc > B"]


def test_deeper_heading_nests_and_sibling_replaces():
    blocks = [
        Block("heading", "Emergencies", level=1), Block("heading", "Water", level=2), Block("paragraph", "w"),
        Block("heading", "Gas", level=2), Block("paragraph", "g"),
        Block("heading", "Logging", level=1), Block("paragraph", "l"),
    ]
    paths = [c.section_path for c in chunk_blocks(blocks, "Doc", rough_tokens)]
    assert paths == ["Doc > Emergencies > Water", "Doc > Emergencies > Gas", "Doc > Logging"]
