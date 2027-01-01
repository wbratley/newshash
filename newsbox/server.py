#!/usr/bin/env python3
"""newsbox — LAN service that serves live spectrum-news clusters to llmchat.

Reuses the newshash feed + clustering pipeline: a background thread polls
every outlet's RSS feed (cached [REFRESH_SECONDS] seconds), articles that
cover the same event are clustered (TF-IDF on titles, same as the daily
digest), and requests are served from that cache:

    GET /news?topic=&limit=&hours=&group=
        topic  -> clusters ranked by relevance to the topic (best first)
        (none) -> today's top clusters, largest / most cross-outlet first
        group  -> source group (default "spectrum"; see GET /groups)
        hours  -> look-back window (default 24 for top stories, 168 for a
                  topic search; max MAX_HOURS)
    GET /groups
        the source groups newsbox can serve, with their outlets
    GET /health
        feed status (story count, outlets, cache age)

Response shape:
    {"generated": ..., "topic": ..., "outlets": N, "total_stories": N,
     "clusters": [{"articles": [{"outlet", "lean", "title", "url",
                                  "published", "summary"}]}]}

Articles within a cluster are ordered left -> right (SOURCES order).
LAN-only, no auth, like the SearXNG box. Start/stop: run.sh / stop.sh.
"""

import json
import logging
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import asyncio

from app.config import SOURCE_GROUPS, all_sources, group_ids, sources_for_group
from app.services.clustering import cluster_stories
from app.services.ranking import LEXICAL_MIN_SCORE, rank_clusters
from app.services.rss import RawStory, fetch_all_feeds

logger = logging.getLogger("newsbox")

HOST = "0.0.0.0"
PORT = 8899
REFRESH_SECONDS = 600  # re-poll the feeds at most every 10 minutes
MAX_LIMIT = 10
DEFAULT_LIMIT = 8
DEFAULT_HOURS = 24
MAX_HOURS = 336  # fourteen days: feeds hold their latest N items regardless of age
MAX_ARTICLES_PER_CLUSTER = 8
MAX_SUMMARY_CHARS = 300

_OUTLET_ORDER = {s["outlet"]: i for i, s in enumerate(all_sources())}


class FeedCache:
    """In-memory feed cache refreshed by a background thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stories: list[RawStory] = []
        self._fetched_at: float | None = None
        self._refreshing = False
        threading.Thread(target=self._loop, name="newsbox-feeds", daemon=True).start()

    def _loop(self) -> None:
        while True:
            self._refresh()
            time.sleep(REFRESH_SECONDS)

    def _refresh(self) -> None:
        with self._lock:
            if self._refreshing:
                return
            self._refreshing = True
        try:
            stories = asyncio.run(fetch_all_feeds(all_sources()))
            with self._lock:
                self._stories = stories
                self._fetched_at = time.monotonic()
            logger.info("cache refreshed: %d stories", len(stories))
        except Exception as exc:
            logger.warning("feed refresh failed: %s", exc)
        finally:
            with self._lock:
                self._refreshing = False

    def get(self) -> tuple[list[RawStory], float | None]:
        with self._lock:
            return list(self._stories), self._fetched_at

    def refresh_if_empty(self) -> None:
        """Trigger a refresh when the cache has nothing (e.g. cold start)."""
        stories, _ = self.get()
        if not stories:
            self._refresh()


def _parse_int(params: dict, key: str, default: int) -> int:
    raw = params.get(key, [None])[0]
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def build_news_payload(topic: str, limit: int, hours: int, cache: FeedCache, group: str = "spectrum") -> dict:
    stories, fetched_at = cache.get()
    outlets_in_group = {s["outlet"] for s in sources_for_group(group)}
    stories = [s for s in stories if s["outlet"] in outlets_in_group]
    stories = _filter_recent(stories, hours)
    outlets = {s["outlet"] for s in stories}
    clusters = cluster_stories(stories)
    if topic:
        ranked = rank_clusters(topic, clusters)
        selected = [c for score, c in ranked if score >= LEXICAL_MIN_SCORE][:limit]
    else:
        # cluster_stories already sorts largest / most cross-outlet first.
        selected = clusters[:limit]
    return {
        "generated": _iso(fetched_at),
        "topic": topic or None,
        "group": group,
        "outlets": len(outlets),
        "total_stories": len(stories),
        "clusters": [_cluster_payload(c) for c in selected],
    }


def _filter_recent(stories: list[RawStory], hours: int) -> list[RawStory]:
    if hours <= 0:
        return list(stories)
    cutoff = time.time() - hours * 3600
    recent = []
    for story in stories:
        ts = story.get("published_ts")
        # Undated stories stay in: dropping them would silently shrink the
        # coverage of feeds that don't publish timestamps.
        if ts is None or ts >= cutoff:
            recent.append(story)
    return recent


def _cluster_payload(cluster: list[RawStory]) -> dict:
    ordered = sorted(cluster, key=lambda s: _OUTLET_ORDER.get(s["outlet"], 99))
    articles = []
    for story in ordered[:MAX_ARTICLES_PER_CLUSTER]:
        summary = story["summary"]
        if len(summary) > MAX_SUMMARY_CHARS:
            summary = summary[:MAX_SUMMARY_CHARS]
        articles.append(
            {
                "outlet": story["outlet"],
                "lean": story["lean"],
                "title": story["title"],
                "url": story["url"],
                "published": story["published"],
                "summary": summary or None,
            }
        )
    return {"articles": articles}


def _iso(monotonic_ts: float | None) -> str | None:
    if monotonic_ts is None:
        return None
    return datetime.now(timezone.utc).isoformat()


class Handler(BaseHTTPRequestHandler):
    cache = FeedCache()

    def do_GET(self) -> None:  # noqa: N802 (http.server naming)
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._health()
        elif parsed.path == "/groups":
            self._groups()
        elif parsed.path == "/news":
            self._news(parse_qs(parsed.query))
        else:
            self._send(404, {"error": "not found"})

    def _news(self, params: dict) -> None:
        topic = (params.get("topic", [""])[0] or "").strip()
        group = (params.get("group", ["spectrum"])[0] or "spectrum").strip()
        if group not in (*group_ids(), "all"):
            self._send(400, {"error": f"unknown group {group!r}", "groups": group_ids()})
            return
        limit = min(MAX_LIMIT, max(1, _parse_int(params, "limit", DEFAULT_LIMIT)))
        # "Today's top stories" wants a tight window; a topic search does not
        # (a story from two days ago is still the story), so it defaults to
        # the maximum unless the client asks for a specific window.
        default_hours = MAX_HOURS if topic else DEFAULT_HOURS
        hours = min(MAX_HOURS, max(0, _parse_int(params, "hours", default_hours)))
        self.cache.refresh_if_empty()
        stories, _ = self.cache.get()
        if not stories:
            self._send(503, {"error": "no feeds available yet (first fetch still running)"})
            return
        self._send(200, build_news_payload(topic, limit, hours, self.cache, group))

    def _groups(self) -> None:
        self._send(
            200,
            {
                "groups": [
                    {
                        "id": g["id"],
                        "name": g["name"],
                        "description": g["description"],
                        "outlets": [s["outlet"] for s in sources_for_group(g["id"])],
                    }
                    for g in SOURCE_GROUPS
                ]
            },
        )

    def _health(self) -> None:
        stories, fetched_at = self.cache.get()
        age = (
            round(time.monotonic() - fetched_at, 1)
            if fetched_at is not None
            else None
        )
        self._send(
            200,
            {
                "ok": bool(stories),
                "stories": len(stories),
                "outlets": len({s["outlet"] for s in stories}),
                "age_seconds": age,
                "sources": [s["outlet"] for s in all_sources()],
            },
        )

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args) -> None:  # quiet per-request logging
        logger.info(fmt, *args)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    logger.info("newsbox serving on %s:%d (%d outlets)", HOST, PORT, len(all_sources()))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
