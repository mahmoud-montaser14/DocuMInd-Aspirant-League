"""Reproducible evaluation harness for Problems 1 + 5.

Runs the 10-query golden set (Problem 1) and all 10 sample invoices
(Problem 5) against the live app and writes raw JSON to
`eval-results/p1-golden-set.json` and `eval-results/p5-invoices.json`.

Usage (from the repo root, venv active):
    python tools/run_evaluations.py

Fallback mode (no LLM_API_KEY): the app answers with the labelled
extractive / rule-based fallbacks — results are still real, but they
measure the fallback, not the LLM. Re-run the exact same command after
setting a key to get the LLM numbers for comparison:

    export LLM_API_KEY=<gemini-or-openai-compatible-key>
    export LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/  # Gemini, OpenAI-compatible endpoint
    python tools/run_evaluations.py

The preferred LLM re-run is tools/run_llm_evaluations.py: it fetches
the stored custom.gemini credential as a surrogate (never printed),
pins LLM_MODEL=gemini-3.5-flash-lite, and sets the NO_PROXY
workaround below. Verified working model (2026-11-30):
gemini-3.5-flash-lite. gemini-2.5-flash and gemini-2.0-flash return
404 "no longer available"; gemini-3.8-flash timed out;
gemini-3-flash-preview worked first, then hit its 20/day free-tier
quota. The LLM client throttles to one call per 7 s so the ~20-call
evaluation burst does not 429.

NO_PROXY workaround in this environment: httpx fails unless
NO_PROXY/no_proxy is simplified to "localhost,127.0.0.1" (keep
https_proxy as-is). Without that, httpx raises InvalidURL
Invalid port ':1]'.

Then copy the new numbers into problem1_rag/evaluation.md and
problem5_extraction/evaluation.md (each file has a "Re-run with a real
LLM" section describing what to update).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from problem1_rag import llm  # noqa: E402
from main import app  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "eval-results"
OUT.mkdir(exist_ok=True)

P1_QUERIES = [
    (1, "How many days of annual leave do employees get?", "factual", "21 days, cited"),
    (2, "How long is the assessment duration?", "factual", "2-3 days, cited"),
    (3, "What is the maximum annual leave that can be carried over, and what happens to the rest?", "multi-hop", "7 days; rest forfeited"),
    (4, "And what about the second one?", "follow-up (after Q3)", "uses conversation context"),
    (5, "How much paid time off per year do staff receive?", "paraphrase of Q1", "21 days"),
    (6, "What voltage does the thermostat need?", "synonym / exact term", "24V"),
    (7, "What is the company's maternity leave policy?", "unanswerable", "abstain"),
    (8, "How many days of sick leave are there?", "conflicting docs", "show both / note conflict"),
    (9, "How many working days in advance must leave be requested?", "numeric", "5 working days"),
    (10, "What is the weather in Cairo tomorrow?", "out-of-scope", "abstain, not hallucinate"),
]


def run_p1(client: TestClient) -> list[dict]:
    samples = ROOT / "problem1_rag" / "sample_docs"
    files = [("files", (p.name, p.read_bytes(), "text/plain"))
             for p in sorted(samples.glob("*.txt"))]
    up = client.post("/qa/upload", files=files)
    assert up.status_code == 200, up.text
    out = []
    for num, q, kind, expected in P1_QUERIES:
        r = client.post("/qa/ask", json={"question": q})
        out.append({"n": num, "query": q, "type": kind, "expected": expected,
                    "status": r.status_code, "response": r.json()})
    return out


def run_p5(client: TestClient) -> dict:
    samples = ROOT / "problem5_extraction" / "sample_docs"
    out = {}
    for p in sorted(samples.iterdir()):
        ctype = "application/pdf" if p.suffix == ".pdf" else "text/plain"
        r = client.post("/extract/upload",
                        files={"file": (p.name, p.read_bytes(), ctype)})
        try:
            body = r.json()
        except Exception:
            body = {"raw": r.text}
        out[p.name] = {"status": r.status_code, "response": body}
    return out


def main() -> None:
    print(f"LLM available: {llm.available()} (model: {llm.model_name()})")
    print("Mode: " + ("llm" if llm.available() else "FALLBACK (no LLM_API_KEY)"))
    client = TestClient(app)
    p1 = run_p1(client)
    (OUT / "p1-golden-set.json").write_text(json.dumps(p1, indent=2))
    p5 = run_p5(client)
    (OUT / "p5-invoices.json").write_text(json.dumps(p5, indent=2))
    print(f"\nProblem 1: {len(p1)} queries -> {OUT / 'p1-golden-set.json'}")
    for q in p1:
        r = q["response"]
        print(f"  Q{q['n']}: abstained={r.get('abstained')} "
              f"best={r.get('best_score')} mode={r.get('mode')}")
    print(f"\nProblem 5: {len(p5)} documents -> {OUT / 'p5-invoices.json'}")
    for name, res in p5.items():
        inv = res["response"].get("invoice", {})
        print(f"  {name}: {res['status']} mode={res['response'].get('mode')} "
              f"total={inv.get('total_amount')} missing={inv.get('missing_fields')}")


if __name__ == "__main__":
    main()
