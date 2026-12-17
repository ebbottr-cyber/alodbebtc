from datetime import UTC
from email.utils import parsedate_to_datetime
from threading import Lock
from time import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

SOURCES = {
    "CoinDesk": ("https://www.coindesk.com/arc/outboundfeeds/rss/", "coindesk.com"),
    "Decrypt": ("https://decrypt.co/feed", "decrypt.co"),
}
REFRESH_SECONDS = 300


def parse_feed(raw, source, domain, now):
    if b"<!DOCTYPE" in raw.upper() or b"\x00" in raw:
        raise ValueError("Unsupported RSS document")
    channel = ElementTree.fromstring(raw).find("channel")
    if channel is None:
        raise ValueError("RSS channel missing")
    items = []
    for entry in channel.findall("item")[:40]:
        title = " ".join(entry.findtext("title", "").split())[:250]
        link = entry.findtext("link", "").strip()
        try:
            url = urlsplit(link)
            if (not title or url.scheme != "https" or url.username or url.password
                    or not (url.hostname == domain or url.hostname == f"www.{domain}")):
                continue
            published = parsedate_to_datetime(entry.findtext("pubDate", ""))
            if published.tzinfo is None:
                published = published.replace(tzinfo=UTC)
            stamp = int(published.timestamp())
        except (ValueError, TypeError, OverflowError):
            continue
        if 0 <= now - stamp <= 7 * 86400:
            items.append({"source": source, "title": title, "url": link, "published": stamp})
    return items


class News:
    def __init__(self):
        self.lock = Lock()
        self.cache = {name: {"status": "Bekleniyor", "checked": None, "items": []} for name in SOURCES}

    def refresh(self):
        for source, (url, domain) in SOURCES.items():
            try:
                request = Request(url, headers={"User-Agent": "ALODBEBTC RSS/2.2", "Accept": "application/rss+xml"})
                with urlopen(request, timeout=6) as response:
                    raw = response.read(1_000_001)
                if len(raw) > 1_000_000:
                    raise ValueError("RSS response too large")
                now = int(time())
                items = parse_feed(raw, source, domain, now)
                with self.lock:
                    self.cache[source] = {"status": "Güncel", "checked": now, "items": items}
            except (OSError, ValueError, ElementTree.ParseError):
                with self.lock:
                    self.cache[source] = {**self.cache[source], "status": "Kaynağa ulaşılamadı"}

    def run(self, stop):
        while not stop.is_set():
            self.refresh()
            stop.wait(REFRESH_SECONDS)

    def snapshot(self):
        with self.lock:
            news = [item for record in self.cache.values() for item in record["items"]]
            sources = [{"name": source, "status": record["status"], "checked": record["checked"]}
                       for source, record in self.cache.items()]
        cutoff = int(time()) - 7 * 86400
        unique = {item["url"]: item for item in news if item["published"] >= cutoff}
        return {"items": sorted(unique.values(), key=lambda item: item["published"], reverse=True)[:35],
                "sources": sources}
