"""
WebScour Producer
─────────────────
Seeds the RabbitMQ URL queue with starting URLs.
Each message is a JSON payload carrying the URL + crawl depth.
"""

import json
import pika
from config import RABBITMQ_HOST, URL_QUEUE_NAME


def publish_url(channel, url: str, depth: int = 0):
    """Publish a single URL with its depth metadata."""
    payload = json.dumps({"url": url, "depth": depth})
    channel.basic_publish(
        exchange="",
        routing_key=URL_QUEUE_NAME,
        body=payload,
        properties=pika.BasicProperties(delivery_mode=2),  # persistent
    )
    print(f"  [→] Seeded: {url}  (depth={depth})")


def start_producer(seed_urls: list[str]):
    connection = pika.BlockingConnection(pika.ConnectionParameters(RABBITMQ_HOST))
    channel = connection.channel()

    channel.queue_declare(queue=URL_QUEUE_NAME, durable=True)

    for url in seed_urls:
        publish_url(channel, url, depth=0)

    connection.close()
    print(f"\n  [✓] {len(seed_urls)} seed URL(s) published to '{URL_QUEUE_NAME}'")


if __name__ == "__main__":
    seeds = [
        "https://en.wikipedia.org/wiki/Web_crawler",
        "https://en.wikipedia.org/wiki/Search_engine",
        "https://en.wikipedia.org/wiki/Information_retrieval",
    ]
    start_producer(seeds)