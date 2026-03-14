# ◈ WebScour v2.0
### Distributed Web Crawler & BM25/TF-IDF Search Engine

---

## Architecture

```
[Seeds]
   ↓
[producer.py]  ──→  RabbitMQ (url_queue)
                         ↓
              [worker.py × N]  ──→  Redis (dedup)  ──→  pages/*.html
                                                              ↓
                                                       [indexer.py]
                                                              ↓
                                              inverted_index.json + idf.json
                                              bm25_corpus.json + stats.json
                                                              ↓
                                                       [api.py / FastAPI]
                                                              ↓
                                                         [ui.html]
```

---

## What's New in v2.0

| Feature | v1 | v2 |
|---|---|---|
| Deduplication | flat file (race conditions) | Redis SET (atomic) |
| Ranking | TF × IDF | **BM25 + TF-IDF hybrid** |
| TF normalization | raw count | normalized by doc length |
| Stemming | ❌ | ✅ NLTK PorterStemmer |
| Snippets | ❌ | ✅ per result |
| Result metadata | doc_id + score | title, url, snippet, word_count |
| Depth limiting | ❌ | ✅ MAX_CRAWL_DEPTH = 3 |
| Domain filtering | ❌ | ✅ ALLOWED_DOMAINS whitelist |
| Extension blocking | ❌ | ✅ .pdf/.jpg/etc blocked |
| URL normalization | ❌ | ✅ fragments stripped, scheme lowercased |
| CORS | ❌ | ✅ |
| Index loaded per-query | ❌ (reload every time) | ✅ loaded once at startup |
| Live stats | ❌ | ✅ Redis HASH + /stats API |
| Docker support | ❌ | ✅ docker-compose.yml |

---

## Quick Start

### Option A: Docker (recommended)

```bash
docker compose up --build
# Scale workers:
docker compose up --scale worker=4
```

### Option B: Local

**1. Start services**
```bash
# RabbitMQ
brew install rabbitmq && brew services start rabbitmq
# Redis
brew install redis && brew services start redis
# (Ubuntu)
sudo apt install rabbitmq-server redis-server
```

**2. Install Python deps**
```bash
pip install -r requirements.txt
```

**3. Seed URLs and start crawler**
```bash
python producer.py          # publish seed URLs
python worker.py            # start a worker (open multiple terminals)
```

**4. Index crawled pages**
```bash
python indexer.py
```

**5. Start search API**
```bash
uvicorn api:app --reload
```

**6. Open UI**
```
Open ui.html in your browser
```

---

## Configuration

All settings are in `config.py`:

```python
MAX_CRAWL_DEPTH  = 3       # Stop after N link hops
MAX_PAGES        = 500     # Hard cap on total pages
ALLOWED_DOMAINS  = []      # Empty = allow all
POLITENESS_DELAY = 0.5     # Seconds between requests
```

---

## API Endpoints

| Endpoint | Params | Description |
|---|---|---|
| `GET /search` | `q`, `top_k`, `mode` | Search (mode: hybrid/bm25/tfidf) |
| `GET /stats` | — | Index + crawler live stats |
| `GET /health` | — | Health check |
| `GET /docs` | — | Auto-generated Swagger UI |

---

## Project Structure

```
webscour/
├── config.py          ← Central configuration
├── producer.py        ← Seeds RabbitMQ with URLs
├── worker.py          ← Crawler consumer (run multiple)
├── indexer.py         ← Builds inverted index + BM25 corpus
├── search_engine.py   ← BM25 + TF-IDF hybrid ranking
├── api.py             ← FastAPI REST interface
├── ui.html            ← Dashboard frontend
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── .gitignore
```

---

## Where to Deploy

- **Internal knowledge base** — crawl Confluence/wikis
- **Research paper search** — crawl academic domains
- **News aggregator** — crawl news sites, search by topic
- **E-commerce price tracker** — crawl product pages
- **Legal document search** — crawl court rulings and laws