# Phase 3 — Discovery and trends prototype
27 December 2026 · **CONDITIONAL GO for a local directory pilot; NOT READY for public automated discovery.**

## What runs

- Five bounded adapters (GitHub, HN, npm, PyPI, Hugging Face), isolated from video recognition; scheduler opt-in via DISCOVERY_SOURCES.
- Durable SQLite v3 migration: source status, per-source lease/backoff, runs, review queue, verified records, observations, daily metrics, provenance, FTS5.
- Only exact registry listing paths with nonempty identity and description become public. Registry identity is not a malware or publisher quality audit. HN stories cannot establish an official publisher and are held for review. Unknown price and platform stay unknown.
- Paginated server search and filters, compact card/list view, source evidence, local save/share, related listings by category/tags, category routes, metadata, sitemap (bounded to 40k resource paths), private URLs noindex.
- Separate first-party activity trends and external ranking. Imported catalogue records remain unranked unless a real source observation exists.

## Setup and operation

With the existing terminal stopped (Control-C), use ./Launch.command and open http://127.0.0.1:8787. If a process is already bound and cannot be stopped, run PORT=8790 sh scripts/run.sh from the project root instead. The old port may still serve old backend code. This session could not terminate the older process due to OS permissions; the updated process and browser were verified at port 8790.

First launch migrates the database. In another terminal, import the manually reviewed snapshot (idempotent), inspect sync status, and, only on an authorised network, run a source individually:
```sh
python3 -m scripts.import_reviewed
python3 -m scripts.discover status
python3 -m scripts.discover github
python3 -m scripts.discover review
```
Use --force only for intentional diagnostics. It bypasses due time but not an active lease. To enable automatic refreshes set DISCOVERY_SOURCES=github,hackernews,npm,pypi,huggingface in .env after confirming terms. Stop/start the server to apply it. Default is off. No paid API calls, keys, Docker, or deployment are needed for the directory.

## Pipeline

```mermaid
flowchart TD
  A["Official source adapter"] --> B["Bounded JSON and canonical identity"]
  B --> C{"Publisher listing confirmed?"}
  C -->|No| D["Local review queue"]
  C -->|Yes| E["SQLite record and source evidence"]
  E --> F["FTS search and recency-weighted position"]
  F --> G["Explore and trends UI"]
  H["Existing video finder"] --> I["Reviewed recognition catalogue"]
```

Data from the external directory does not expand the trusted video recognition dictionary automatically. No creator-exclusive DM links can be extracted. The exact Instagram /p/DhcOuINDKQM/ link was tested; HTTP returns needs_input, no resources, analysis_method none. In the browser it opens caption entry. A manually typed Gamma domain produces a real local text match, not analysis of the reel.

## Ranking and search

For a source-specific position p observed age t seconds ago, score = (1/(1+p))/(1+t/window). Out-of-window ranks are NULL. Within the selected source, the score uses only that source; all-source mode takes the highest eligible position score, not a comparison of raw star/download/like counts or evidence of global popularity. A snapshot position is not velocity; daily observations are stored but growth is not yet used. Watchlist and manual records carry no rank. Metric counts and freshness are visible separately. FTS prefix/token OR search with BM25 ranking; fuzzy fallback is a bounded 500-record initial-letter pool when a single token has no hits and no other filters. Alternatives are related listings, not verified substitutes.

## API

- GET /api/discovery?q=python&category=Developer%20Tools&source=github&pricing=Unknown&platform=Web&sort=relevance&days=7&limit=12&offset=0. Parameters optional. Limit capped at 48; offset at 100000; days 1,7,30. Returns records with source_evidence, external_rank (nullable), total, offset, limit, sources with last_success/error/next_run.
- GET /api/discovered/{slug}: verified record only.
- GET /explore, /trending, /trending/{ai|development|games|apps|websites|open-source|design|education}, /resource/{slug}. Local activity remains available via /trending?scope=local.
- All existing analysis/feedback endpoints retained.

## Security

Adapter network requests go only to five hardcoded public hosts over TLS with fixed paths, bounded response sizes and 8-second socket timeout; redirects rejected. No arbitrary discovered links are fetched. Source payloads are treated as data. Browser text nodes escape descriptions; external links use noreferrer/noopener. Review queue not public. Leases persist between workers with conditional updates and bounded backoff; failed syncs can retain earlier partial observations and are visibly failed. Review entries expire after 30 days; daily metrics, run and verification history after 90. Registry records may become stale and remain visible; scheduled revalidation, takedown workflows, license review and malicious-package heuristics are outstanding. No audit of third-party executables. Account sync remains optional and not live tested.

## Evidence

- Existing 56 curated records plus 40 manually researched repository listings, total 96. No 200-record target claim. No live source coverage: all five DNS failed. Sources marked failed in real API and UI. No actual rank data in the dataset.
- 26 Python tests passed, including six new discovery tests using explicit fixtures and temporary SQLite. Existing 20 regression tests retained. JavaScript syntax checked; scripts/check.sh also passed the generated-media frontend HTTP API integration. Live browser verified complete Instagram fallback, text result, directory, trends, and source refresh status. DOM automation dependency jsdom was absent during this run, so the adjusted jsdom suite was not executed.
- Synthetic scale benchmark in research/discovery-scale-results.json: 100, 1k, 10k, 100k generated entries, separate from real DB. For 100k: median page 9.65 ms, filtered page 12.43 ms, rank 29.54 ms, broad token search 191.16 ms; max from 8 queries each 10.61, 13.35, 29.97, 197.59 ms respectively. DB ~76 MB, process peak RSS ~33 MB on macOS (raw bytes). No HTTP load/concurrency or production p95 claim; numbers do not measure populated multi-source ranking or import latency via APIs. Bulk insertion benchmark bypasses per-record ingestion overhead.
- Phase 1 real-world screenshot recognition benchmark remains 0/10, not solved by discovery. Existing controlled benchmark is not equivalent to live URL accuracy.

## Launch gates

Obtain 200 genuine independently validated records across at least five working sources; prove live adapter schemas, terms and quotas; implement source-specific time-series growth, canonical cross-source project identity and revalidation/removal; test network reliability, concurrency/refresh contention, search quality, actual media recognition and cost; implement operational review decisions, analytics and production abuse controls; decide legal basis and permitted social ingestion. No public launch, purchase or push performed.
