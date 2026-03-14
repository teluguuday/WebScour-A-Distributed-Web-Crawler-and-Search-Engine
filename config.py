"""
WebScour Configuration
Central config for all modules — edit here, reflects everywhere.
"""

# ─── Folders & Files ────────────────────────────────────────────────────────
PAGES_FOLDER        = "pages"
INVERTED_INDEX_FILE = "inverted_index.json"
IDF_FILE            = "idf.json"
BM25_CORPUS_FILE    = "bm25_corpus.json"
STATS_FILE          = "stats.json"

# ─── RabbitMQ ────────────────────────────────────────────────────────────────
RABBITMQ_HOST  = "localhost"
URL_QUEUE_NAME = "url_queue"

# ─── Redis ───────────────────────────────────────────────────────────────────
REDIS_HOST     = "localhost"
REDIS_PORT     = 6379
REDIS_DB       = 0
VISITED_SET    = "webscour:visited"          # Redis SET key for deduplication
CRAWL_STATS    = "webscour:stats"            # Redis HASH for live crawler stats

# ─── Crawler ─────────────────────────────────────────────────────────────────
MAX_CRAWL_DEPTH   = 3                        # Max link hops from seed
MAX_PAGES         = 500                      # Hard stop after N pages
POLITENESS_DELAY  = 0.5                      # Seconds between requests per worker
REQUEST_TIMEOUT   = 8                        # HTTP timeout in seconds
ALLOWED_DOMAINS   = []                       # Empty = allow all; set to restrict
BLOCKED_EXTENSIONS = [
    ".pdf", ".jpg", ".jpeg", ".png", ".gif",
    ".mp4", ".zip", ".exe", ".css", ".js"
]

# ─── Indexer ─────────────────────────────────────────────────────────────────
STOP_WORDS = {
    "is", "the", "and", "a", "an", "in", "on", "of", "to", "for",
    "with", "at", "by", "from", "as", "it", "its", "be", "was",
    "are", "were", "has", "have", "had", "that", "this", "these",
    "those", "will", "would", "could", "should", "may", "might",
    "do", "does", "did", "but", "or", "nor", "so", "yet", "both",
    "either", "not", "no", "can", "all", "any", "each", "more",
    "most", "other", "such", "than", "then", "there", "their",
    "they", "them", "we", "our", "you", "your", "he", "she", "his",
    "her", "my", "me", "i", "if", "up", "out", "about", "into",
    "through", "during", "before", "after", "above", "below",
    "between", "through", "also", "just", "over", "same"
}

# ─── Search ──────────────────────────────────────────────────────────────────
TOP_K_RESULTS    = 10
SNIPPET_LENGTH   = 200                       # Characters per result snippet
BM25_K1          = 1.5                       # BM25 term saturation parameter
BM25_B           = 0.75                      # BM25 length normalization

# ─── API ─────────────────────────────────────────────────────────────────────
API_HOST = "0.0.0.0"
API_PORT = 8000