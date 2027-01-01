import asyncio
import calendar
import logging
from typing import NotRequired, TypedDict

import feedparser
import httpx

from app.config import SOURCES, settings

logger = logging.getLogger(__name__)


class RawStory(TypedDict):
    outlet: str
    lean: str
    title: str
    summary: str
    url: str
    published: str | None
    body: str  # scraped article text; empty until filled by scraper
    published_ts: NotRequired[float | None]  # epoch of `published`; None if the feed gave none


async def _fetch_feed(client: httpx.AsyncClient, source: dict) -> list[RawStory]:
    try:
        response = await client.get(
            source["feed_url"],
            timeout=settings.feed_timeout_seconds,
            follow_redirects=True,
        )
        response.raise_for_status()
        feed = feedparser.parse(response.text)
        stories: list[RawStory] = []
        for entry in feed.entries:
            title = entry.get("title", "").strip()
            if not title:
                continue
            feed_body = _content_encoded(entry)
            stories.append(
                RawStory(
                    outlet=source["outlet"],
                    lean=source["lean"],
                    title=title,
                    summary=_clean_summary(entry.get("summary", "")),
                    url=entry.get("link", ""),
                    published=entry.get("published", None),
                    body=feed_body,
                    published_ts=_published_ts(entry),
                )
            )
        logger.info("Fetched %d stories from %s", len(stories), source["outlet"])
        return stories
    except Exception as exc:
        logger.warning("Failed to fetch %s: %s", source["outlet"], exc)
        return []


def _published_ts(entry) -> float | None:
    """Epoch seconds of the feed's published date, or None if absent."""
    parsed = entry.get("published_parsed")
    return calendar.timegm(parsed) if parsed else None


def _clean_summary(raw: str) -> str:
    """Strip HTML tags from feed summaries."""
    import re
    return re.sub(r"<[^>]+>", "", raw).strip()


def _content_encoded(entry) -> str:
    """Extract full article text from <content:encoded> if substantially longer than a snippet."""
    import re
    for content in entry.get("content", []):
        val = content.get("value", "")
        if val:
            text = re.sub(r"<[^>]+>", "", val).strip()
            if len(text) >= 500:
                return text
    return ""


async def fetch_all_feeds(sources: list[dict] | None = None) -> list[RawStory]:
    """Fetch every feed. Defaults to the political spectrum (the digest's
    sources); newsbox/search pass a group's outlets or all_sources()."""
    sources = SOURCES if sources is None else sources
    async with httpx.AsyncClient(
        headers={"User-Agent": "Newshash/1.0 RSS reader"},
        follow_redirects=True,  # several feeds (Guardian sections, TechCrunch) redirect
    ) as client:
        results = await asyncio.gather(
            *[_fetch_feed(client, source) for source in sources]
        )
    stories: list[RawStory] = []
    for batch in results:
        stories.extend(batch)
    logger.info("Total stories fetched: %d", len(stories))
    return stories
