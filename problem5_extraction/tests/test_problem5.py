"""Problem 5 tests — run from inside problem5_extraction/ or from the
repo root: pytest -q (no LLM key needed; fallback paths)."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from problem5_extraction import llm
from problem5_extraction.app import UPLOADS_DIR, router as extract_router
from problem5_extraction.extraction import extract

app = FastAPI()
app.include_router(extract_router)
client = TestClient(app)
SAMPLES_5 = Path(__file__).resolve().parents[1] / "sample_docs"


@pytest.fixture(autouse=True)
def _clean_uploads():
    """Uploads are saved to disk by the endpoint: remove every file a
    test saved, so tests never leave real files in uploads/."""
    before = set(UPLOADS_DIR.iterdir()) if UPLOADS_DIR.exists() else set()
    yield
    if UPLOADS_DIR.exists():
        for p in UPLOADS_DIR.iterdir():
            if p not in before and p.is_file():
                p.unlink()


def _saved_files():
    return list(UPLOADS_DIR.iterdir()) if UPLOADS_DIR.exists() else []


def test_uploads_dir_is_shared_repo_root():
    """Uploads are centralized: Problem 5 saves into the same shared
    uploads/ folder at the repo root as Problem 1 (decision 9)."""
    from problem1_rag.app import UPLOADS_DIR as p1_uploads
    root = Path(__file__).resolve().parents[2]
    assert UPLOADS_DIR == root / "uploads"
    assert UPLOADS_DIR == p1_uploads


def test_extraction_clean_and_missing_field():
    invoice, mode = extract((SAMPLES_5 / "invoice-001-clean.txt").read_text())
    assert invoice.total_amount == 1750.00
    assert invoice.invoice_number == "INV-2026-001"
    assert not invoice.missing_fields or "buyer_name" not in str(invoice.missing_fields)

    invoice2, _ = extract((SAMPLES_5 / "invoice-002-no-buyer.txt").read_text())
    assert invoice2.buyer_name is None
    assert any("buyer_name" in m for m in invoice2.missing_fields)


def test_extract_endpoint():
    r = client.post("/extract/upload",
                    files={"file": ("invoice-001-clean.txt",
                                    (SAMPLES_5 / "invoice-001-clean.txt").read_bytes(),
                                    "text/plain")})
    assert r.status_code == 200, r.text
    assert r.json()["invoice"]["total_amount"] == 1750.00


def test_upload_saves_file_with_random_prefix():
    """A valid upload is saved to uploads/ as <8-digit-random>_<name>,
    with the same bytes, and the response reports the saved name."""
    content = (SAMPLES_5 / "invoice-001-clean.txt").read_bytes()
    r = client.post("/extract/upload",
                    files={"file": ("invoice-001-clean.txt", content, "text/plain")})
    assert r.status_code == 200, r.text
    body = r.json()
    saved_name = body.get("saved_as")
    assert saved_name, body
    assert re.fullmatch(r"\d{8}_invoice-001-clean\.txt", saved_name), saved_name
    assert body["filename"] == "invoice-001-clean.txt"
    saved_path = UPLOADS_DIR / saved_name
    assert saved_path.is_file()
    assert saved_path.read_bytes() == content


def test_upload_same_filename_twice_gets_different_names():
    """Re-uploading the same invoice must never overwrite: the two
    saved files get different random numbers."""
    content = (SAMPLES_5 / "invoice-001-clean.txt").read_bytes()
    names = []
    for _ in range(2):
        r = client.post("/extract/upload",
                        files={"file": ("invoice-001-clean.txt", content, "text/plain")})
        assert r.status_code == 200, r.text
        names.append(r.json()["saved_as"])
    assert names[0] != names[1], names
    assert (UPLOADS_DIR / names[0]).is_file()
    assert (UPLOADS_DIR / names[1]).is_file()


def test_upload_rejects_unsupported_type_and_saves_nothing():
    """A .exe (or .jpg) upload is rejected 400 and nothing is saved."""
    before_files = _saved_files()
    r = client.post("/extract/upload",
                    files={"file": ("evil.exe", b"MZ" + b"\x00" * 10,
                                    "application/octet-stream")})
    assert r.status_code == 400, r.text
    assert "only .pdf and .txt" in r.json()["detail"]
    assert _saved_files() == before_files

    r = client.post("/extract/upload",
                    files={"file": ("photo.jpg", b"\xff\xd8\xff" + b"\x00" * 10,
                                    "image/jpeg")})
    assert r.status_code == 400, r.text
    assert _saved_files() == before_files


def test_upload_rejects_oversized_file(monkeypatch):
    """An oversized file is rejected 413 and nothing is saved. The
    size limit is overridden in the test — no real 10 MB file is made."""
    monkeypatch.setattr("problem5_extraction.app.MAX_UPLOAD_BYTES", 10)
    before_files = _saved_files()
    r = client.post("/extract/upload",
                    files={"file": ("big.txt", b"x" * 20, "text/plain")})
    assert r.status_code == 413, r.text
    assert "10 MB" in r.json()["detail"]
    assert _saved_files() == before_files


def test_upload_collision_generates_new_number(monkeypatch):
    """If <random>_<name> already exists, a new random number is drawn
    instead of overwriting. The first draw is forced to collide with a
    pre-created file; the second draw must be used, and the old file
    must be left untouched."""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    colliding = UPLOADS_DIR / "12345678_invoice-001-clean.txt"
    colliding.write_bytes(b"old file, must not be overwritten")
    draws = iter([2_345_678, 77_654_321])  # +10_000_000 -> 12345678, then 87654321
    monkeypatch.setattr("problem5_extraction.app.secrets.randbelow",
                        lambda n: next(draws))
    try:
        content = (SAMPLES_5 / "invoice-001-clean.txt").read_bytes()
        r = client.post("/extract/upload",
                        files={"file": ("invoice-001-clean.txt", content, "text/plain")})
        assert r.status_code == 200, r.text
        saved_name = r.json()["saved_as"]
        assert saved_name == "87654321_invoice-001-clean.txt", saved_name
        assert colliding.read_bytes() == b"old file, must not be overwritten"
        assert (UPLOADS_DIR / saved_name).read_bytes() == content
    finally:
        colliding.unlink(missing_ok=True)


# --- Arabic invoice (2026-11-30) ---------------------------------------
# The rule-based fallback is English-only regex, so it cannot extract
# an Arabic invoice at all (every field null). The LLM path reads
# Arabic. Both facts are pinned here: the fallback limitation is a
# test, not just a doc note, and the LLM test only runs with a key.
ARABIC_INVOICE = SAMPLES_5 / "invoice-arabic-001.txt"


def test_arabic_invoice_fallback_cannot_extract():
    """Without an LLM key the rule-based fallback returns every field
    null for an Arabic invoice — documented limitation, not a crash
    and not invented values."""
    invoice, mode = extract(ARABIC_INVOICE.read_text(encoding="utf-8"))
    assert "rule-based-fallback" in mode, mode
    assert invoice.invoice_number is None
    assert invoice.invoice_date is None
    assert invoice.seller_name is None
    assert invoice.buyer_name is None
    assert invoice.total_amount is None
    assert invoice.currency is None
    assert invoice.line_items == []


@pytest.mark.skipif(not llm.available(),
                    reason="needs LLM_API_KEY (Gemini); fallback cannot read Arabic")
def test_arabic_invoice_llm():
    """With the real LLM, the Arabic invoice extracts fully:
    INV-2026-101, 2026-11-20, النيل seller, القاهرة buyer,
    total 1750.00 EGP, 2 line items. 1 LLM call."""
    invoice, mode = extract(ARABIC_INVOICE.read_text(encoding="utf-8"))
    assert mode.startswith("llm"), mode
    assert invoice.invoice_number == "INV-2026-101", invoice
    assert invoice.invoice_date == "2026-11-20", invoice
    assert invoice.seller_name is not None and "النيل" in invoice.seller_name, invoice
    assert invoice.buyer_name is not None and "القاهرة" in invoice.buyer_name, invoice
    assert invoice.total_amount == 1750.00, invoice
    assert invoice.currency == "EGP", invoice
    assert len(invoice.line_items) == 2, invoice
