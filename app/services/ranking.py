"""Lexical cluster ranking, shared by the newsbox service and scripts/search_news.py."""

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.rss import RawStory

#: Relevance floor below which a cluster is not considered a match.
LEXICAL_MIN_SCORE = 0.05

#: Fraction of the topic's content words that must appear in a cluster's
#: titles + summaries for it to count as a match at all. Cosine alone is
#: too permissive: a 3-word topic against a multi-KB body scores ~0.05-0.10
#: whether or not the story is about it, so "social media ban" returned
#: Bam Margera and Katie Price stories that merely contain "social media".
#: With coverage gating, an unrelated store yields no clusters (the client
#: then says so) instead of the least-unrelated ones.
TOPIC_MIN_COVERAGE = 0.7


def required_coverage(words: set[str]) -> float:
    """Short topics must match every content word ("social media ban" must not
    match "social media scandal"); longer ones may miss 30%."""
    return 1.0 if len(words) <= 3 else TOPIC_MIN_COVERAGE

_STOP_WORDS = set(__import__("sklearn").feature_extraction.text.ENGLISH_STOP_WORDS)
_WORD = __import__("re").compile(r"[a-z]{3,}")


def topic_words(topic: str) -> set[str]:
    """Content words of a topic (lower-cased, stop words dropped)."""
    return {w for w in _WORD.findall(topic.lower()) if w not in _STOP_WORDS}


def topic_coverage(topic: str, cluster: list[RawStory]) -> float:
    """Share of the topic's content words present in the cluster's titles and
    summaries (not full bodies: a match buried in 10 KB of text is not a
    story about the topic). 1.0 when the topic has no content words."""
    words = topic_words(topic)
    if not words:
        return 1.0
    text = " ".join(f"{s['title']} {s['summary'] or ''}".lower() for s in cluster)
    present = sum(1 for w in words if w in text)
    return present / len(words)


def cluster_text(cluster: list[RawStory]) -> str:
    """One search document per cluster: headlines, feed summaries, and any
    full text the feed already provided (no extra scraping)."""
    parts: list[str] = []
    for story in cluster:
        parts.append(story["title"])
        if story["summary"]:
            parts.append(story["summary"])
        if story["body"]:
            parts.append(story["body"])
    return " ".join(parts)


def rank_clusters(topic: str, clusters: list[list[RawStory]]) -> list[tuple[float, list[RawStory]]]:
    """Clusters sorted by TF-IDF cosine similarity to the topic, best first."""
    if not clusters:
        return []
    vectorizer = TfidfVectorizer(stop_words="english")
    matrix = vectorizer.fit_transform([topic] + [cluster_text(c) for c in clusters])
    scores = cosine_similarity(matrix[0:1], matrix[1:])[0]
    # Gate by topic-word coverage: below the threshold a cluster is not a
    # match whatever its cosine says (score 0 < LEXICAL_MIN_SCORE).
    required = required_coverage(topic_words(topic))
    gated = [score if topic_coverage(topic, cluster) >= required else 0.0 for score, cluster in zip(scores, clusters)]
    return sorted(zip(gated, clusters), key=lambda pair: pair[0], reverse=True)
