"""Extraction for Problem 5: LLM path + rule-based fallback.

LLM path: prompt for JSON, validate with Pydantic, one repair retry
(re-prompt with the validation error), then partial result with missing
fields marked null — never an invented value.

Rule-based fallback (no LLM_API_KEY): regex extraction for the standard
invoice fields. Labelled in the response so the evaluator can tell
which path produced the result.
"""
from __future__ import annotations

import json
import re

from . import llm
from .schemas import Invoice, LineItem

_EXTRACTION_PROMPT = """Extract the invoice below as JSON with exactly these keys:
invoice_number, invoice_date (ISO YYYY-MM-DD), seller_name, buyer_name,
total_amount (number), currency, line_items (list of
{{description, quantity, unit_price}}).
Use null for any field that is not present. Do not invent values.
Do not compute, sum or infer any value: if no total is printed on the
invoice, total_amount must be null even if it could be calculated from
the line items. A derived total is an invented value.
Return JSON only, no explanation.

Invoice text:
{text}
"""


def _rule_based(text: str) -> Invoice:
    def find(pattern: str):
        m = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        return m.group(1).strip() if m else None

    total = find(r"total[:\s]*([0-9][0-9,]*\.?[0-9]*)")
    inv = Invoice(
        invoice_number=find(r"invoice\s*(?:no\.?|number|#)[:\s]*([A-Za-z0-9\-/]+)"),
        invoice_date=find(r"date[:\s]*(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})"),
        seller_name=find(r"seller[:\s]*(.+)"),
        buyer_name=find(r"buyer[:\s]*(.+)"),
        total_amount=float(total.replace(",", "")) if total else None,
        currency=find(r"currency[:\s]*([A-Z]{3})"),
    )
    return inv.with_missing()


def extract(text: str) -> tuple[Invoice, str]:
    """Return (invoice, mode). mode is 'llm' or 'rule-based-fallback'."""
    if not llm.available():
        return _rule_based(text), "rule-based-fallback (no LLM_API_KEY)"
    raw = llm.chat([{"role": "user",
                     "content": _EXTRACTION_PROMPT.format(text=text[:6000])}])
    try:
        data = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        return Invoice(**data).with_missing(), "llm"
    except Exception as exc:
        # One repair retry: re-prompt with the validation error.
        repair = llm.chat([{"role": "user", "content": (
            f"The previous output failed validation: {exc}\n"
            "Return valid JSON only, matching the invoice schema, "
            "with null for missing fields.\n\nInvoice text:\n" + text[:6000])}])
        try:
            data = json.loads(repair[repair.index("{"):repair.rindex("}") + 1])
            return Invoice(**data).with_missing(), "llm (after 1 repair retry)"
        except Exception:
            return _rule_based(text), "rule-based-fallback (llm output invalid)"
