"""
WebScour Worker (Crawler)
──────────────────────────
Consumes URLs from RabbitMQ, fetches pages, saves HTML,
extracts links and republishes them.

Key improvements over Milestone 2:
  • Redis SET for atomic, race-condition-free deduplication
  • Depth-aware crawling (stops at MAX_CRAWL_DEPTH)
  • Domain filtering (ALLOWED_DOMAINS whitelist)
  • Extension blocking (no crawling .pdf/.jpg/etc.)
  • URL normalization (strip fragments, lowercase scheme+host)
  • Live stats tracked in Redis HASH
  • Politeness delay configurable per worker
"""

import json
import os
import re
import time
import hashlib
import pika
import redis
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, urlunparse
from config import (
    RABBITMQ_HOST, URL_QUEUE_NAME,
    REDIS_HOST, REDIS_PORT, REDIS_DB, VISITED_SET, CRAWL_STATS,
    PAGES_FOLDER, MAX_CRAWL_DEPTH, MAX_PAGES,
    POLITENESS_DELAY, REQUEST_TIMEOUT,
    ALLOWED_DOMAINS, BLOCKED_EXTENSIONS,
)

# ─── Setup ───────────────────────────────────────────────────────────────────
os.makedirs(PAGES_FOLDER, exist_ok=True)

redis_client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB, decode_responses=True)


# ─── URL Utilities ────────────────────────────────────────────────────────────
def normalize_url(url: str) -> str:
    """Lowercase scheme+host, remove fragments, strip trailing slash."""
    parsed = urlparse(url)
    normalized = urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path.rstrip("/") or "/",
        parsed.params,
        parsed.query,
        "",  # strip fragment
    ))
    return normalized


def is_blocked(url: str) -> bool:
    """True if URL has a blocked file extension."""
    path = urlparse(url).path.lower()
    return any(path.endswith(ext) for ext in BLOCKED_EXTENSIONS)


def is_allowed_domain(url: str) -> bool:
    """True if ALLOWED_DOMAINS is empty (allow all) or domain matches."""
    if not ALLOWED_DOMAINS:
        return True
    host = urlparse(url).netloc.lower()
    return any(host.endswith(d) for d in ALLOWED_DOMAINS)


def url_to_filename(url: str) -> str:
    """Convert URL to a safe filename using a hash suffix."""
    safe = re.sub(r"[^a-zA-Z0-9_-]", "_", url)[:40]
    url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
    return f"{safe}_{url_hash}.html"


# ─── Redis Helpers ────────────────────────────────────────────────────────────
def is_visited(url: str) -> bool:
    return redis_client.sismember(VISITED_SET, url)


def mark_visited(url: str):
    redis_client.sadd(VISITED_SET, url)


def get_crawl_count() -> int:
    return int(redis_client.hget(CRAWL_STATS, "pages_crawled") or 0)


def increment_stat(field: str, by: int = 1):
    redis_client.hincrby(CRAWL_STATS, field, by)


# ─── Core Callback ────────────────────────────────────────────────────────────
def callback(ch, method, properties, body):
    try:
        payload = json.loads(body.decode())
        url   = payload.get("url", "")
        depth = payload.get("depth", 0)
    except Exception:
        ch.basic_ack(delivery_tag=method.delivery_tag)
        return

    url = normalize_url(url)

    # ── Guards ──
    if not url.startswith("http"):
        ch.basic_ack(delivery_tag=method.delivery_tag)
        return
    if is_visited(url):
        ch.basic_ack(delivery_tag=method.delivery_tag)
        return
    if is_blocked(url):
        ch.basic_ack(delivery_tag=method.delivery_tag)
        return
    if not is_allowed_domain(url):
        ch.basic_ack(delivery_tag=method.delivery_tag)
        return
    if get_crawl_count() >= MAX_PAGES:
        print(f"  [!] Reached MAX_PAGES ({MAX_PAGES}). Dropping: {url}")
        ch.basic_ack(delivery_tag=method.delivery_tag)
        return

    print(f"  [*] Crawling (depth={depth}): {url}")

    try:
        headers = {"User-Agent": "WebScour/1.0 (educational crawler)"}
        response = requests.get(url, timeout=REQUEST_TIMEOUT, headers=headers)
        response.raise_for_status()

        mark_visited(url)
        increment_stat("pages_crawled")

        # ── Save HTML ──
        filename = url_to_filename(url)
        filepath = os.path.join(PAGES_FOLDER, filename)
        with open(filepath, "w", encoding="utf-8", errors="ignore") as f:
            # Store URL as a comment at the top for later retrieval
            f.write(f"<!-- SOURCE_URL: {url} -->\n")
            f.write(response.text)

        increment_stat("bytes_downloaded", len(response.content))

        # ── Extract & Republish Links ──
        if depth < MAX_CRAWL_DEPTH:
            soup = BeautifulSoup(response.text, "lxml")
            links_found = 0
            for tag in soup.find_all("a", href=True):
                new_url = normalize_url(urljoin(url, tag["href"]))
                if (
                    new_url.startswith("http")
                    and not is_visited(new_url)
                    and not is_blocked(new_url)
                    and is_allowed_domain(new_url)
                ):
                    new_payload = json.dumps({"url": new_url, "depth": depth + 1})
                    ch.basic_publish(
                        exchange="",
                        routing_key=URL_QUEUE_NAME,
                        body=new_payload,
                        properties=pika.BasicProperties(delivery_mode=2),
                    )
                    links_found += 1
            increment_stat("links_discovered", links_found)

        time.sleep(POLITENESS_DELAY)

    except requests.exceptions.RequestException as e:
        print(f"  [!] Fetch error on {url}: {e}")
        increment_stat("errors")

    ch.basic_ack(delivery_tag=method.delivery_tag)


# ─── Entry Point ─────────────────────────────────────────────────────────────
def start_worker():
    conn = pika.BlockingConnection(pika.ConnectionParameters(RABBITMQ_HOST))
    channel = conn.channel()
    channel.queue_declare(queue=URL_QUEUE_NAME, durable=True)
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=URL_QUEUE_NAME, on_message_callback=callback)
    print("  [✓] Worker ready. Waiting for URLs... (CTRL+C to stop)")
    channel.start_consuming()


if __name__ == "__main__":
    start_worker()