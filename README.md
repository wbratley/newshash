# Newshash

Fetches RSS feeds from 10 UK news outlets across the political spectrum, clusters stories that cover the same event, then writes an unbiased summary and analyses how each outlet frames the story differently.

New stories are generated once per day

## Sources

| Outlet | Lean |
|---|---|
| The Guardian | left |
| BBC News | centre-left |
| The Independent | centre-left |
| Reuters UK | centre |
| i Paper | centre |
| The Times | centre-right |
| The Telegraph | centre-right |
| Daily Mail | right |
| Daily Express | right |
| The Spectator | right |

## Searching the feeds (local)

Ad-hoc search across all live feeds — no server, no API keys:

```bash
python scripts/search_news.py "your topic" [--limit 10] [--semantic]
python scripts/search_news.py "your topic" --by-outlet
```

Fetches every feed, clusters articles that cover the same event, then prints
the clusters most related to the topic (headlines, outlets, links), best first.

`--by-outlet` regroups the matched set per outlet instead: what each paper is
reporting on the topic, left → right, including outlets with no matching
coverage (absence is signal too). `--max-per-outlet` caps headlines per outlet.

Two ranking modes — pick by topic type:

- **default (lexical)**: best for specific phrases (e.g. `dwp cyber incident`).
  Matches articles that share the topic's words.
- **`--semantic`**: best for broad or conceptual topics (e.g. `politics`).
  Matches by meaning using a small local embedding model
  (`sentence-transformers`, no API key). Weaker on exact phrases, where a
  polysemous word can pull in off-topic stories.

`--limit` caps the number of groups (default 10); `--min-score` is the
relevance floor (default 0.05 lexical, 0.22 semantic).

### Source groups

Outlets come in groups — `spectrum` (the ten UK papers, the default), `tech`
(BBC Technology, Guardian Tech, The Verge AI, Ars Technica, Wired, TechCrunch, 404
Media) and `world` (BBC World, BBC
Business, Al Jazeera, NYT World). `--group tech` searches a group, `--group
all` everything. The daily digest only ever uses `spectrum`.

```bash
python scripts/search_news.py "Anthropic" --group tech
```

### newsbox (local service)

`newsbox/server.py` serves the same clustered feeds over HTTP for LAN clients
(llmchat's news tool). `newsbox/run.sh` / `stop.sh` manage it; log in
`newsbox/newsbox.log`.

- `GET /news?topic=&limit=&hours=&group=` — clusters ranked by relevance to
  the topic, or today's top clusters without one. `group` defaults to
  `spectrum`; `hours` defaults to 24 for top stories and 336 (14 days) for a topic
  search — feeds hold their latest N items regardless of age.
- `GET /groups` — the groups and their outlets.
- `GET /health` — story count, outlets, cache age.

