# Decision log

1. **Hashed bag-of-words embeddings (local baseline) over a hosted vector DB.**
   Reason: zero setup for the evaluator, deterministic local demo, fast.
   Trade-off: weaker paraphrase retrieval than a real embedding model.
   Mitigation: `EMBEDDING_PROVIDER=openai` swaps in a real model without
   changing the retrieval code.
2. **Hybrid retrieval (embeddings + keyword) + rerank + threshold, over pure dense retrieval.**
   Reason: invoices and policies contain exact numbers and names that
   embeddings miss; the threshold is what makes abstention possible.
   Cost: extra latency and code.
3. **One shared FastAPI app for Problems 1 + 5, over two separate apps.**
   Reason: shared ingestion/LLM/validation code, one README, one demo.
   Trade-off: the two problems are coupled in one repo; mitigated by keeping
   each problem in its own package with its own router.
   (Revised by decision 7, 2026-11-30: the problems are now fully
   standalone packages; the shared app survives only as the thin root
   launcher in `main.py`.)
4. **Temperature 0 + Pydantic validation + one repair retry, over prompt-only formatting.**
   Reason: format must hold in code, not by asking nicely (see the
   Think Like a GenAI Engineer draft, section 5).
5. **Invoices as the Problem 5 document type, over resumes or certificates.**
   Reason: fixed, small schema; layout variation is easy to generate;
   missing fields are unambiguous to judge.
6. **Follow-up rewriting before retrieval, over passing history only to the LLM prompt (2026-11-30).**
   Reason: a follow-up with no topic words ("And what about the second
   one?") scored 0.0 at the retrieval gate, so the LLM never saw it —
   the golden set's only LLM failure. Rewriting from the previous Q/A
   before retrieval fixes the gate and the generation in one step.
   Detection requires no topic tokens, so standalone questions are
   never rewritten. Trade-off: one extra LLM call per follow-up (or a
   deterministic prepend without a key). Also added: a 7 s minimum
   interval between LLM calls, after Gemini's free tier 429'd the
   ~20-call evaluation burst, and a "do not compute a total" rule in
   the extraction prompt after the lite model invented 007's total
   from its line items.
7. **Standalone folders per task, with duplicated utilities, over one
   shared `src/` package (2026-11-30).**
   Reason: each task must open and run alone — the shared layout felt
   unorganised and made the problems depend on each other. Each
   problem folder now holds its own app, its own copy of every utility
   it needs, its sample data, its evaluation and its tests; no file
   imports from the other problem. Trade-off: the utility code
   (`llm`, `pdf_loader`, `logging_config`, plus `chunking` /
   `embeddings` in Problem 1) is duplicated, so a fix must be applied
   in both copies. Mitigated by keeping the copies identical and
   noting it here. The root `main.py` stays only as a thin launcher
   mounting both routers for one demo server.
8. **Uploaded files are saved to disk in `uploads/`, with a random
   number in the filename, over memory-only uploads (2026-11-30).**
   Reason: memory-only uploads vanished on every server restart, so a
   reviewer had to re-upload everything after each restart. Each
   accepted file is now saved as `<8-digit-random>_<original-name>`
   (`secrets.randbelow`, 10000000–99999999) in the shared `uploads/`
   folder at the repo root (centralised by decision 9 — originally one
   folder per problem); the merged name is checked against the disk
   and a new number is drawn on collision (up to 10 attempts, then
   HTTP 500), and files are opened with `"xb"` so an existing file
   can never be overwritten. Checks run in order — type (`.pdf`/`.txt`
   only, from the filename, before any bytes are read) → size (10 MB
   per file, bounded 1 MB streaming read, HTTP 413) → content
   validation (empty/corrupted/no-text) → save → index/extract — so a
   rejected file is never saved or indexed, and one rejected file in
   a multi-file request rejects the whole request (nothing saved or
   indexed). The saved name is returned (`saved_as` / `saved_files`).
   Trade-off: `uploads/` may hold private documents (e.g. a CV), so
   it is gitignored (single root entry) and is never committed.
   (Amended by decision 9, 2026-11-30: the "must re-upload after a
   restart" limitation below no longer holds — the saved files are
   now re-indexed automatically on startup.)
9. **One shared `uploads/` folder at the repo root, with startup
   auto-load for Problem 1, over one uploads/ folder per problem
   (2026-11-30).**
   Reason: Mahmoud asked why a file that is already in `uploads/`
   still has to be re-uploaded after a restart, and wanted one
   central folder for all tasks instead of one per problem. Both
   problems now save into the same root `uploads/` folder (the
   random-number naming and uniqueness check now run against that
   shared folder), and Problem 1 re-indexes it on server startup via
   `load_saved_uploads()` — called only from the FastAPI lifespan
   handler (plus `__main__` in `run.py`), never on import, so the
   evaluation harness, which creates `TestClient(app)` without a
   lifespan context, is unchanged with an empty `uploads/` folder.
   The loader is idempotent (it clears the store and history, then
   reloads in sorted filename order), loads only `.pdf`/`.txt`, and
   skips corrupted/empty/no-text files with a log line instead of
   crashing startup. A new `GET /qa/documents` endpoint lists what
   is indexed. Problem 5 stays stateless per upload (no index), but
   its files land in the same shared folder.
   Trade-off, stated clearly: one shared folder means a Problem 5
   invoice sits next to Problem 1 documents, and Problem 1 indexes
   ALL of it on startup — an invoice left in `uploads/` becomes
   searchable by Problem 1. To remove a file from the index, delete
   it from `uploads/` and restart. The per-problem `uploads/` folders
   and their `.gitignore` entries were removed; only the root
   `uploads/` entry remains.
10. **Arabic support in Problem 1 retrieval + Problem 5 LLM path
    (2026-11-30).**
    Reason: Mahmoud asked for Arabic — retrieval tokenised
    `[a-z0-9]` only, so Arabic words were dropped and every Arabic
    question scored ~0 and abstained, while the LLM itself
    understands Arabic. Fix, all in Problem 1's standalone folder:
    the token regex in `embeddings.py` now covers Arabic
    letters/digits (U+0600–U+06FF block, minus Arabic punctuation
    such as ؟ ، ؛ — including the whole block would glue ؟ to the
    previous word, found by testing), a set of Arabic stopwords was
    added, and tokens are normalised (alef variants → ا, ة → ه,
    ى → ي, diacritics/tatweel stripped, Arabic-Indic digits ٢٥ →
    25). `retrieval.py` and the follow-up detection in `app.py`
    share the new `tokenize()` helper so queries are tokenised
    exactly like indexed chunks; follow-up reference words now
    include الثاني / الأول / الجزء / الآخر, and a leading attached
    و ("وماذا عن الجزء الثاني؟") is recognised. `chunking.py`
    also splits sentences on ؟. `pdf_loader.py` needed no change
    (UTF-8 TXT; pypdf returns text as-is) — a real Arabic PDF
    (LibreOffice + Noto Sans Arabic) extracts cleanly with pypdf,
    correct word order, but that depends on the PDF's text
    layer/ToUnicode map; no reshaping is done here. Problem 5 needed
    no code change: its extraction prompt is language-agnostic, so
    the LLM reads an Arabic invoice; only a sample invoice
    (`invoice-arabic-001.txt`) and tests were added. The rule-based
    fallback stays English-only by design — it returns all-`null`
    for Arabic, never an invented value (pinned by a test).
    Trade-off, stated honestly: retrieval is still exact-token
    bag-of-words, so Arabic morphology (attached بـ/لـ/كـ/و prefixes,
    أيام vs يوما, الحد vs بحد) only matches when the same form is in
    the document; the Arabic sample doc is phrased to share the
    question vocabulary. A real embedding model would help more in
    Arabic than in English. Verified 2026-11-30: English golden-set
    best scores byte-identical after the change (Q1 0.572 … Q10
    0.082) and all 10 English P5 fallback rows unchanged;
    `pytest -q`: 28 passed + 1 skipped (was 23).

## Limitations

- A similarity threshold is a heuristic: set too high it abstains on good
  questions, too low it answers from weak evidence. Tune it on the golden set.
- Citation checking proves an answer is supported by a chunk, not that the
  chunk itself is true.
- Scanned/image PDFs are rejected; OCR is out of scope.
- Arabic retrieval is exact-token matching (see decision 10): attached
  prefixes and inflected word forms only match when the same form is in
  the document, and Arabic PDF extraction depends on the file's text
  layer — a PDF without a proper ToUnicode map can come out with
  reversed word order, which retrieval cannot fix.
