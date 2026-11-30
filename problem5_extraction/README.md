# Problem 5 — Intelligent Document Understanding and Structured Data Extraction

I built this problem to be self-contained: everything it needs lives in this
folder. It does not import Problem 1 or any shared package.

## What it does

Upload a PDF/TXT invoice, get structured JSON validated against a Pydantic
schema. Missing fields come back as `null` + reason — never invented.
Scanned/image PDFs and corrupted files are rejected with HTTP `400`.

An Arabic invoice (`sample_docs/invoice-arabic-001.txt`) extracts fully with
the real LLM; the rule-based fallback is English-only and returns every
field `null` for it — see "Arabic support" below.

## Run it alone

### Setup

```bash
cd problem5_extraction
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

### Run

```bash
python run.py
```

Serves this problem alone at `http://127.0.0.1:8000` (docs at
`/docs`). To run both problems together instead, see the repo root
`README.md`.

### Configuring the LLM key (optional)

Without a key, this problem still runs end-to-end in labelled fallback
mode (rule-based extraction). Verified working model with Gemini
(2026-11-30): `gemini-3.5-flash-lite`.

**Option A — `.env` file (recommended):** copy `.env.example` to `.env`
in this folder (or the repo root) and put your real key in it — the app
loads `.env` on startup.

**Option B — environment variables:**

| OS | Commands |
|---|---|
| Windows (PowerShell) | `$env:LLM_API_KEY="<your key>"` · `$env:LLM_MODEL="gemini-3.5-flash-lite"` · `$env:LLM_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai/"` |
| Windows (CMD) | `set LLM_API_KEY=<your key>` · `set LLM_MODEL=gemini-3.5-flash-lite` · `set LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/` |
| Linux / macOS | `export LLM_API_KEY=<your key>` · `export LLM_MODEL=gemini-3.5-flash-lite` · `export LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/` |

## Endpoints

| Endpoint | What it does |
|---|---|
| `POST /extract/upload` | Upload a PDF/TXT invoice, get structured JSON — the file is saved to the shared `uploads/` folder at the repo root as `<8-digit-random>_<original-name>` (response: `saved_as`) |
| `GET /health` | Health check |

**Upload limits:** only `.pdf` and `.txt` files, max 10 MB per file
(anything else: HTTP `400`; oversized: HTTP `413`). Checks run in order —
type, then size, then content — so a rejected file is never saved. If the
generated name already exists in the shared `uploads/` folder, a new
random number is drawn (up to 10 attempts); an existing file is never
overwritten.

The shared `uploads/` folder is local-only and gitignored — delete a file
from that folder to remove it. Problem 5 itself is stateless per upload
(no index to rebuild), but its files land in the same shared folder, and
Problem 1 auto-loads everything in that folder on startup — see decision
9 in `docs/decisions.md`.

## Files in this folder

| File | What it is |
|---|---|
| `app.py` | `/extract` router |
| `extraction.py` | LLM extraction + validation + one repair retry |
| `schemas.py` | Pydantic invoice schema (`null` + reason for missing fields) |
| `llm.py` | OpenAI-compatible LLM client (temp 0, timeouts, retries, 7 s throttle) |
| `pdf_loader.py` | PDF/TXT extraction, validation, size limits |
| `logging_config.py` | Trace id, per-stage latency logging |
| `run.py` | Standalone server (this problem only) |
| `sample_docs/` | 11 sample invoices (10 English: clean, missing-field, ambiguous, scanned, corrupted + 1 Arabic: `invoice-arabic-001.txt`) |
| `../uploads/` | Shared uploads folder at the repo root — see "Upload limits" above |
| `evaluation.md` | 10-document English evaluation results + Arabic invoice results |
| `tests/test_problem5.py` | Tests — run: `pytest -q` from this folder |

## Arabic support (2026-11-30, decision 10 in `docs/decisions.md`)

- **LLM path:** the extraction prompt is language-agnostic, so the LLM
  reads the Arabic invoice and returns the same JSON schema — verified on
  2026-11-30 with Gemini gemini-3.5-flash-lite (1 call): INV-2026-101,
  2026-11-20, شركة النيل للتوريدات, شركة القاهرة للتقنية, total 1750.00
  EGP, 2 line items, no missing fields.
- **Rule-based fallback (no key): English-only.** Its regexes match
  English labels (`Invoice No:`, `Total:`, …), so an Arabic invoice
  returns every field `null` + `missing_fields` — never an invented
  value. This is pinned by `test_arabic_invoice_fallback_cannot_extract`
  and documented in `evaluation.md`; the LLM test
  (`test_arabic_invoice_llm`) is skipped without a key.
- No code change was needed in `extraction.py` for Arabic — only the
  sample invoice and the two tests above.

## Results (verified 2026-11-30, `evaluation.md`)

- **LLM, Gemini gemini-3.5-flash-lite:** 48/48 scalar fields = 100%,
  `line_items` 13/13 correct.
- **Fallback (no key):** 41/48 = 85.4% of scalar fields, `line_items`
  0/8 — rule-based extraction cannot do line items, documented in
  `evaluation.md`.
- **Arabic invoice (2026-11-30):** LLM — 6/6 scalar fields + 2/2 line
  items correct. Fallback — 0/6 (all `null`, English-only regex).

## Re-running the evaluation

From the repo root: `python tools/run_evaluations.py` (fallback) or
`python tools/run_llm_evaluations.py` (real Gemini LLM). Raw JSON goes
to `eval-results/` at the repo root (gitignored).

*AI assistance disclosure: I used AI assistance tools as a helper for
scaffolding code and drafting documentation; I reviewed and edited
everything myself, ran the code and evaluations myself, and rewrote the
docs in my own words.*