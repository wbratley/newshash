import logging

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    anthropic_api_key: str = ""
    llm_provider: str = "anthropic"  # "anthropic", "nim" or "deepseek"
    nim_api_key: str = ""
    nim_model: str = "deepseek-ai/deepseek-v4.1-flash"
    nim_base_url: str = "https://integrate.api.nvidia.com/v1"
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-flash"
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_thinking: bool = False
    max_clusters: int = 10
    cluster_similarity_threshold: float = 0.25
    feed_timeout_seconds: int = 10
    archive_days: int = 30
    site_url: str = "https://newshash.com"


settings = Settings()

SOURCES: list[dict] = [
    {
        "outlet": "Morning Star",
        "lean": "left",
        "feed_url": "https://morningstaronline.co.uk/rss.xml",
    },
    {
        "outlet": "The Guardian",
        "lean": "left",
        "feed_url": "https://www.theguardian.com/uk/rss",
    },
    {
        "outlet": "The Mirror",
        "lean": "centre-left",
        "feed_url": "https://www.mirror.co.uk/rss.xml",
    },
    {
        "outlet": "BBC News",
        "lean": "centre-left",
        "feed_url": "http://feeds.bbci.co.uk/news/rss.xml",
    },
    {
        "outlet": "The Independent",
        "lean": "centre-left",
        "feed_url": "https://www.independent.co.uk/news/uk/rss",
    },
    {
        "outlet": "i Paper",
        "lean": "centre",
        "feed_url": "https://inews.co.uk/feed",
    },
    {
        "outlet": "City AM",
        "lean": "centre-right",
        "feed_url": "https://www.cityam.com/feed/",
    },
    {
        "outlet": "Daily Mail",
        "lean": "right",
        "feed_url": "https://www.dailymail.co.uk/articles.rss",
    },
    {
        "outlet": "The Sun",
        "lean": "right",
        "feed_url": "https://www.thesun.co.uk/feed/",
    },
    {
        "outlet": "GB News",
        "lean": "right",
        "feed_url": "https://www.gbnews.com/feeds/news.rss",
    },
]

# --- Source groups -----------------------------------------------------------
# SOURCES above is the UK political spectrum: the daily digest, audit and
# nothing else should change when outlets are added here. newsbox and the
# search script serve extra groups (tech, world) from EXTRA_SOURCES.

EXTRA_SOURCES: list[dict] = [
    {
        "outlet": "BBC Technology",
        "group": "tech",
        "lean": "tech",
        "feed_url": "https://feeds.bbci.co.uk/news/technology/rss.xml",
    },
    {
        "outlet": "The Guardian Tech",
        "group": "tech",
        "lean": "tech",
        "feed_url": "https://www.theguardian.com/uk/technology/rss",
    },
    {
        "outlet": "The Verge AI",
        "group": "tech",
        "lean": "tech",
        "feed_url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    },
    {
        "outlet": "Ars Technica",
        "group": "tech",
        "lean": "tech",
        "feed_url": "https://feeds.arstechnica.com/arstechnica/index",
    },
    {
        "outlet": "Wired",
        "group": "tech",
        "lean": "tech",
        "feed_url": "https://www.wired.com/feed/rss",
    },
    {
        "outlet": "TechCrunch",
        "group": "tech",
        "lean": "tech",
        "feed_url": "https://techcrunch.com/feed/",
    },
    {
        "outlet": "404 Media",
        "group": "tech",
        "lean": "tech",
        "feed_url": "https://www.404media.co/rss/",
    },
    {
        "outlet": "BBC World",
        "group": "world",
        "lean": "world",
        "feed_url": "https://feeds.bbci.co.uk/news/world/rss.xml",
    },
    {
        "outlet": "BBC Business",
        "group": "world",
        "lean": "world",
        "feed_url": "https://feeds.bbci.co.uk/news/business/rss.xml",
    },
    {
        "outlet": "Al Jazeera",
        "group": "world",
        "lean": "world",
        "feed_url": "https://www.aljazeera.com/xml/rss/all.xml",
    },
    {
        "outlet": "NYT World",
        "group": "world",
        "lean": "world",
        "feed_url": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
    },
]

#: Ordered group descriptions served by newsbox (GET /groups) and the search script.
SOURCE_GROUPS: list[dict] = [
    {
        "id": "spectrum",
        "name": "UK political spectrum",
        "description": "Ten UK outlets from the far left to the right; best for UK politics and how the papers frame a story.",
    },
    {
        "id": "tech",
        "name": "Technology",
        "description": "BBC, Guardian and Verge tech desks, Ars Technica, Wired, TechCrunch, 404 Media: AI, software, gadgets, tech companies.",
    },
    {
        "id": "world",
        "name": "World & business",
        "description": "BBC World, BBC Business, Al Jazeera, NYT World: international affairs and markets.",
    },
]


def source_group(source: dict) -> str:
    return source.get("group", "spectrum")


def all_sources() -> list[dict]:
    """Every outlet newsbox/search may serve (spectrum first, then extras)."""
    return SOURCES + EXTRA_SOURCES


def sources_for_group(group: str) -> list[dict]:
    """Outlets of one group; 'all' means every group."""
    if group == "all":
        return all_sources()
    return [s for s in all_sources() if source_group(s) == group]


def group_ids() -> list[str]:
    return [g["id"] for g in SOURCE_GROUPS]
