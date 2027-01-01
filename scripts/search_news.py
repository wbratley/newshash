#!/usr/bin/env python3
"""Search the live news feeds for article groups related to a topic.

Fetches all feeds, clusters articles that cover the same event (same
clustering as the daily digest), then ranks the clusters by relevance to
the given topic and prints the best matches. No LLM involved.

Usage:
    python scripts/search_news.py "your topic" [--limit 10]
    python scripts/search_news.py "your topic" --by-outlet [--max-per-outlet 5]
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import SOURCE_GROUPS, sources_for_group
from app.services.clustering import cluster_stories
from app.services.ranking import cluster_text, rank_clusters
from app.services.rss import RawStory, fetch_all_feeds

_OUTLET_ORDER = {s["outlet"]: i for i, s in enumerate(sources_for_group("all"))}


def _cluster_embed_text(cluster: list[RawStory]) -> str:
    """Shorter document for embedding: titles, trimmed summaries and bodies.

    Bodies can be tens of KB; embedding input is capped so one long article
    can't push out the rest of the cluster's signal.
    """
    parts: list[str] = []
    for story in cluster:
        parts.append(story["title"])
        if story["summary"]:
            parts.append(story["summary"][:300])
        if story["body"]:
            parts.append(story["body"][:400])
        if len(" ".join(parts)) > 1500:
            break
    return " ".join(parts)[:2048]


def rank_clusters_semantic(topic: str, clusters: list[list[RawStory]]) -> list[tuple[float, list[RawStory]]]:
    """Clusters sorted by embedding cosine similarity to the topic, best first.

    Matches by meaning rather than shared words, so broad or conceptual
    topics (e.g. "politics") rank correctly and polysemous words resolve
    in context.
    """
    if not clusters:
        return []
    from app.services.embed import embed

    vectors = embed([topic] + [_cluster_embed_text(c) for c in clusters])
    scores = vectors[1:] @ vectors[0]
    return sorted(zip(scores.tolist(), clusters), key=lambda pair: pair[0], reverse=True)


def print_by_outlet(
    topic: str,
    ranked: list[tuple[float, list[RawStory]]],
    min_score: float,
    max_per_outlet: int,
    sources: list[dict],
) -> None:
    """What each outlet is reporting on the topic.

    Regroups the matched clusters per outlet so every outlet's coverage span
    is visible — including outlets with zero matches (absence is signal too).
    """
    from collections import defaultdict

    by_outlet: dict[str, list[tuple[float, RawStory]]] = defaultdict(list)
    for score, cluster in ranked:
        if score < min_score:
            break
        for story in cluster:
            by_outlet[story["outlet"]].append((score, story))
    for stories in by_outlet.values():
        stories.sort(key=lambda pair: pair[0], reverse=True)

    total_articles = sum(len(v) for v in by_outlet.values())
    print(f"{topic!r} — coverage by outlet")
    print(
        f"{len(by_outlet)}/{len(sources)} outlets reporting, "
        f"{total_articles} matched articles\n"
    )

    for source in sources:  # spectrum sources are ordered left → right
        outlet, lean = source["outlet"], source["lean"]
        stories = by_outlet.get(outlet, [])
        if not stories:
            print(f"{outlet.upper()}  [{lean}]")
            print("    — no matching coverage")
            continue
        print(f"{outlet.upper()}  [{lean}]  — {len(stories)} article(s)")
        for score, story in stories[:max_per_outlet]:
            print(f"    ({score:.2f}) {story['title']}")
        if len(stories) > max_per_outlet:
            print(f"    … and {len(stories) - max_per_outlet} more")


def print_results(
    topic: str,
    ranked: list[tuple[float, list[RawStory]]],
    limit: int,
    min_score: float,
) -> None:
    shown = 0
    for score, cluster in ranked:
        if shown >= limit or score < min_score:
            break
        shown += 1
        stories = sorted(cluster, key=lambda s: _OUTLET_ORDER.get(s["outlet"], 99))
        print(f"#{shown}  (relevance {score:.2f})")
        for story in stories:
            print(f"  {story['outlet']}  [{story['lean']}]")
            print(f"    {story['title']}")
            print(f"    {story['url']}")
        print()
    if shown == 0:
        print(f"No clusters above relevance {min_score} for {topic!r} in today's feeds.")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("topic", nargs="+", help="topic to search for, e.g. rail strikes")
    parser.add_argument("--limit", type=int, default=10, help="max clusters to show (default 10)")
    parser.add_argument(
        "--group",
        default="spectrum",
        help="source group: " + ", ".join(g["id"] for g in SOURCE_GROUPS) + ", or all (default spectrum)",
    )
    parser.add_argument(
        "--semantic",
        action="store_true",
        help="rank by meaning (local embeddings) instead of shared words; "
        "needed for broad topics like 'politics'",
    )
    parser.add_argument(
        "--by-outlet", action="store_true",
        help="regroup matches per outlet: what each paper is reporting on the topic",
    )
    parser.add_argument(
        "--max-per-outlet", type=int, default=5,
        help="in --by-outlet mode, max headlines to show per outlet (default 5)",
    )
    parser.add_argument(
        "--min-score", type=float, default=None,
        help="ignore clusters with relevance below this score "
        "(default: 0.05 lexical, 0.22 semantic)",
    )
    args = parser.parse_args()
    topic = " ".join(args.topic)
    min_score = (
        args.min_score
        if args.min_score is not None
        else (0.22 if args.semantic else 0.05)
    )

    sources = sources_for_group(args.group)
    stories = await fetch_all_feeds(sources)
    if not stories:
        sys.exit("No stories fetched — check the network or the feeds.")

    clusters = cluster_stories(stories)
    ranked = (
        rank_clusters_semantic(topic, clusters)
        if args.semantic
        else rank_clusters(topic, clusters)
    )
    if args.by_outlet:
        print_by_outlet(topic, ranked, min_score, args.max_per_outlet, sources)
    else:
        print_results(topic, ranked, args.limit, min_score)


if __name__ == "__main__":
    asyncio.run(main())
