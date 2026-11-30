"""Embeddings + in-memory vector store.

Baseline implementation: deterministic hashed bag-of-words embeddings
(512-dim, L2-normalised) with cosine similarity. No model download, no
API key, fully reproducible — good enough for the demo and the golden set.

Swap in a real embedding model by setting EMBEDDING_PROVIDER:
  - "hash" (default): this baseline
  - "openai": OpenAI-compatible embeddings endpoint (needs LLM_API_KEY)

Embeddings are cached by content hash, so re-uploads cost nothing.
"""
from __future__ import annotations

import hashlib
import os
import re

import numpy as np

DIM = 512
# English [a-z0-9] plus Arabic letters and digits from the Arabic
# block U+0600–U+06FF: main letters U+0621–U+064A, additional
# letters U+0671–U+06D3, Arabic-Indic digits U+0660–U+0669 and
# extended Arabic-Indic digits U+06F0–U+06F9. Arabic punctuation
# that lives in the same block (؟ U+061F, ، U+060C, ؛ U+061B),
# diacritics and tatweel are deliberately NOT in the class, or they
# would glue themselves to the neighbouring word ("الموظفون؟" would
# become one token). Before this change the regex was [a-z0-9] only,
# so Arabic words were dropped, an Arabic question scored ~0 and
# always abstained.
_TOKEN = re.compile(r"[a-z0-9\u0621-\u064a\u0660-\u0669\u0671-\u06d3\u06f0-\u06f9]+")
# Stopwords carry no topic signal; keeping them inflates similarity for
# unrelated queries and breaks abstention.
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "what", "how", "when", "where", "which", "who", "whom", "why",
    "and", "or", "but", "if", "then", "than", "so", "such",
    "in", "on", "at", "to", "of", "for", "with", "by", "from", "as",
    "it", "its", "this", "that", "these", "those", "there", "here",
    "i", "you", "he", "she", "we", "they", "my", "your", "his", "her",
    "our", "their", "do", "does", "did", "can", "could", "will", "would",
    "should", "may", "might", "must", "not", "no", "yes", "about",
}
# Common Arabic stopwords, in the same normalised form _tokens()
# produces (alef variants -> ا, ة -> ه, ى -> ي, diacritics stripped),
# so they are removed the way the English stopwords are.
ARABIC_STOPWORDS = {
    "ما", "ماذا", "من", "في", "الي", "علي", "عن", "ان", "هل", "كيف",
    "متي", "اين", "لماذا", "هو", "هي", "هم", "نحن", "انا", "انت",
    "كان", "كانت", "يكون", "تكون", "هذا", "هذه", "ذلك", "تلك",
    "التي", "الذي", "الذين", "مع", "بعد", "قبل", "عند", "بين",
    "دون", "لكن", "ثم", "او", "و", "كم", "كما", "قد", "لقد",
    "اذا", "كل", "بعض", "اي", "غير", "سوي", "نحو", "حول",
    "خلال", "منذ", "حتي", "ايضا", "انما",
}
_ALL_STOPWORDS = STOPWORDS | ARABIC_STOPWORDS

# Arabic orthographic normalisation, applied to every token (query
# and document alike) so spelling variants match: alef variants
# (أ إ آ ٱ) -> ا, ة -> ه, ى -> ي, ؤ -> و, ئ -> ي, tatweel (ـ) and
# diacritics (U+064B–U+0652, U+0670) removed, Arabic-Indic digits
# (٠–٩, ۰–۹) -> Western digits (0–9) so "٢٥" matches "25".
_DIACRITICS = re.compile(r"[\u064b-\u0652\u0670\u0640]")
_ALEF_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
                           "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي"})
_ARABIC_INDIC_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _normalize_token(token: str) -> str:
    token = token.translate(_ALEF_MAP)
    token = _DIACRITICS.sub("", token)
    token = token.translate(_ARABIC_INDIC_DIGITS)
    return token


def _tokens(text: str) -> list[str]:
    return [t for t in (_normalize_token(tok)
                        for tok in _TOKEN.findall(text.lower()))
            if t and t not in _ALL_STOPWORDS]


def tokenize(text: str) -> list[str]:
    """Public tokeniser shared by retrieval and the app: same regex,
    normalisation and stopword removal as the embeddings, so a query
    is tokenised exactly the way indexed chunks were."""
    return _tokens(text)


def _hash_embed(text: str, dim: int = DIM) -> np.ndarray:
    vec = np.zeros(dim, dtype=np.float64)
    for token in _tokens(text):
        idx = int(hashlib.md5(token.encode()).hexdigest(), 16) % dim
        vec[idx] += 1.0
    norm = np.linalg.norm(vec)
    return vec / norm if norm else vec


_cache: dict[str, np.ndarray] = {}


def embed(text: str) -> np.ndarray:
    """Embed one text, cached by content hash."""
    key = hashlib.md5(text.encode()).hexdigest()
    if key not in _cache:
        provider = os.environ.get("EMBEDDING_PROVIDER", "hash").lower()
        if provider == "openai":
            _cache[key] = _openai_embed(text)
        else:
            _cache[key] = _hash_embed(text)
    return _cache[key]


def _openai_embed(text: str) -> np.ndarray:  # pragma: no cover - needs a key
    import httpx

    api_key = os.environ.get("LLM_API_KEY", "")
    base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small")
    resp = httpx.post(
        f"{base_url}/embeddings",
        headers={"Authorization": f"Bearer {api_key}"},
        json={"model": model, "input": text},
        timeout=30,
    )
    resp.raise_for_status()
    vec = np.array(resp.json()["data"][0]["embedding"], dtype=np.float64)
    norm = np.linalg.norm(vec)
    return vec / norm if norm else vec


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(a @ b / denom) if denom else 0.0


class VectorStore:
    """Tiny in-memory store: chunk id -> (chunk, embedding)."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[str, str, np.ndarray]] = {}

    def add(self, chunk_id: str, doc_id: str, text: str) -> None:
        self._items[chunk_id] = (doc_id, text, embed(text))

    def clear(self) -> None:
        """Empty the store (used by load_saved_uploads so a reload
        never double-indexes the same files)."""
        self._items.clear()

    def documents(self) -> list[dict]:
        """One row per indexed document: its doc_id and chunk count."""
        counts: dict[str, int] = {}
        for doc_id, _text, _vec in self._items.values():
            counts[doc_id] = counts.get(doc_id, 0) + 1
        return [{"doc_id": doc_id, "chunks": n}
                for doc_id, n in sorted(counts.items())]

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        q = embed(query)
        scored = [
            {"chunk_id": cid, "doc_id": doc_id, "text": text,
             "score": cosine(q, vec)}
            for cid, (doc_id, text, vec) in self._items.items()
        ]
        scored.sort(key=lambda r: r["score"], reverse=True)
        return scored[:top_k]

    def __len__(self) -> int:
        return len(self._items)
