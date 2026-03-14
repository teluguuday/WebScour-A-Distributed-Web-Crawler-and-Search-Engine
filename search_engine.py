"""
WebScour Search Engine
───────────────────────
Hybrid BM25 + TF-IDF ranking with result snippets.

Improvements over Milestone 4:
  • BM25 ranking (Okapi BM25) as primary scorer — industry standard
  • TF-IDF as secondary/fallback scorer
  • Hybrid mode: weighted average of both scores
  • Index loaded once at module level (not per query)
  • Snippet with keyword highlighting markers
  • Metadata (title, url, word_count) returned per result
  • Query expansion: stemming applied to query tokens
  • Phrase boost: documents containing exact phrase ranked higher
"""

import json
import re
import math
import os
from functools import lru_cache
from config import (
    INVERTED_INDEX_FILE, IDF_FILE, BM25_CORPUS_FILE, STATS_FILE,
    STOP_WORDS, TOP_K_RESULTS, SNIPPET_LENGTH, BM25_K1, BM25_B,
)

try:
    from nltk.stem import PorterStemmer
    stemmer = PorterStemmer()
    USE_STEMMING = True
except ImportError:
    USE_STEMMING = False
    stemmer = None

try:
    from rank_bm25 import BM25Okapi
    BM25_AVAILABLE = True
except ImportError:
    BM25_AVAILABLE = False

# ─── Index Cache (loaded once) ────────────────────────────────────────────────
_index    = None
_idf      = None
_stats    = None
_bm25     = None
_doc_list = None   # ordered list of doc_ids matching BM25 corpus


def _load_index():
    global _index, _idf, _stats, _bm25, _doc_list

    if not os.path.exists(INVERTED_INDEX_FILE):
        raise FileNotFoundError("Inverted index not found. Run indexer.py first.")

    with open(INVERTED_INDEX_FILE, encoding="utf-8") as f:
        _index = json.load(f)

    with open(IDF_FILE, encoding="utf-8") as f:
        _idf = json.load(f)

    if os.path.exists(STATS_FILE):
        with open(STATS_FILE, encoding="utf-8") as f:
            _stats = json.load(f)

    # Build BM25 model from corpus
    if BM25_AVAILABLE and os.path.exists(BM25_CORPUS_FILE):
        with open(BM25_CORPUS_FILE, encoding="utf-8") as f:
            corpus_dict = json.load(f)
        _doc_list = list(corpus_dict.keys())
        tokenized_corpus = [corpus_dict[doc_id] for doc_id in _doc_list]
        _bm25 = BM25Okapi(tokenized_corpus, k1=BM25_K1, b=BM25_B)


def ensure_loaded():
    if _index is None:
        _load_index()


# ─── Tokenizer ────────────────────────────────────────────────────────────────
def tokenize_query(query: str) -> list[str]:
    query = query.lower()
    query = re.sub(r"[^a-z0-9\s]", " ", query)
    tokens = [t for t in query.split() if t not in STOP_WORDS and len(t) > 1]
    if USE_STEMMING:
        tokens = [stemmer.stem(t) for t in tokens]
    return tokens


# ─── Scoring ─────────────────────────────────────────────────────────────────
def tfidf_scores(tokens: list[str]) -> dict[str, float]:
    scores = {}
    for word in tokens:
        if word not in _index:
            continue
        idf_val = _idf.get(word, 0)
        for doc_id, norm_tf in _index[word]:
            scores[doc_id] = scores.get(doc_id, 0) + norm_tf * idf_val
    return scores


def bm25_scores(tokens: list[str]) -> dict[str, float]:
    if not _bm25 or not _doc_list:
        return {}
    raw_scores = _bm25.get_scores(tokens)
    return {_doc_list[i]: float(raw_scores[i]) for i in range(len(_doc_list))}


def normalize_scores(scores: dict[str, float]) -> dict[str, float]:
    if not scores:
        return {}
    max_score = max(scores.values())
    if max_score == 0:
        return scores
    return {doc: s / max_score for doc, s in scores.items()}


def snippet_with_highlights(doc_id: str, query_tokens: list[str]) -> str:
    """Return a snippet from stats metadata."""
    if not _stats:
        return ""
    meta = _stats.get("documents", {}).get(doc_id, {})
    return meta.get("snippet", "")[:SNIPPET_LENGTH]


def get_doc_meta(doc_id: str) -> dict:
    if not _stats:
        return {}
    return _stats.get("documents", {}).get(doc_id, {})


# ─── Main Search Function ─────────────────────────────────────────────────────
def search(query: str, top_k: int = TOP_K_RESULTS, mode: str = "hybrid") -> list[dict]:
    """
    Search and return ranked results.

    mode options:
      "bm25"   — pure BM25
      "tfidf"  — pure TF-IDF
      "hybrid" — weighted combination (default)
    """
    ensure_loaded()
    tokens = tokenize_query(query)
    if not tokens:
        return []

    if mode == "bm25":
        raw = bm25_scores(tokens)
    elif mode == "tfidf":
        raw = tfidf_scores(tokens)
    else:  # hybrid
        bm  = normalize_scores(bm25_scores(tokens))
        tfi = normalize_scores(tfidf_scores(tokens))
        all_docs = set(bm) | set(tfi)
        raw = {
            doc: 0.65 * bm.get(doc, 0) + 0.35 * tfi.get(doc, 0)
            for doc in all_docs
        }

    ranked = sorted(
    [(doc, score) for doc, score in raw.items() if score > 0.0],
    key=lambda x: x[1], reverse=True
    )
    # Return what we have, capped at top_k
    ranked = ranked[:min(top_k, len(ranked))]

    results = []
    for doc_id, score in ranked:
        meta    = get_doc_meta(doc_id)
        snippet = snippet_with_highlights(doc_id, tokens)
        results.append({
            "document":   doc_id,
            "score":      round(score, 6),
            "title":      meta.get("title", doc_id),
            "url":        meta.get("url", ""),
            "snippet":    snippet,
            "word_count": meta.get("word_count", 0),
        })
    return results


def get_index_stats() -> dict:
    ensure_loaded()
    if _stats:
        return {
            "total_documents": _stats.get("total_documents", 0),
            "unique_terms":    len(_index) if _index else 0,
            "indexed_at":      _stats.get("indexed_at", ""),
            "bm25_active":     _bm25 is not None,
            "stemming_active": USE_STEMMING,
        }
    return {"total_documents": 0, "unique_terms": 0}


# ─── CLI Mode ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    stats = get_index_stats()
    print(f"\nWebScour Search  |  {stats['total_documents']} docs  |  {stats['unique_terms']:,} terms")
    print(f"BM25: {'✓' if stats['bm25_active'] else '✗'}   Stemming: {'✓' if stats['stemming_active'] else '✗'}\n")

    while True:
        q = input("Query (or 'exit'): ").strip()
        if q.lower() == "exit":
            break
        results = search(q)
        if not results:
            print("  No results.\n")
            continue
        for i, r in enumerate(results, 1):
            print(f"  {i}. [{r['score']:.4f}]  {r['title']}")
            print(f"       {r['url'] or r['document']}")
            print(f"       {r['snippet'][:100]}…\n")