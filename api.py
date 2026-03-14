"""
WebScour API
─────────────
FastAPI backend exposing search, stats, and crawler monitoring.

Endpoints:
  GET /search?q=...&top_k=10&mode=hybrid  — ranked search results
  GET /stats                              — index + crawler live stats
  GET /health                             — health check

Improvements over Milestone 4:
  • CORS properly configured
  • Index loaded once at startup (lifespan event)
  • /stats endpoint for dashboard
  • mode parameter (bm25 / tfidf / hybrid)
  • top_k parameter
  • Structured response models
"""

from contextlib import asynccontextmanager
from typing import Optional, Literal
import redis as redis_lib

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from search_engine import search, get_index_stats, ensure_loaded
from config import REDIS_HOST, REDIS_PORT, REDIS_DB, CRAWL_STATS
from fastapi.responses import FileResponse


# ─── Lifespan ─────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load index once at startup instead of per-request."""
    try:
        ensure_loaded()
        print("  [✓] Search index loaded into memory.")
    except FileNotFoundError as e:
        print(f"  [!] Warning: {e}")
    yield


# ─── App Setup ────────────────────────────────────────────────────────────────
app = FastAPI(
    title="WebScour Search API",
    description="Distributed web crawler and BM25/TF-IDF search engine",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],    # Tighten in production
    allow_methods=["GET"],
    allow_headers=["*"],
)


# ─── Response Models ──────────────────────────────────────────────────────────
class SearchResult(BaseModel):
    document:   str
    score:      float
    title:      str
    url:        str
    snippet:    str
    word_count: int

class SearchResponse(BaseModel):
    query:   str
    mode:    str
    count:   int
    results: list[SearchResult]

class StatsResponse(BaseModel):
    index: dict
    crawler: dict


# ─── Redis Helper ─────────────────────────────────────────────────────────────
def get_crawler_stats() -> dict:
    try:
        r = redis_lib.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB, decode_responses=True)
        raw = r.hgetall(CRAWL_STATS)
        visited = r.scard("webscour:visited")
        return {
            "pages_crawled":    int(raw.get("pages_crawled", 0)),
            "links_discovered": int(raw.get("links_discovered", 0)),
            "errors":           int(raw.get("errors", 0)),
            "bytes_downloaded": int(raw.get("bytes_downloaded", 0)),
            "unique_urls_seen": visited,
        }
    except Exception:
        return {"pages_crawled": 0, "links_discovered": 0, "errors": 0,
                "bytes_downloaded": 0, "unique_urls_seen": 0}



# HOME PAGE
@app.get("/")
def serve_ui():
    return FileResponse("ui.html")

# ─── Endpoints ────────────────────────────────────────────────────────────────
@app.get("/search", response_model=SearchResponse)
def search_endpoint(
    q:      str = Query(..., min_length=1, description="Search query"),
    top_k:  int = Query(10, ge=1, description="Number of results"),
    mode:   Literal["hybrid", "bm25", "tfidf"] = Query("hybrid"),
):
    results = search(q, top_k=top_k, mode=mode)
    return SearchResponse(
        query=q,
        mode=mode,
        count=len(results),
        results=[SearchResult(**r) for r in results],
    )


@app.get("/stats", response_model=StatsResponse)
def stats_endpoint():
    return StatsResponse(
        index=get_index_stats(),
        crawler=get_crawler_stats(),
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "WebScour API v2"}