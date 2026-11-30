"""Problem 1 tests — run from inside problem1_rag/ or from the repo root:
pytest -q (no LLM key needed; fallback paths)."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from problem1_rag.app import UPLOADS_DIR, router as qa_router, store
from problem1_rag.chunking import chunk_text
from problem1_rag.embeddings import tokenize
from problem1_rag.pdf_loader import DocumentLoadError, extract_text

app = FastAPI()
app.include_router(qa_router)
client = TestClient(app)
SAMPLES_1 = Path(__file__).resolve().parents[1] / "sample_docs"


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


def test_chunking_keeps_sentences():
    chunks = chunk_text("Hello world. " * 200, doc_id="d")
    assert chunks and all(c.text for c in chunks)


def test_empty_file_rejected():
    try:
        extract_text("empty.txt", b"")
    except DocumentLoadError:
        return
    raise AssertionError("empty file should be rejected")


def test_qa_factual_and_abstention():
    files = [("files", (p.name, p.read_bytes(), "text/plain"))
             for p in sorted(SAMPLES_1.glob("*.txt"))]
    r = client.post("/qa/upload", files=files)
    assert r.status_code == 200, r.text
    assert r.json()["chunks_indexed"] > 0

    r = client.post("/qa/ask", json={"question": "How many days of annual leave do employees get?"})
    assert r.status_code == 200, r.text
    assert not r.json()["abstained"]
    assert "21" in r.json()["answer"] or r.json()["citations"]

    r = client.post("/qa/ask", json={"question": "What is the weather in Cairo tomorrow?"})
    assert r.status_code == 200, r.text
    assert r.json()["abstained"], "out-of-scope question must abstain, not hallucinate"


def test_qa_follow_up_rewrite():
    """Q4 regression test: a follow-up with no content tokens of its own
    ("And what about the second one?") must be rewritten from history
    before retrieval, not abstain with best score 0.0."""
    files = [("files", (p.name, p.read_bytes(), "text/plain"))
             for p in sorted(SAMPLES_1.glob("*.txt"))]
    r = client.post("/qa/upload", files=files)
    assert r.status_code == 200, r.text

    r = client.post("/qa/ask", json={"question": "What is the maximum annual leave that can be carried over, and what happens to the rest?"})
    assert r.status_code == 200, r.text
    assert not r.json()["abstained"]

    r = client.post("/qa/ask", json={"question": "And what about the second one?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert not body["abstained"], f"follow-up must not abstain: {body}"
    assert body.get("rewritten_question"), "rewritten question must be reported"
    assert body["best_score"] > 0.12
    # The "second one" is what happens to the rest: it is forfeited.
    assert "forfeit" in body["answer"].lower(), body["answer"]


def test_qa_follow_up_detection_does_not_rewrite_standalone():
    """Standalone unanswerable / out-of-scope questions must NOT be
    rewritten from history, even right after a real question."""
    files = [("files", (p.name, p.read_bytes(), "text/plain"))
             for p in sorted(SAMPLES_1.glob("*.txt"))]
    r = client.post("/qa/upload", files=files)
    assert r.status_code == 200, r.text

    r = client.post("/qa/ask", json={"question": "How many days of annual leave do employees get?"})
    assert r.status_code == 200, r.text

    r = client.post("/qa/ask", json={"question": "What is the weather in Cairo tomorrow?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["abstained"], "out-of-scope question must still abstain"
    assert body.get("rewritten_question") is None

    # Q8 has real topic tokens ("sick", "leave", "days") even though it
    # contains the word "there": it must not be rewritten from history.
    r = client.post("/qa/ask", json={"question": "How many days of sick leave are there?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert not body["abstained"]
    assert body.get("rewritten_question") is None
    assert "10" in body["answer"]


def test_upload_saves_file_with_random_prefix():
    """A valid upload is saved to uploads/ as <8-digit-random>_<name>,
    with the same bytes, and the response reports the saved name."""
    content = b"Annual leave is 21 days per year."
    r = client.post("/qa/upload",
                    files=[("files", ("leave-note.txt", content, "text/plain"))])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["saved_files"], body
    saved_name = body["saved_files"][0]
    assert re.fullmatch(r"\d{8}_leave-note\.txt", saved_name), saved_name
    assert body["documents"][0]["saved_as"] == saved_name
    saved_path = UPLOADS_DIR / saved_name
    assert saved_path.is_file()
    assert saved_path.read_bytes() == content


def test_upload_same_filename_twice_gets_different_names():
    """Re-uploading the same original filename must never overwrite:
    the two saved files get different random numbers."""
    content = b"Annual leave is 21 days per year."
    names = []
    for _ in range(2):
        r = client.post("/qa/upload",
                        files=[("files", ("leave-note.txt", content, "text/plain"))])
        assert r.status_code == 200, r.text
        names.append(r.json()["saved_files"][0])
    assert names[0] != names[1], names
    assert (UPLOADS_DIR / names[0]).is_file()
    assert (UPLOADS_DIR / names[1]).is_file()


def test_upload_rejects_unsupported_type_and_saves_nothing():
    """A .exe (or .jpg) upload is rejected 400 and nothing is saved
    or indexed."""
    before_files = _saved_files()
    before_chunks = len(store)
    r = client.post("/qa/upload",
                    files=[("files", ("evil.exe", b"MZ" + b"\x00" * 10,
                                      "application/octet-stream"))])
    assert r.status_code == 400, r.text
    assert "only .pdf and .txt" in r.json()["detail"]
    assert _saved_files() == before_files
    assert len(store) == before_chunks

    r = client.post("/qa/upload",
                    files=[("files", ("photo.jpg", b"\xff\xd8\xff" + b"\x00" * 10,
                                      "image/jpeg"))])
    assert r.status_code == 400, r.text
    assert _saved_files() == before_files


def test_upload_rejects_oversized_file(monkeypatch):
    """An oversized file is rejected 413 and nothing is saved. The
    size limit is overridden in the test — no real 10 MB file is made."""
    monkeypatch.setattr("problem1_rag.app.MAX_UPLOAD_BYTES", 10)
    before_files = _saved_files()
    r = client.post("/qa/upload",
                    files=[("files", ("big.txt", b"x" * 20, "text/plain"))])
    assert r.status_code == 413, r.text
    assert "10 MB" in r.json()["detail"]
    assert _saved_files() == before_files


def test_upload_rejected_file_in_multi_upload_saves_nothing():
    """Atomic per request: if one file in a multi-file upload is
    rejected, the whole request fails and no file is saved or indexed."""
    before_files = _saved_files()
    before_chunks = len(store)
    r = client.post("/qa/upload", files=[
        ("files", ("good.txt", b"Annual leave is 21 days per year.", "text/plain")),
        ("files", ("evil.exe", b"MZ" + b"\x00" * 10, "application/octet-stream")),
    ])
    assert r.status_code == 400, r.text
    assert _saved_files() == before_files
    assert len(store) == before_chunks
    assert not any(p.name.endswith("good.txt") for p in _saved_files())


def test_upload_collision_generates_new_number(monkeypatch):
    """If <random>_<name> already exists, a new random number is drawn
    instead of overwriting. The first draw is forced to collide with a
    pre-created file; the second draw must be used, and the old file
    must be left untouched."""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    colliding = UPLOADS_DIR / "12345678_leave-note.txt"
    colliding.write_bytes(b"old file, must not be overwritten")
    draws = iter([2_345_678, 77_654_321])  # +10_000_000 -> 12345678, then 87654321
    monkeypatch.setattr("problem1_rag.app.secrets.randbelow",
                        lambda n: next(draws))
    try:
        r = client.post("/qa/upload",
                        files=[("files", ("leave-note.txt",
                                          b"Annual leave is 21 days per year.",
                                          "text/plain"))])
        assert r.status_code == 200, r.text
        saved_name = r.json()["saved_files"][0]
        assert saved_name == "87654321_leave-note.txt", saved_name
        assert colliding.read_bytes() == b"old file, must not be overwritten"
        assert (UPLOADS_DIR / saved_name).read_bytes() == \
            b"Annual leave is 21 days per year."
    finally:
        colliding.unlink(missing_ok=True)


def test_load_saved_uploads_indexes_files_and_is_idempotent(monkeypatch, tmp_path):
    """Startup auto-load: files placed in the shared uploads/ folder
    are indexed and answerable without calling /qa/upload, and
    calling it twice does not double-index."""
    from problem1_rag.app import load_saved_uploads
    monkeypatch.setattr("problem1_rag.app.UPLOADS_DIR", tmp_path)
    (tmp_path / "11111111_leave-note.txt").write_text(
        "Annual leave is 21 days per year. The maximum annual leave "
        "that can be carried over is 7 days; the rest is forfeited.")
    (tmp_path / "22222222_policy.txt").write_text(
        "Employees must request leave 5 working days in advance.")
    result = load_saved_uploads()
    assert result["files_loaded"] == 2, result
    assert result["files_skipped"] == []
    assert result["chunks_indexed"] > 0
    first_total = len(store)

    r = client.post("/qa/ask", json={
        "question": "How many days of annual leave do employees get?"})
    assert r.status_code == 200, r.text
    assert not r.json()["abstained"]
    assert "21" in r.json()["answer"]

    # Second call: same files, same index size — never double-indexed.
    result2 = load_saved_uploads()
    assert result2["files_loaded"] == 2, result2
    assert len(store) == first_total


def test_load_saved_uploads_skips_bad_files_without_crashing(monkeypatch, tmp_path):
    """A corrupted PDF, an empty file and an unsupported type in
    uploads/ are skipped with reasons — startup never crashes
    because of one bad file."""
    from problem1_rag.app import load_saved_uploads
    monkeypatch.setattr("problem1_rag.app.UPLOADS_DIR", tmp_path)
    (tmp_path / "11111111_good.txt").write_text(
        "Annual leave is 21 days per year.")
    (tmp_path / "22222222_bad.pdf").write_bytes(b"not a pdf at all")
    (tmp_path / "33333333_empty.txt").write_bytes(b"")
    (tmp_path / "44444444_photo.jpg").write_bytes(b"\xff\xd8\xff" + b"\x00" * 10)
    result = load_saved_uploads()
    assert result["files_loaded"] == 1, result
    skipped = {s["filename"] for s in result["files_skipped"]}
    assert skipped == {"22222222_bad.pdf", "33333333_empty.txt",
                       "44444444_photo.jpg"}, result
    assert result["chunks_indexed"] > 0

    r = client.post("/qa/ask", json={
        "question": "How many days of annual leave do employees get?"})
    assert r.status_code == 200, r.text
    assert not r.json()["abstained"]


def test_qa_documents_lists_indexed_documents():
    """GET /qa/documents shows what is currently indexed (doc_id +
    chunk count), including files auto-loaded on startup."""
    files = [("files", (p.name, p.read_bytes(), "text/plain"))
             for p in sorted(SAMPLES_1.glob("*.txt"))]
    r = client.post("/qa/upload", files=files)
    assert r.status_code == 200, r.text

    r = client.get("/qa/documents")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total_documents"] >= 4
    assert body["total_chunks"] > 0
    by_doc = {d["doc_id"]: d["chunks"] for d in body["documents"]}
    assert "leave-policy.txt" in by_doc
    assert by_doc["leave-policy.txt"] > 0


def test_uploads_shared_across_problems(monkeypatch, tmp_path):
    """Both problems save into the SAME shared uploads/ folder at the
    repo root: the same original filename uploaded via Problem 1 and
    via Problem 5 gets two different random numbers, and both files
    exist in the shared folder."""
    monkeypatch.setattr("problem1_rag.app.UPLOADS_DIR", tmp_path)
    monkeypatch.setattr("problem5_extraction.app.UPLOADS_DIR", tmp_path)
    from fastapi import FastAPI as _FastAPI
    from problem5_extraction.app import router as _p5_router
    p5_app = _FastAPI()
    p5_app.include_router(_p5_router)
    p5_client = TestClient(p5_app)

    content = b"Annual leave is 21 days per year."
    r1 = client.post("/qa/upload",
                     files=[("files", ("shared-name.txt", content, "text/plain"))])
    assert r1.status_code == 200, r1.text
    name1 = r1.json()["saved_files"][0]
    r5 = p5_client.post("/extract/upload",
                        files={"file": ("shared-name.txt", content, "text/plain")})
    assert r5.status_code == 200, r5.text
    name5 = r5.json()["saved_as"]
    assert re.fullmatch(r"\d{8}_shared-name\.txt", name1), name1
    assert re.fullmatch(r"\d{8}_shared-name\.txt", name5), name5
    assert name1 != name5, (name1, name5)
    assert (tmp_path / name1).is_file()
    assert (tmp_path / name5).is_file()


# --- Arabic support (2026-11-30) ---------------------------------------
# Retrieval tokenises Arabic (U+0600–U+06FF letters/digits), removes
# Arabic stopwords and normalises alef/teh-marbuta/diacritics, so an
# Arabic question retrieves the Arabic document instead of scoring ~0.
ARABIC_SAMPLE = SAMPLES_1 / "arabic-leave-policy.txt"
ENGLISH_SAMPLES = [p for p in sorted(SAMPLES_1.glob("*.txt"))
                   if p.name != "arabic-leave-policy.txt"]


def test_arabic_tokenization():
    """Arabic words survive tokenisation, Arabic stopwords are
    removed, Arabic-Indic digits normalise to Western digits, and
    English tokenisation is byte-for-byte unchanged."""
    tokens = tokenize("كم عدد أيام الإجازة السنوية التي يحصل عليها الموظفون؟")
    assert "الاجازه" in tokens and "السنويه" in tokens
    assert "ايام" in tokens
    for stop in ("كم", "التي"):
        assert stop not in tokens, tokens
    # ؟ must not glue itself to the previous word.
    assert "الموظفون" in tokens
    assert not any("؟" in t for t in tokens)
    # Arabic-Indic digits: ٢٥ -> 25, so a question written with
    # Eastern digits matches a document written with Western ones.
    assert tokenize("٢٥ يوما") == ["25", "يوما"]
    # Alef / teh-marbuta normalisation: الإجازة and الاجازه match.
    assert tokenize("الإجازة") == tokenize("الاجازه")
    # English behaviour unchanged.
    assert tokenize("How many days of annual leave do employees get?") == \
        ["many", "days", "annual", "leave", "employees", "get"]


def test_arabic_qa_factual_and_abstention():
    """Arabic factual question -> correct extractive answer (25 days);
    Arabic out-of-scope question -> abstention, not hallucination."""
    r = client.post("/qa/upload", files=[
        ("files", (ARABIC_SAMPLE.name, ARABIC_SAMPLE.read_bytes(), "text/plain"))])
    assert r.status_code == 200, r.text
    assert r.json()["chunks_indexed"] > 0

    r = client.post("/qa/ask", json={
        "question": "كم عدد أيام الإجازة السنوية التي يحصل عليها الموظفون؟"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert not body["abstained"], body
    assert "25" in body["answer"], body["answer"]
    assert body["best_score"] > 0.12

    r = client.post("/qa/ask", json={"question": "ما حالة الطقس في القاهرة غدا؟"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["abstained"], "Arabic out-of-scope question must abstain"
    assert body["citations"] == []


def test_arabic_follow_up():
    """Arabic follow-up with no topic tokens of its own — written
    with the attached conjunction و ("وماذا عن الجزء الثاني؟") — must
    be rewritten from history before retrieval, not abstain at 0.0.
    The "second part" of the carry-over question is what happens to
    the rest: it is forfeited (تفقد)."""
    r = client.post("/qa/upload", files=[
        ("files", (ARABIC_SAMPLE.name, ARABIC_SAMPLE.read_bytes(), "text/plain"))])
    assert r.status_code == 200, r.text

    r = client.post("/qa/ask", json={
        "question": "ما الحد الأقصى للإجازة السنوية التي يمكن ترحيلها، وماذا يحدث للباقي؟"})
    assert r.status_code == 200, r.text
    assert not r.json()["abstained"]
    assert "5" in r.json()["answer"]

    r = client.post("/qa/ask", json={"question": "وماذا عن الجزء الثاني؟"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert not body["abstained"], f"Arabic follow-up must not abstain: {body}"
    assert body.get("rewritten_question"), "rewritten question must be reported"
    assert body["best_score"] > 0.12
    assert "تفقد" in body["answer"], body["answer"]


def test_english_golden_behaviour_unchanged():
    """English golden-set behaviour is unchanged by the Arabic work:
    the same 4 English sample docs answer Q1 (21 days), Q3 (7 days
    carried over, rest forfeited) and abstain on Q10 (weather)."""
    files = [("files", (p.name, p.read_bytes(), "text/plain"))
             for p in ENGLISH_SAMPLES]
    assert len(files) == 4
    r = client.post("/qa/upload", files=files)
    assert r.status_code == 200, r.text

    r = client.post("/qa/ask", json={
        "question": "How many days of annual leave do employees get?"})
    assert r.status_code == 200, r.text
    assert not r.json()["abstained"]
    assert "21" in r.json()["answer"]

    r = client.post("/qa/ask", json={
        "question": "What is the maximum annual leave that can be carried over, and what happens to the rest?"})
    assert r.status_code == 200, r.text
    assert not r.json()["abstained"]
    assert "7" in r.json()["answer"]
    assert "forfeit" in r.json()["answer"].lower()

    r = client.post("/qa/ask", json={"question": "What is the weather in Cairo tomorrow?"})
    assert r.status_code == 200, r.text
    assert r.json()["abstained"]
