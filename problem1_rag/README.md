# Problem 1 — Intelligent Document Retrieval and Question Answering (RAG)

I built this problem to be self-contained: everything it needs lives in this
folder. It does not import Problem 5 or any shared package.

## What it does

Upload PDF/TXT documents, then ask questions. Answers are grounded in the
retrieved chunks, with citations — or the system abstains when the documents
don't contain the answer. Follow-up questions are rewritten from the previous
Q/A *before* retrieval, so "And what about the second one?" works.

Questions and documents can be in English or Arabic — e.g.
`كم عدد أيام الإجازة السنوية؟` correctly retrieves
`sample_docs/arabic-leave-policy.txt` (25 days) instead of abstaining. See
"Arabic support" below for how this works and its limits.

## Run it alone

### Setup

```bash
cd problem1_rag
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
mode (extractive answer = top retrieved chunk + citation). Verified
working model with Gemini (2026-11-30): `gemini-3.5-flash-lite`.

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
| `POST /qa/upload` | Upload PDF/TXT documents, build the index — each file is saved to the shared `uploads/` folder at the repo root as `<8-digit-random>_<original-name>` (response: `saved_files`, `saved_as` per document) |
| `POST /qa/ask` | Ask a question; grounded answer + citations, or abstention |
| `GET /qa/documents` | List what is currently indexed (doc_id + chunk count) |
| `GET /health` | Health check |

**Upload limits:** only `.pdf` and `.txt` files, max 10 MB per file
(anything else: HTTP `400`; oversized: HTTP `413`). Checks run in order —
type, then size, then content — so a rejected file is never saved or
indexed, and one rejected file in a multi-file request rejects the whole
request. If the generated name already exists in the shared `uploads/`
folder, a new random number is drawn (up to 10 attempts); an existing file
is never overwritten.

The shared `uploads/` folder is local-only and gitignored — delete a file
from it (and restart) to remove it. On startup, the server re-indexes
everything in `uploads/` automatically, so saved files never have to be
re-uploaded after a restart. Note: the folder is shared with Problem 5, so
invoices uploaded there are indexed here too — see decision 9 in
`docs/decisions.md`.

## Files in this folder

| File | What it is |
|---|---|
| `app.py` | `/qa` router, follow-up rewriting, history |
| `retrieval.py` | Hybrid retrieval (embeddings + keyword, rerank, threshold 0.12) |
| `prompts.py` | Grounding prompt, citations, abstention |
| `chunking.py` | Recursive chunking (~2,000 chars, 200 overlap) |
| `embeddings.py` | Hashed bag-of-words embeddings + vector store |
| `llm.py` | OpenAI-compatible LLM client (temp 0, timeouts, retries, 7 s throttle) |
| `pdf_loader.py` | PDF/TXT extraction, validation, size limits |
| `logging_config.py` | Trace id, per-stage latency logging |
| `run.py` | Standalone server (this problem only) |
| `sample_docs/` | 5 sample documents: 4 English for the golden set + `arabic-leave-policy.txt` (Arabic leave policy, 25 days annual leave, 5 days max carry-over) |
| `../uploads/` | Shared uploads folder at the repo root — see "Upload limits" above |
| `evaluation.md` | 10-query golden-set results + Arabic results |
| `tests/test_problem1.py` | Tests — run: `pytest -q` from this folder |

## Arabic support (2026-11-30, decision 10 in `docs/decisions.md`)

- **Retrieval:** `embeddings.py` tokenises Arabic letters/digits
  (U+0600–U+06FF block, minus Arabic punctuation such as ؟ ، ؛ so they
  cannot glue to a word), removes a set of Arabic stopwords (ما، من، في،
  إلى، على، عن، أن، إن، هل، كيف، متى، أين، لماذا، هو، هي، كان، يكون، هذا،
  هذه، ذلك، التي، الذي، مع، بعد، قبل، عند، بين، دون، لكن، ثم، أو، و، …)
  and normalises alef variants → ا, ة → ه, ى → ي, diacritics/tatweel
  removed, Arabic-Indic digits ٢٥ → 25. `retrieval.py` and the follow-up
  detection in `app.py` share the same `tokenize()` helper, so a query is
  tokenised exactly the way indexed chunks were. English tokenisation is
  unchanged (verified by test + identical English golden-set scores).
- **Follow-ups in Arabic:** reference words include الثاني / الأول /
  الجزء / الآخر, and a leading attached و ("وماذا عن الجزء الثاني؟") is
  recognised, so Arabic follow-ups are rewritten from history before
  retrieval, like the English Q4.
- **Chunking:** sentence splitting also breaks on the Arabic question
  mark ؟. `pdf_loader.py` needed no change (UTF-8 TXT; pypdf returns text
  as-is). A real Arabic PDF made with LibreOffice + Noto Sans Arabic
  extracts cleanly with pypdf (correct word order, no ligature
  corruption) — but that depends on the PDF having a proper text
  layer/ToUnicode map; a PDF without one can still come out reversed or
  garbled, and no reshaping is done here.
- **Try it:** upload `sample_docs/arabic-leave-policy.txt`, then ask
  `كم عدد أيام الإجازة السنوية التي يحصل عليها الموظفون؟` — expect a
  grounded answer with 25 days (fallback: the chunk verbatim; LLM: a
  concise Arabic sentence with citation). Ask
  `ما حالة الطقس في القاهرة غدا؟` — expect abstention. Ask the carry-over
  question, then `وماذا عن الجزء الثاني؟` — expect the follow-up
  rewritten and answered (the rest is forfeited / تفقد).
- **Limits:** retrieval is still exact-token bag-of-words, so Arabic
  morphology hurts it more than English — attached prefixes (بـ/لـ/كـ/و)
  and different word forms (أيام vs يوما, الحد vs بحد) only match when
  the same form appears in the document; the sample doc is phrased to
  share the question vocabulary. A real embedding model would help more
  here than in English.

## Results (verified 2026-11-30, `evaluation.md`)

- **LLM, Gemini gemini-3.5-flash-lite:** 10/10 correct, citation precision
  9/9, functional abstention 2/2, recall@5 7/7.
- **Fallback (no key):** recall@5 100%, abstention 1/2 — the Q7 miss and
  the Q4 follow-up are fallback-only limits, documented in `evaluation.md`.
- **Arabic (2026-11-30):** fallback — factual question answered (best
  0.503, "25" in the chunk), carry-over question answered (best 0.406),
  Arabic follow-up rewritten and answered (best 0.329, "تفقد"),
  out-of-scope abstained (0.000). LLM (lite, 1 call) — correct concise
  Arabic answer with citation.

## Re-running the evaluation

From the repo root: `python tools/run_evaluations.py` (fallback) or
`python tools/run_llm_evaluations.py` (real Gemini LLM). Raw JSON goes to
`eval-results/` at the repo root (gitignored).

*AI assistance disclosure: I used AI assistance tools as a helper for
scaffolding code and drafting documentation; I reviewed and edited
everything myself, ran the code and evaluations myself, and rewrote the
docs in my own words.*