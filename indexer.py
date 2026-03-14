"""
WebScour Indexer
─────────────────
Transforms crawled HTML pages into searchable structures.

Produces:
  • inverted_index.json  — word → [(doc_id, tf_normalized)]
  • idf.json             — word → IDF value
  • bm25_corpus.json     — tokenized corpus for BM25 ranking
  • stats.json           — index metadata and document registry

Improvements over Milestone 3:
  • Normalized TF (divide by document length)
  • BM25 corpus saved alongside TF-IDF index
  • Source URL extracted from HTML comment and stored per doc
  • Title extraction for richer snippets
  • Per-document metadata (url, title, word_count, snippet)
  • NLTK stemming (PorterStemmer) for better recall
"""

import os
import re
import math
import json
import time
from collections import defaultdict, Counter
from bs4 import BeautifulSoup

try:
    from nltk.stem import PorterStemmer
    import nltk
    nltk.download("punkt", quiet=True)
    stemmer = PorterStemmer()
    USE_STEMMING = True
except ImportError:
    USE_STEMMING = False
    stemmer = None

from config import (
    PAGES_FOLDER, INVERTED_INDEX_FILE, IDF_FILE,
    BM25_CORPUS_FILE, STATS_FILE, STOP_WORDS, SNIPPET_LENGTH,
)

# ─── HTML Parsing ─────────────────────────────────────────────────────────────
def extract_source_url(html: str) -> str:
    """Extract the original URL from the <!-- SOURCE_URL: ... --> comment."""
    match = re.search(r"<!--\s*SOURCE_URL:\s*(.+?)\s*-->", html)
    return match.group(1).strip() if match else ""


def extract_title(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    tag = soup.find("title")
    return tag.get_text(strip=True)[:120] if tag else "Untitled"


def extract_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "head", "meta"]):
        tag.decompose()
    return soup.get_text(separator=" ", strip=True)


def make_snippet(text: str, length: int = SNIPPET_LENGTH) -> str:
    """Return a clean snippet of the document's visible text."""
    clean = " ".join(text.split())
    return clean[:length] + ("…" if len(clean) > length else "")


# ─── Tokenization ─────────────────────────────────────────────────────────────
def tokenize(text: str) -> list[str]:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    tokens = text.split()
    tokens = [t for t in tokens if t not in STOP_WORDS and len(t) > 1]
    if USE_STEMMING:
        tokens = [stemmer.stem(t) for t in tokens]
    return tokens


# ─── Load Documents ───────────────────────────────────────────────────────────
def load_html_files(folder: str) -> dict:
    """Returns {filename: html_content}"""
    docs = {}
    for filename in sorted(os.listdir(folder)):
        if filename.endswith(".html"):
            filepath = os.path.join(folder, filename)
            with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                docs[filename] = f.read()
    return docs


# ─── Index Building ───────────────────────────────────────────────────────────
def build_index(documents: dict):
    inverted_index = defaultdict(list)
    bm25_corpus    = {}        # doc_id → [tokens]  (for BM25)
    doc_metadata   = {}        # doc_id → {url, title, snippet, word_count}

    for doc_id, html in documents.items():
        text   = extract_text(html)
        tokens = tokenize(text)
        tf_raw = Counter(tokens)
        doc_len = len(tokens)

        # Normalized TF
        tf_norm = {term: count / doc_len for term, count in tf_raw.items()} if doc_len else {}

        # Inverted index
        for term, norm_tf in tf_norm.items():
            inverted_index[term].append((doc_id, round(norm_tf, 8)))

        # BM25 corpus (raw token list)
        bm25_corpus[doc_id] = tokens

        # Metadata
        doc_metadata[doc_id] = {
            "url":        extract_source_url(html),
            "title":      extract_title(html),
            "snippet":    make_snippet(text),
            "word_count": doc_len,
        }

    return dict(inverted_index), bm25_corpus, doc_metadata


def compute_idf(inverted_index: dict, total_docs: int) -> dict:
    idf = {}
    for term, postings in inverted_index.items():
        df = len(postings)
        # Smoothed IDF to avoid zero for very common terms
        idf[term] = round(math.log((total_docs + 1) / (df + 1)) + 1, 8)
    return idf


def save_json(data, filepath: str):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    print(f"  [✓] Saved → {filepath}  ({os.path.getsize(filepath) / 1024:.1f} KB)")


# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    start_time = time.time()
    print("\n═══════════════════════════════════════")
    print("  WebScour Indexer")
    print("═══════════════════════════════════════\n")

    print(f"  Loading HTML files from '{PAGES_FOLDER}/'...")
    documents = load_html_files(PAGES_FOLDER)
    total_docs = len(documents)
    print(f"  Documents found: {total_docs}")

    if total_docs == 0:
        print("  [!] No HTML files found. Run the crawler first.")
        return

    print("\n  Building inverted index + BM25 corpus...")
    inverted_index, bm25_corpus, doc_metadata = build_index(documents)
    unique_terms = len(inverted_index)

    print("\n  Computing IDF values...")
    idf = compute_idf(inverted_index, total_docs)

    print("\n  Saving to disk...")
    save_json(inverted_index, INVERTED_INDEX_FILE)
    save_json(idf,            IDF_FILE)
    save_json(bm25_corpus,    BM25_CORPUS_FILE)

    # Stats file (used by the API dashboard)
    stats = {
        "total_documents": total_docs,
        "unique_terms":    unique_terms,
        "indexed_at":      time.strftime("%Y-%m-%d %H:%M:%S"),
        "index_time_sec":  round(time.time() - start_time, 2),
        "documents":       doc_metadata,
    }
    save_json(stats, STATS_FILE)

    # ── Validation Output ──
    elapsed = time.time() - start_time
    print(f"\n═══════════════════════════════════════")
    print(f"  ✓ Documents Indexed : {total_docs}")
    print(f"  ✓ Unique Terms      : {unique_terms:,}")
    print(f"  ✓ Stemming Active   : {USE_STEMMING}")
    print(f"  ✓ Elapsed           : {elapsed:.2f}s")
    print(f"═══════════════════════════════════════\n")

    print("  Sample Inverted Index Entries:")
    for i, (term, postings) in enumerate(inverted_index.items()):
        print(f"    {term!r:20s} → {postings[:3]}")
        if i == 4: break

    print("\n  Sample IDF Values:")
    for i, (term, val) in enumerate(idf.items()):
        print(f"    {term!r:20s} → {val}")
        if i == 4: break


if __name__ == "__main__":
    main()