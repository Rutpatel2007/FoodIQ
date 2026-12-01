"""
Source-document access for evidence lineage (Phase 15).

Resolves a source document to its archived PDF by checksum (never by an invented path) and returns the full
extracted text of a physical PDF page from the archived extraction files.
"""
import hashlib
import json
import re
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional

from backend.app.config import settings


def _pdf_dirs():
    return [settings.ETERNAL_PACK_DIR / "PDFs", settings.SWIGGY_PACK_DIR / "PDFs"]


@lru_cache(maxsize=1)
def _pdf_index() -> Dict[str, Path]:
    """sha256 -> archived PDF path."""
    idx = {}
    for d in _pdf_dirs():
        if d.exists():
            for f in d.glob("*.pdf"):
                idx[hashlib.sha256(f.read_bytes()).hexdigest()] = f
    return idx


def resolve_pdf(document_id: str, db_path: str) -> Optional[Path]:
    """Archived PDF whose SHA-256 matches source_documents.file_checksum_sha256; None if no verified match."""
    with sqlite3.connect(db_path) as c:
        row = c.execute("SELECT file_checksum_sha256 FROM source_documents WHERE document_id=?", (document_id,)).fetchone()
    if not row or not row[0]:
        return None
    return _pdf_index().get(row[0])


@lru_cache(maxsize=1)
def _swiggy_pages() -> Dict[tuple, str]:
    fp = settings.SWIGGY_PACK_DIR / "FoodIQ_Swiggy_Research_Pack" / "sources" / "page_text" / "all_pages.jsonl"
    out = {}
    if fp.exists():
        for line in fp.open(encoding="utf-8"):
            d = json.loads(line)
            out[(d["document_id"], int(d["pdf_page"]))] = d.get("page_text") or ""
    return out


def page_text(page_id: str) -> Optional[str]:
    """Full extracted text for a page id like ETERNAL-Q2FY27-P13 or SWIGGY-Q1FY26-P07 (None if not extracted)."""
    m = re.match(r"^(ETERNAL|SWIGGY)-(.+)-P(\d+)$", page_id or "")
    if not m:
        return None
    company, doc, page = m.group(1), m.group(2), int(m.group(3))
    if company == "SWIGGY":
        return _swiggy_pages().get((doc, page))
    base = settings.ETERNAL_PACK_DIR / "FoodIQ_Eternal_Package" / "Extracted_text" / "page_by_page"
    for name in (f"{doc}_page_{page:02d}.txt", f"{doc}_page_{page}.txt"):
        fp = base / name
        if fp.exists():
            return fp.read_text(encoding="utf-8", errors="replace")
    ocr = settings.ETERNAL_PACK_DIR / "FoodIQ_Eternal_Package" / "Annexure_OCR" / f"{doc}_annexure_page_{page}.txt"
    if ocr.exists():
        return ocr.read_text(encoding="utf-8", errors="replace")
    return None


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower().replace("’", "'")).strip()


def excerpt_on_page(excerpt: str, page_id: str) -> Optional[bool]:
    """True if the excerpt occurs on the page (whitespace/punctuation-insensitive); None if the page has no text."""
    t = page_text(page_id)
    if t is None or not t.strip():
        return None
    return _norm(excerpt) in _norm(t)
