# Aspirant League — Generative AI Intern Assessment

I built Problems 1 (RAG / Document QA) and 5 (Document Extraction) for this
assessment, plus the mandatory "Think Like a GenAI Engineer" challenge
(`think-like-a-genai-engineer/think-like-a-genai-engineer.md`).

Each task stands alone: open its folder and it runs by itself — its own
code, its own copy of the utilities it needs, its own sample data,
evaluation and tests. No problem imports the other, and there is no shared
package. The root `main.py` only mounts both routers together for a single
demo server.

Requires **Python 3.10+**. The project runs on Windows, Linux, and macOS.

## Repo layout

```
problem1_rag/            # standalone RAG / Document QA
  app.py, retrieval.py, prompts.py
  chunking.py, embeddings.py, llm.py, pdf_loader.py, logging_config.py
  sample_docs/ (5: 4 English + 1 Arabic), evaluation.md, tests/test_problem1.py
  run.py, requirements.txt, README.md
problem5_extraction/     # standalone Document Extraction
  app.py, extraction.py, schemas.py
  llm.py, pdf_loader.py, logging_config.py
  sample_docs/ (11 invoices: 10 English + 1 Arabic), evaluation.md, tests/test_problem5.py
  run.py, requirements.txt, README.md
think-like-a-genai-engineer/   # mandatory challenge document + README
docs/                    # architecture.md, decisions.md, demo-script.md
tools/                   # run_evaluations.py, run_llm_evaluations.py
main.py                  # thin launcher mounting both routers (demo only)
requirements.txt         # also copied into each problem folder
.env.example             # copy to .env and fill in your Gemini key
uploads/                 # ONE shared uploads folder for both problems
                         # (created on first upload; local-only, gitignored)
```

## Setup

Run this once, from the repo root (to run both problems together) or from
inside `problem1_rag/` / `problem5_extraction/` (to run one problem alone):

```bash
python -m venv .venv
```

Activate it:

| OS | Command |
|---|---|
| Windows (PowerShell) | `.venv\Scripts\Activate.ps1` |
| Windows (CMD) | `.venv\Scripts\activate.bat` |
| Linux / macOS | `source .venv/bin/activate` |

Install dependencies:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On Linux/macOS, use `python3` instead of `python` if `python` isn't available.

## Running

**One problem at a time:**
```bash
cd problem1_rag        # or: cd problem5_extraction
python run.py
```
Serves that problem only, at `http://127.0.0.1:8000`.

**Both problems together (from the repo root):**
```bash
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```
Docs: `http://127.0.0.1:8000/docs`

## Configuring the LLM key (optional, but recommended)

Without a key, both problems still run end-to-end in **labelled fallback
mode**: Problem 1 returns an extractive answer (top retrieved chunk +
citation), Problem 5 uses rule-based extraction. Fallback answers are
always labelled with `"mode"`.

I configured the app for Gemini. Verified working model as of 2026-11-30:
**gemini-3.5-flash-lite** via
`https://generativelanguage.googleapis.com/v1beta/openai/`
(`gemini-2.5-flash` / `2.0-flash` return 404; `gemini-3.8-flash` timed out;
`gemini-3-flash-preview` worked first, then hit its 20/day free-tier
quota). The LLM client throttles to one call per 7s (see each problem's
`llm.py`) so the ~20-call evaluation burst doesn't hit a 429.

**Option A — `.env` file (recommended):**

```bash
cp .env.example .env
# Windows (PowerShell): Copy-Item .env.example .env
# Windows (CMD):        copy .env.example .env
```

Edit `.env` and replace the placeholder with your real key:

```
LLM_API_KEY=your_actual_gemini_key
LLM_MODEL=gemini-3.5-flash-lite
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
```

Then just run the app — no `export` needed. It loads `.env` at startup
(from the repo root or the problem folder). If `python-dotenv` isn't
installed, `.env` is ignored and the app falls back to real environment
variables, which always override `.env`. Never commit `.env` — it's
gitignored; only `.env.example` (with placeholders) is committed.

**Option B — environment variables (alternative, current terminal session only):**

| OS | Commands |
|---|---|
| Windows (PowerShell) | `$env:LLM_API_KEY="your_api_key"` · `$env:LLM_MODEL="gemini-3.5-flash-lite"` · `$env:LLM_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai/"` |
| Windows (CMD) | `set LLM_API_KEY=your_api_key` · `set LLM_MODEL=gemini-3.5-flash-lite` · `set LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/` |
| Linux / macOS | `export LLM_API_KEY="your_api_key"` · `export LLM_MODEL="gemini-3.5-flash-lite"` · `export LLM_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai/"` |

Replace `your_api_key` with your actual key.

## For the reviewer — how to run and test

Everything below takes about 5 minutes. No API key is needed for the
first checks; a key is only needed for the real-LLM answers.

1. Follow **Setup** above.
2. `cd problem1_rag` (or `problem5_extraction`) and run `python run.py`.
3. Open `http://127.0.0.1:8000/docs` — the interactive Swagger UI. Every
   endpoint below can be tried there ("Try it out"), or in Postman.

### Test Problem 1 (RAG)

1. `POST /qa/upload` — upload the 5 files in `problem1_rag/sample_docs/`
   (`leave-policy.txt`, `assessment-info.txt`, `product-manual.txt`,
   `hr-update.txt`, `arabic-leave-policy.txt`). Expect `200` and
   `chunks_indexed` greater than 0. Each file is also saved to disk in the
   one shared `uploads/` folder at the repo root as
   `<8-digit-random>_<original-name>` (e.g. `88259836_leave-policy.txt`) —
   the response lists the saved names in `saved_files`, and each document
   entry has a `saved_as` field. Only `.pdf` and `.txt` files up to 10 MB
   each are accepted (anything else: `400`; oversized: `413`). Saved files
   are re-indexed automatically on server restart, so they never need
   re-uploading — check what's indexed with `GET /qa/documents`.
2. `POST /qa/ask` with:
   ```json
   {"question": "What is the maximum annual leave that can be carried over?"}
   ```
   Expect a grounded answer with citations (the answer is 7 days; the rest
   is forfeited) and `"abstained": false`.
3. `POST /qa/ask` with an out-of-scope question:
   ```json
   {"question": "What is the weather in Cairo tomorrow?"}
   ```
   Expect the refusal `"I couldn't find this in the uploaded documents."`
   and `"abstained": true`.
4. Follow-up check — ask the carry-over question from step 2, then:
   ```json
   {"question": "And what about the second one?"}
   ```
   Expect an answer about what happens to the rest of the leave (the
   follow-up is rewritten from conversation history *before* retrieval).
5. Arabic check — the same flow works in Arabic (decision 10 in
   `docs/decisions.md`): `POST /qa/ask` with:
   ```json
   {"question": "كم عدد أيام الإجازة السنوية التي يحصل عليها الموظفون؟"}
   ```
   Expect a grounded answer with 25 days and `"abstained": false`
   (fallback: the Arabic chunk verbatim; LLM: a concise Arabic sentence
   with citation). Ask `{"question": "ما حالة الطقس في القاهرة غدا؟"}` and
   expect abstention. Ask the Arabic carry-over question, then
   `{"question": "وماذا عن الجزء الثاني؟"}` and expect the follow-up
   rewritten and answered. Retrieval tokenises Arabic, removes Arabic
   stopwords, and normalises Arabic spelling — see
   `problem1_rag/README.md` ("Arabic support") for the remaining
   limitation: exact-token matching, so attached prefixes and inflected
   forms only match when the same form is in the document.

### Test Problem 5 (Document Extraction)

1. `POST /extract/upload` — upload
   `problem5_extraction/sample_docs/invoice-001-clean.txt`. Expect
   structured JSON with `total_amount` **1750.00** and the
   seller/buyer/date fields filled in. The invoice is also saved to disk
   in the shared `uploads/` folder as `<8-digit-random>_invoice-001-clean.txt`
   (reported in `saved_as`). Same `.pdf`/`.txt`, 10 MB limits as Problem 1.
   Problem 5 is stateless per upload (no index to rebuild), but its files
   land in the same shared folder — and Problem 1 auto-loads everything in
   that folder on startup, invoices included.
2. Try `invoice-007-missing-total-currency.txt` — the missing
   `total_amount` must come back as `null` with a reason, never invented
   or computed from the line items.
3. Try `invoice-009-scanned.pdf` or `invoice-010-corrupted.pdf` — expect
   `400` (scanned/corrupted files are rejected).
4. Arabic invoice — upload
   `problem5_extraction/sample_docs/invoice-arabic-001.txt` **with a key
   set** (LLM mode): expect structured JSON with `invoice_number`
   **INV-2026-101**, `total_amount` **1750.00**, currency **EGP**, and 2
   line items. Without a key, the rule-based fallback is English-only and
   returns every field `null` — documented limitation, not a bug (see
   `problem5_extraction/README.md`).

### Run the tests and evaluations

From the repository root (no key needed for the first two):

```bash
python -m pytest -q                   # all tests
python tools/run_evaluations.py       # fallback evaluations, writes eval-results/*.json
python tools/run_llm_evaluations.py   # same, with the real Gemini LLM (needs a key)
```

### Testing with Postman

Start the server first (`python run.py` in a problem folder, or
`uvicorn main:app --reload` from the root — both serve on
`http://127.0.0.1:8000`).

| Request | Method + URL | Body | Expected response |
|---|---|---|---|
| Health check | `GET /health` | — | `{"status": "ok", "llm_available": true/false, ...}` |
| Upload documents (P1) | `POST /qa/upload` | `form-data`, key **must** be `files`, type `File`, select one or more files from `problem1_rag/sample_docs/` | `200`, `chunks_indexed` > 0, `saved_files` lists saved names (`<8-digit-random>_<name>`) |
| Ask a question (P1) | `POST /qa/ask` | `raw` + `JSON`: `{"question": "What is the maximum annual leave that can be carried over?"}` | `200`, grounded `answer` with citations, `"abstained": false` |
| Extract an invoice (P5) | `POST /extract/upload` | `form-data`, key **must** be `files`, type `File`, select `invoice-001-clean.txt` | `200`, structured JSON with `total_amount` 1750.00, `saved_as` with the saved filename |

To upload several files in one request, add one form-data row per file,
all with the same key `files`.

### Troubleshooting

- **422 `Field required` / `"loc": ["body", "files"]`** — the form-data
  key isn't `files`. Rename it to exactly `files` (type `File`). Postman
  sometimes numbers the first row `1` — that's the bug.
- **`"I couldn't find this in the uploaded documents."`** — the question
  isn't grounded in what you uploaded. This is the system working as
  designed: upload the sample docs first, then ask a specific question
  whose answer is actually written in them (e.g. the carry-over question
  above). Vague questions like "summarize file" have no grounded answer.
- **Uploaded files persist across restarts** — every accepted upload is
  stored in the shared `uploads/` folder at the repo root as
  `<8-digit-random>_<original-name>`, and the search index is rebuilt
  from it automatically on startup — no re-upload needed. Check what's
  indexed with `GET /qa/documents`. `uploads/` is gitignored and
  local-only (it may hold private documents, e.g. a CV), so it's never
  committed. To delete an uploaded file, delete it from `uploads/` and
  restart the server. Note: the shared folder holds both problems'
  files, so Problem 1 indexes everything in it on startup — including
  invoices uploaded for Problem 5. Only delete files you mean to remove
  from the index.
- **400 `Unsupported file type`** — only `.pdf` and `.txt` are accepted;
  anything else (`.exe`, `.jpg`, …) is rejected and never saved or
  indexed.
- **413 `File ... is too large`** — limit is 10 MB per file.
- **Arabic questions and documents are supported (Problem 1)** —
  retrieval tokenises Arabic letters/digits (U+0600–U+06FF), removes
  Arabic stopwords, and normalises Arabic spelling, so an Arabic question
  retrieves the Arabic document. Remaining limits, stated honestly:
  retrieval is exact-token bag-of-words, so attached prefixes
  (بـ/لـ/كـ/و) and inflected forms (أيام vs يوما) only match when the
  same form is in the document; and Arabic PDF extraction depends on the
  file's text layer — a PDF without a proper ToUnicode map can extract
  with reversed word order, which retrieval can't fix. For Problem 5,
  only the LLM path reads Arabic invoices; the rule-based fallback is
  English-only and returns all-`null` for Arabic. See decision 10 in
  `docs/decisions.md` and the "Arabic support" sections in each
  problem's README and `evaluation.md`.
- **`llm_available: false` on `/health`** — no key was found. Check that
  `.env` exists next to the server (repo root or problem folder), that
  `LLM_API_KEY` is filled in with a real key (the placeholder
  `your_gemini_api_key_here` doesn't count), and that you restarted the
  server after editing `.env`.

## Endpoints

| Endpoint | What it does |
|---|---|
| `POST /qa/upload` | Upload PDF/TXT documents, build the index (Problem 1) |
| `POST /qa/ask` | Ask a question; grounded answer + citations, or abstention |
| `GET /qa/documents` | List what is currently indexed (doc_id + chunk count) |
| `POST /extract/upload` | Upload a PDF/TXT invoice, get structured JSON (Problem 5) |
| `GET /health` | Health check |

## Evaluation

I ran both golden sets (fallback and LLM mode — see each problem's
`evaluation.md` for the full report and how to re-run with a key; the
commands are under "Run the tests and evaluations" above).

- **Problem 1** — 10-query golden set over 4 English sample docs + 1
  Arabic doc (`problem1_rag/evaluation.md`): fallback recall@5 100%,
  abstention 1/2; LLM (Gemini gemini-3.5-flash-lite, 2026-11-30, after
  the Q4 fix) faithfulness 10/10, citation precision 9/9, functional
  abstention 2/2 — follow-up, paraphrase, conflict, and refusal all
  correct. Arabic (2026-11-30): fallback factual 0.503 / carry-over
  0.406 / follow-up 0.329 / out-of-scope abstained 0.000; LLM factual
  correct with citation. English scores are byte-identical after the
  Arabic change.
- **Problem 5** — 10 English sample invoices + 1 Arabic invoice
  (`problem5_extraction/evaluation.md`): fallback 85.4% of scalar fields
  correct, line items 0/8 without an LLM; LLM 48/48 scalar fields =
  100%, line items 13/13 correct; Arabic invoice: LLM 6/6 + 2/2 line
  items, fallback all-`null` (English-only regex).

## AI tool disclosure

As required by the assessment's submission requirements, I want to be
clear about how I used AI tools on this submission. I used an AI coding
assistant as a helper: it helped me scaffold the initial repo layout,
the shared pipeline code, the evaluation harness
(`tools/run_evaluations.py`), the sample documents, and the first drafts
of the documentation and the mandatory "Think Like a GenAI Engineer"
document. I reviewed and edited all of it myself, ran the code and the
evaluations myself, and rewrote the documentation in my own words.

All evaluation numbers in `problem1_rag/evaluation.md` and
`problem5_extraction/evaluation.md` come from real runs of the code —
fallback mode first (no LLM key), then real-LLM re-runs on 2026-11-30
with Gemini (`gemini-3-flash-preview` first, then `gemini-3.5-flash-lite`
after the preview model's 20/day free-tier quota was exhausted and the
Q4 follow-up fix landed) — including the failures I found along the way:
Q7 abstention miss and Q4 follow-up in fallback; Q4 follow-up still
failing in the first LLM run; Q5 paraphrase refusal and the computed-007
total in the first lite run. Nothing was hand-written to look good.

On 2026-11-30 I reorganised the repo into standalone per-problem folders
(decision 7 in `docs/decisions.md`); the utility code is now duplicated
per problem, and the evaluation numbers were not changed by the move.

I recorded the demo video in my own voice.