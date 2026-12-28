# SkipComment Phase 4 checklist

- [x] Audit prior finder, discovery, account sessions, saves and database
- [x] Add version 4 migration and account-scoped preferences
- [x] Optional interest onboarding and settings
- [x] Consent-based interactions, deduplication and expiry
- [x] Content and behaviour ranking with explanations and decay
- [x] For You, filters and feedback with undo
- [x] Collection search, additions, removals and explicit public snapshots
- [x] Natural-language search with rule-based filters
- [x] Automated tests, labelled pilot benchmark and local guest browser check
- [ ] Verify real Supabase sign-in and full signed-in browser flow with configured credentials
- [ ] Validate recommendation quality with independent user labels and production traffic

## Implementation and limits

The name is SkipComment. The existing workspace directory and Git remote retain their original spelling to preserve local paths and repository links.

Signed-in preferences and interactions live in the local SQLite database under a hash of the verified Supabase user ID. Sessions are server-side. Libraries continue to use the existing Supabase sync. A different server instance will need a shared database migration for personalization. No credentials are included.

Interaction history is off by default. When enabled, resource actions are deduplicated hourly and expire after 90 days. Turning it off clears interaction history. Explicit feedback and preferences remain until reset. Public collection links contain a snapshot and can be revoked in Collections. Shared links expose the collection title and selected resource IDs. Account deletion clears local personalization after the remote library deletion succeeds.

## API

- GET /api/preferences, POST /api/preferences
- GET /api/recommendations with category, platform, pricing, limit and offset
- GET /api/recommendations/similar/{resource_id}
- POST /api/interactions with resource_id and action
- GET or POST /api/recommendations/feedback with resource_id and choice for updates
- POST /api/personalization/clear with optional all flag
- GET or POST /api/collections for public snapshots and revocation
- GET /api/shared/{token} and GET /api/search?q=...

Private endpoints require a verified session cookie. The client cannot choose the owner. Existing HTTP write limits, origin checks, text rendering and security headers apply. The local server is intended for loopback development. Production needs distributed rate limits, a durable session store, stronger abuse protection and shared database access controls.

## Ranking and performance

Ranking uses category, terms, platform, price, explicit preferences, recent interactions and observed external ranks. Similarity uses token overlap and category/platform matches. The pilot limits candidate processing to 5,000 records and 100 behaviour signals. Scores are internal ranking values. No collaborative model is enabled because there is no validated interaction population.

See research/personalization-results.json for the measured six-case labelled pilot. Labels cover a small hand-selected subset, so precision is sensitive to unlabeled relevant results. Run python3 -m tests.benchmark.personalization to reproduce. Search uses deterministic query parsing and SQLite FTS. No embedding model was added because there is no comparative evidence of improvement on this dataset. Evaluate local embeddings against a larger held-out labelled set before deployment.

## Verification and readiness

31 Python tests passed, including mocked authenticated HTTP requests, consent, isolation, feedback and sharing. The local browser showed SkipComment and the guest For You entry. Real Supabase authentication was not configured for this run. Existing social URL and screenshot limitations remain.

Phase 5 readiness is conditional on real account testing, independent relevance evaluation, production persistence and security review. No paid calls or public deployment were performed.
