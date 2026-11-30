# Architecture

Two standalone problems, one thin launcher. Each problem is a
self-contained package that opens and runs alone — no problem imports
the other, and there is no shared top-level package. The root `main.py`
only mounts both routers together for a single demo server.

```mermaid
flowchart LR
    Q[User query / document] --> V[Validation & limits]
    V --> RW[Follow-up rewriting: resolve references from history, before retrieval]
    RW --> RET[Hybrid retrieval: embeddings + keyword + rerank + threshold]
    RET -->|no chunk above threshold| ABSTAIN[Abstain: "I don't know from these documents"]
    RET -->|chunks pass| GEN[Grounded generation: temp 0, citations required, structured output]
    GEN --> VAL[Schema + citation validation & repair]
    VAL -->|invalid| REPAIR[One repair retry, then abstain / partial]
    VAL -->|valid| OUT[Answer + sources + confidence + trace id]
    GEN -.-> OBS[Observability: latency, cost, scores, full trace per request]
    RET -.-> OBS
```

> The diagram above is the pipeline as built. Follow-up rewriting
> (added 2026-11-30, see Problem 1) is implemented; the Think Like a
> GenAI Engineer document (`think-like-a-genai-engineer/think-like-a-genai-engineer.md`) still
> proposes a circuit breaker as a next step, not as an implemented
> component.

## Problem 1 — RAG / Document QA

Upload PDF/TXT → type check (`.pdf`/`.txt` only) → size check (10 MB
per file, HTTP 413) → save to the shared `uploads/` folder at the
repo root as `<8-digit-random>_<original-name>` (collision-checked,
never overwrites; see decisions 8–9) → chunk (~2,000 chars, 200
overlap; sentences also split on the Arabic ؟) → hashed embeddings
(local baseline; swap via `EMBEDDING_PROVIDER`) — the tokenizer
covers Arabic letters/digits (U+0600–U+06FF, minus Arabic
punctuation), removes English + Arabic stopwords and normalises
Arabic spelling (alef variants, ة/ى, diacritics, Arabic-Indic
digits), so Arabic questions and documents retrieve instead of
scoring ~0 (decision 10) → follow-up rewriting (short questions with no
topic tokens of their own are rewritten from the previous Q/A
*before* retrieval — LLM rewrite when a key is available,
deterministic prepend otherwise; Arabic reference words الثاني /
الأول / الجزء / الآخر and an attached leading و are recognised; the rewritten question is used for
retrieval and generation and reported as `rewritten_question`) →
hybrid retrieval (dense + keyword, rerank, threshold 0.12) → grounded
generation (temperature 0, citations required, paraphrases count as
the same topic) or abstention → answer + citations + trace id.
Conversation history keeps the last Q/A pair for follow-ups. The
upload response reports the saved filenames (`saved_files`, and
`saved_as` per document). On startup the server re-indexes the shared
`uploads/` folder automatically (`load_saved_uploads`, lifespan only —
never on import), so saved files never have to be re-uploaded; `GET
/qa/documents` lists what is indexed. `uploads/` is local-only
(gitignored); the search index itself is still in-memory per run, so
after a restart it is rebuilt from the folder.

## Problem 5 — Document Extraction

Upload PDF → type check (`.pdf`/`.txt` only) → size check (10 MB per
file, HTTP 413) → save to the shared `uploads/` folder at the repo
root as `<8-digit-random>_<original-name>` (collision-checked, never
overwrites; see decisions 8–9) → text extraction (pypdf) → LLM
extraction as JSON → Pydantic validation → one repair retry → partial
result with `null` + reason for missing fields. Without an LLM key, a
labelled rule-based fallback extracts the standard invoice fields.
The LLM extraction prompt is language-agnostic, so it also reads an
Arabic invoice (`sample_docs/invoice-arabic-001.txt`, verified
2026-11-30); the rule-based fallback is English-only and returns
all-`null` for Arabic (decision 10).
The upload response reports the saved filename (`saved_as`). The
shared `uploads/` folder is local-only (gitignored). Problem 5 is
stateless per upload (no index to rebuild), but its files land in the
same shared folder, and Problem 1 auto-loads everything in it on
startup — see decision 9.

## Utilities, duplicated per problem

There is no shared `common/` package. Each problem carries its own
copy of the utilities it needs, duplicated deliberately so the folder
runs alone (see decision 7 in `decisions.md`):

- Problem 1: `chunking`, `embeddings` (content-hash cache), `llm`
  (timeouts, bounded retries, pinned model), `pdf_loader` (validation,
  size limits), `logging_config` (trace id, per-stage latency).
- Problem 5: `llm`, `pdf_loader`, `logging_config` (same copies).

## Repo layout

```
problem1_rag/            # standalone: app, retrieval, prompts, own utils,
                         # sample_docs (5: 4 English + 1 Arabic), evaluation.md, tests, README
problem5_extraction/     # standalone: app, extraction, schemas, own utils,
                         # sample_docs (11 invoices: 10 English + 1 Arabic), evaluation.md, tests, README
uploads/                 # ONE shared uploads folder for both problems
                         # (created on first upload; local-only, gitignored;
                         # Problem 1 auto-loads it on startup)
think-like-a-genai-engineer/   # mandatory challenge document + README
docs/                    # architecture.md, decisions.md, demo-script.md
tools/                   # run_evaluations.py, run_llm_evaluations.py
main.py                  # thin launcher mounting both routers (demo only)
requirements.txt         # also copied into each problem folder
```
