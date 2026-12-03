# Problem 5 — Evaluation report

**Mode: FALLBACK — no `LLM_API_KEY` was set for this run.**
All results below are the labelled `rule-based-fallback`: regex extraction
over the standard labelled-invoice format. No LLM extraction took place,
and no `line_items` were extracted at all (the rule-based path does not
populate them). A real-LLM re-run is expected to change the ambiguous-total
(005), different-labels (006) and line-items rows most — see "Re-run with
a real LLM" at the bottom.

- **Run:** 2026-11-30, live FastAPI app (`/tmp/aspirant-venv`), via
  `tools/run_evaluations.py`. Raw JSON: `eval-results/p5-invoices.json`.
- **Document type:** invoices. 11 sample documents in `sample_docs/`
  (10 English + 1 Arabic, added 2026-11-30 — see "Arabic invoice").

## Sample set (11 documents)

| Doc | What it tests | Ground truth (expected) |
|---|---|---|
| invoice-001-clean.txt | clean, standard labels | INV-2026-001, 2026-11-15, Nile Supplies Ltd., Cairo Tech Solutions, 1750.00, EGP, 2 items |
| invoice-002-no-buyer.txt | missing field | buyer = null + reason |
| invoice-003-no-date.txt | missing field | date = null + reason |
| invoice-004-clean-layout-b.txt | clean, layout B ("Invoice Number:", "Issued:") | INV-2026-004, 2026-11-18, Atlas Trading Co., Helwan Foods, 2450.00, USD, 2 items |
| invoice-005-ambiguous-total.txt | ambiguous total (Subtotal 900 / Tax 90 / Total 990) | total = 990.00 |
| invoice-006-different-labels.txt | different labels ("Ref:", "From:", "To:", "Issued on:", "Amount due:") | INV-2026-006, 2026-11-25, Bright Office Egypt, Maadi Design Studio, 1250.00, currency absent |
| invoice-007-missing-total-currency.txt | two missing fields | total = null, currency = null |
| invoice-008-clean-eur.txt | clean, EUR | INV-2026-008, 2026-11-30, EuroPaper GmbH, Cairo Tech Solutions, 860.00, EUR, 2 items |
| invoice-009-scanned.pdf | scanned/image PDF — a real PDF with a blank page and **no text layer** | rejected, 400, honest "no extractable text" message |
| invoice-010-corrupted.pdf | corrupted file (garbage bytes, `.pdf` name) | rejected, 400 "Corrupted or unreadable PDF" |
| invoice-arabic-001.txt | Arabic invoice (same shape as 001, in Arabic) | INV-2026-101, 2026-11-20, شركة النيل للتوريدات, شركة القاهرة للتقنية, 1750.00, EGP, 2 items — LLM only; fallback returns all `null` (see "Arabic invoice") |

## Per-field results (what the endpoint actually returned)

| Doc | invoice_number | date | seller | buyer | total | currency | line_items |
|---|---|---|---|---|---|---|---|
| 001-clean | ✅ INV-2026-001 | ✅ 2026-11-15 | ✅ Nile Supplies Ltd. | ✅ Cairo Tech Solutions | ✅ 1750.00 | ✅ EGP | ❌ [] (never extracted) |
| 002-no-buyer | ✅ INV-2026-002 | ✅ 2026-11-20 | ✅ Delta Office Store | ✅ null + reason | ✅ 3200.00 | ✅ EGP | ❌ [] |
| 003-no-date | ✅ INV-2026-003 | ✅ null + reason | ✅ Nile Supplies Ltd. | ✅ Giza Labs | ✅ 13000.00 | ✅ EGP | ❌ [] |
| 004-layout-b | ✅ INV-2026-004 | ❌ null — "Issued: 2026-11-18" not recognised (regex needs "Date:") | ✅ Atlas Trading Co. | ✅ Helwan Foods | ✅ 2450.00 | ✅ USD | ❌ [] |
| 005-ambiguous | ✅ INV-2026-005 | ✅ 2026-11-22 | ✅ Nile Supplies Ltd. | ✅ Cairo Tech Solutions | ❌ **900.00** — regex matched "Subtotal: 900" first ("total" inside "Subtotal") instead of "Total: 990" | ✅ EGP | ❌ [] |
| 006-labels | ❌ null ("Ref:" not recognised) | ❌ null ("Issued on:" not recognised) | ❌ null ("From:" not recognised) | ❌ null ("To:" not recognised) | ❌ null ("Amount due:" not recognised) | ✅ null (correct — no currency line in the doc) | ❌ [] |
| 007-missing | ✅ INV-2026-007 | ✅ 2026-11-28 | ✅ Delta Office Store | ✅ Giza Labs | ✅ null + reason | ✅ null + reason | ❌ [] |
| 008-clean-eur | ✅ INV-2026-008 | ✅ 2026-11-30 | ✅ EuroPaper GmbH | ✅ Cairo Tech Solutions | ✅ 860.00 | ✅ EUR | ❌ [] |
| 009-scanned | — 400, no text layer | — | — | — | — | — | — |
| 010-corrupted | — 400, unreadable PDF | — | — | — | — | — | — |

## Per-field accuracy (8 parseable documents, scalar fields)

| Field | Correct | Wrong value | Missed (value present, returned null) | Correctly null |
|---|---|---|---|---|
| invoice_number | 7/8 (87.5%) | 0 | 1 (006) | — |
| invoice_date | 6/8 (75%) | 0 | 2 (004, 006) | 1 (003) |
| seller_name | 7/8 (87.5%) | 0 | 1 (006) | — |
| buyer_name | 7/8 (87.5%) | 0 | 1 (006) | 1 (002) |
| total_amount | 6/8 (75%) | 1 (005: 900 vs 990) | 1 (006) | 1 (007) |
| currency | 8/8 (100%) | 0 | 0 | 2 (006, 007 — both correctly null) |
| line_items | **0/8 (0%)** | 0 | 8 (rule-based path never extracts them) | — |
| **Scalar fields overall** | **41/48 = 85.4%** | **1/48** | **6/48** | 5 correctly-null included in the 41 |

Documents 009 and 010 are not counted in the accuracy table: both were
correctly rejected with HTTP 400 and a clear message, no crash, no
invented JSON.

## Real LLM — Gemini gemini-3-flash-preview (2026-11-30)

**Mode: LLM — `mode=llm` for all 8 parseable documents.** Re-run with
`tools/run_llm_evaluations.py` (same setup as Problem 1: stored
`custom.gemini` credential, `LLM_MODEL=gemini-3-flash-preview`,
Gemini OpenAI-compatible endpoint, `NO_PROXY=localhost,127.0.0.1`).
Run 2026-11-30 ~10:47 Cairo. Raw JSON:
`eval-results/p5-invoices-llm.json` (fallback preserved as
`p5-invoices-fallback.json`). No key appears in any file or log.
No repair retry was needed on any document — every LLM response
parsed and validated on the first attempt.

### Per-field results (LLM mode)

| Doc | invoice_number | date | seller | buyer | total | currency | line_items |
|---|---|---|---|---|---|---|---|
| 001-clean | ✅ INV-2026-001 | ✅ 2026-11-15 | ✅ Nile Supplies Ltd. | ✅ Cairo Tech Solutions | ✅ 1750.00 | ✅ EGP | ✅ 2/2 correct (Laptop stand 2×450, USB-C hub 1×850) |
| 002-no-buyer | ✅ INV-2026-002 | ✅ 2026-11-20 | ✅ Delta Office Store | ✅ null + reason | ✅ 3200.00 | ✅ EGP | ✅ 1/1 (Office chair 1×3200) |
| 003-no-date | ✅ INV-2026-003 | ✅ null + reason | ✅ Nile Supplies Ltd. | ✅ Giza Labs | ✅ 13000.00 | ✅ EGP | ✅ 1/1 (Monitor 27" 2×6500) |
| 004-layout-b | ✅ INV-2026-004 | ✅ **2026-11-18 — fixed** ("Issued:" now read) | ✅ Atlas Trading Co. | ✅ Helwan Foods | ✅ 2450.00 | ✅ USD | ✅ 2/2 (Printer paper 10×120, Toner 1×1250) |
| 005-ambiguous | ✅ INV-2026-005 | ✅ 2026-11-22 | ✅ Nile Supplies Ltd. | ✅ Cairo Tech Solutions | ✅ **990.00 — fixed** (Total, not the 900 Subtotal) | ✅ EGP | ✅ 1/1 (Laptop stand 2×450) |
| 006-labels | ✅ **INV-2026-006 — fixed** | ✅ **2026-11-25 — fixed** ("Issued on: 25/11/2026" normalised to ISO) | ✅ **Bright Office Egypt — fixed** | ✅ **Maadi Design Studio — fixed** | ✅ **1250.00 — fixed** ("Amount due:") | ✅ null (correct — no currency in doc) | ✅ **2/2 — fixed** (Desk lamp 3×250, Notebook set 10×50) |
| 007-missing | ✅ INV-2026-007 | ✅ 2026-11-28 | ✅ Delta Office Store | ✅ Giza Labs | ✅ null + reason | ✅ null + reason | ✅ 2/2 (Office chair 1×3200, Desk mat 2×150) |
| 008-clean-eur | ✅ INV-2026-008 | ✅ 2026-11-30 | ✅ EuroPaper GmbH | ✅ Cairo Tech Solutions | ✅ 860.00 | ✅ EUR | ✅ 2/2 (A3 paper 5×120, Binder clips 4×65) |
| 009-scanned | — 400, no text layer (unchanged) | — | — | — | — | — | — |
| 010-corrupted | — 400, unreadable PDF (unchanged) | — | — | — | — | — | — |

### Per-field accuracy — LLM mode vs fallback (8 parseable docs)

| Field | Fallback | LLM (Gemini gemini-3-flash-preview) |
|---|---|---|
| invoice_number | 7/8 (87.5%) | **8/8 (100%)** |
| invoice_date | 6/8 (75%) | **8/8 (100%)** — incl. 004 "Issued:" and 006 "25/11/2026" → ISO |
| seller_name | 7/8 (87.5%) | **8/8 (100%)** |
| buyer_name | 7/8 (87.5%) | **8/8 (100%)** |
| total_amount | 6/8 (75%) | **8/8 (100%)** — 005 now 990.00, 006 now 1250.00 |
| currency | 8/8 (100%) | **8/8 (100%)** |
| line_items | **0/8 (0%)** | **8/8 docs fully correct — 13/13 items** (description, quantity and unit_price all match the source text) |
| **Scalar fields overall** | **41/48 = 85.4%** | **48/48 = 100%** |

### What the LLM fixed vs fallback

- **005 ambiguous total:** 900.00 (subtotal) → **990.00** (Total).
- **006 different labels:** 0/6 fields in fallback → **6/6** (plus
  currency correctly null). The LLM reads "Ref:", "From:", "To:",
  "Issued on:", "Amount due:" and normalises the date to ISO.
- **004 date:** "Issued: 2026-11-18" now read.
- **line_items:** 0/8 → 8/8, 13/13 items exact.
- **Missing fields still honest:** 002 buyer, 003 date, 007 total +
  currency all still `null` + reason — the LLM did not start
  inventing values to fill gaps.

### What still fails (LLM mode) — flash-preview run

- **Nothing on the 8 parseable documents** — every scalar field and
  every line item is correct. Remaining gaps are the same as fallback
  and out of scope for the LLM: 009 scanned PDF has no text layer
  (400, honest message — OCR would be needed) and 010 corrupted PDF
  (400). The repair-retry path was not exercised (no invalid LLM
  output occurred), so it remains untested in a live run.

## Real LLM — Gemini gemini-3.5-flash-lite (2026-11-30, after Q4 fix)

**Mode: LLM — `mode=llm` for all 8 parseable documents.** Re-run with
`tools/run_llm_evaluations.py` (model now pinned to
`gemini-3.5-flash-lite` in that script — the flash-preview free-tier
daily quota, 20 generate requests/day, was exhausted by the first
re-run and its retries). Run 2026-11-30 ~11:00 Cairo. Raw JSON:
`eval-results/p5-invoices-llm.json` (flash-preview run preserved as
`p5-invoices-llm-flash-preview.json`). No key appears in any file or
log. No repair retry was needed on any document.

**One real failure was found and fixed in this run.** The first lite
run returned **007 total_amount = 3500.00** — computed from the line
items (3200 + 2×150) — instead of `null`. The document prints no
total, so a computed total is an invented value under the schema
contract ("Use null for any field that is not present. Do not invent
values."). The extraction prompt
(`problem5_extraction/extraction.py`) was tightened to say explicitly:
do not compute, sum or infer any value; if no total is printed,
`total_amount` must be null. A Problem-5-only LLM re-run after the
fix returned 007 total = `null` + reason, with every other field
unchanged. Scalar accuracy for that first lite run was 47/48; after
the fix it is **48/48 = 100%**.

### Per-field accuracy — lite run (after prompt fix)

| Field | Fallback | LLM flash-preview | LLM lite (after fix) |
|---|---|---|---|
| invoice_number | 7/8 (87.5%) | 8/8 (100%) | **8/8 (100%)** |
| invoice_date | 6/8 (75%) | 8/8 (100%) | **8/8 (100%)** |
| seller_name | 7/8 (87.5%) | 8/8 (100%) | **8/8 (100%)** |
| buyer_name | 7/8 (87.5%) | 8/8 (100%) | **8/8 (100%)** |
| total_amount | 6/8 (75%) | 8/8 (100%) | **8/8 (100%)** — 005 still 990.00; 007 correctly null after the prompt fix |
| currency | 8/8 (100%) | 8/8 (100%) | **8/8 (100%)** |
| line_items | 0/8 (0%) | 8/8 docs, 13/13 items | **8/8 docs, 13/13 items** — unchanged |
| **Scalar fields overall** | **41/48 = 85.4%** | **48/48 = 100%** | **48/48 = 100%** |

Missing fields remain honest: 002 buyer, 003 date, 007 total +
currency all `null` + reason. 009/010 still correctly rejected
with HTTP 400.

## Failure / edge cases

- [x] Missing field → `null` + reason in `missing_fields`, never invented
  (002 buyer, 003 date, 007 total + currency — all correct).
- [x] Ambiguous total → **failed, silently wrong.** 005 returned 900.00
  (the subtotal) instead of 990.00. The total regex matches the first
  occurrence of `total`, and "Subtotal" contains "total". The result was
  not flagged as ambiguous. A word-boundary / last-match rule, or the
  LLM path, fixes this.
- [x] Scanned/image PDF → 400 with an honest message ("No extractable
  text found … OCR is out of scope"). The test file is a real PDF with a
  blank page and no text layer, i.e. what a scanned invoice looks like
  to the loader.
- [x] Corrupted file → 400 "Corrupted or unreadable PDF", no crash.
- [ ] Invalid LLM JSON → one repair retry, then rule-based fallback.
  **Not testable in fallback mode** (no LLM call is made). Needs the
  key to exercise.
- [x] Label-dependent extraction (004, 006). The fallback only
  understands the exact labels `Invoice No/Number`, `Date:`, `Seller:`,
  `Buyer:`, `Total:`, `Currency:`. "Issued:", "From:", "To:",
  "Amount due:", "Ref:" all miss. This is the fallback's biggest
  weakness and the clearest case for the LLM path.
- [x] Arabic invoice (added 2026-11-30, see "Arabic invoice" below):
  fallback returns every field `null` (English-only regex);
  LLM extracts all fields correctly.

## Arabic invoice — added 2026-11-30 (decision 10)

New sample doc `sample_docs/invoice-arabic-001.txt` — the same
invoice shape as 001-clean, written in Arabic (فاتورة رقم
INV-2026-101, التاريخ 2026-11-20, البائع شركة النيل للتوريدات,
المشتري شركة القاهرة للتقنية, العملة EGP, بنود: حامل لابتوب ×2
@ 450.00 + موزع USB-C ×1 @ 850.00, الإجمالي 1750.00). No code
change in `extraction.py` was needed: the extraction prompt is
language-agnostic.

| Mode | Result |
|---|---|
| Fallback (no key), 2026-11-30 | **0/6 scalar fields** — invoice_number, date, seller, buyer, total, currency all `null` + `missing_fields`, line_items `[]`. The rule-based regexes only match English labels, so this is a documented limitation, not a crash and not invented values. Pinned by `test_arabic_invoice_fallback_cannot_extract`. |
| LLM (Gemini gemini-3.5-flash-lite), 2026-11-30, 1 call, no repair retry | **6/6 scalar fields + 2/2 line items correct** — INV-2026-101, 2026-11-20, شركة النيل للتوريدات, شركة القاهرة للتقنية, 1750.00, EGP; line items حامل لابتوب (2 × 450.00) and موزع USB-C (1 × 850.00); `missing_fields: []`. Pinned by `test_arabic_invoice_llm` (skipped without a key). |

**English regression check (same day, fallback):** the full
evaluation was re-run with `tools/run_evaluations.py` after adding
the Arabic invoice. All 10 English invoice rows were unchanged
(001 1750.00, 002 3200.00, 003 13000.00, 004 2450.00 + missing date,
005 900.00, 006 all null, 007 nulls, 008 860.00, 009/010 rejected
400); the run now covers 11 documents, the extra row being the
Arabic invoice above. `pytest -q`: **28 passed, 1 skipped**
(was 23 passed).

## Limitations

- Rule-based fallback only handles the standard labelled-invoice format;
  unusual layouts need the LLM path (see 004, 006).
- The rule-based fallback is English-only: an Arabic invoice returns
  every field `null` (see "Arabic invoice" above). Only the LLM path
  reads Arabic.
- `line_items` are never extracted in fallback mode (0/8) — the
  rule-based function does not parse item lines at all.
- `invoice_date` is only validated as a string here; add strict ISO
  parsing before submitting if time allows (006's "25/11/2026" would
  also need normalising in the LLM path).
- Scanned/image PDFs have no text layer and are rejected (see
  `problem5_extraction/pdf_loader.py`); OCR is out of scope for this submission.

## Re-run with a real LLM — DONE 2026-11-30 (twice)

First re-run with Gemini `gemini-3-flash-preview` via
`tools/run_llm_evaluations.py` — see the "Real LLM" section above.
005 (total 990.00), 006 (all fields despite different labels) and
`line_items` (13/13) all fixed as hoped; scalar accuracy went from
41/48 to 48/48. The repair-retry path was not exercised (no invalid
LLM output occurred).

Second re-run with Gemini `gemini-3.5-flash-lite` after the Q4 fix
and the extraction-prompt fix (do not compute a total) — see the lite
section above. Still **48/48**, with 007's total now honestly null
instead of computed. To re-run again after any code change, use
`tools/run_llm_evaluations.py`; it preserves the previous run as
`*-fallback.json` / `*-llm.json` (the flash-preview run is kept as
`*-llm-flash-preview.json`) and writes fresh numbers to
`eval-results/p5-invoices.json`.
