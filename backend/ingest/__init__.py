"""Phase 2: turn uploaded files into searchable, cited chunks."""

from .pipeline import DocumentMeta, IngestResult, ingest_file, prepare

__all__ = ["DocumentMeta", "IngestResult", "ingest_file", "prepare"]
