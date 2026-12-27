# Discovery source feasibility (27 December 2026)

Official specifications reviewed before implementation. Public metadata access does not itself establish permission for unlimited commercial redistribution. Confirm each provider's applicable terms, retention rules, attribution, and production limits before enabling production polling.

| Source | Permitted interface / boundary | Phase 3 status |
|---|---|---|
| GitHub | [Repository search REST API](https://docs.github.com/en/rest/search/search#search-repositories); unauthenticated quotas are lower than authenticated quotas; search has separate limits. Repository listing and stars, not download or installation. | Implemented; unauthenticated bounded active-repository snapshot, no claim of GitHub Trending. DNS failed. |
| Hacker News | [Official Firebase API](https://github.com/HackerNews/API); public top-story IDs and story details; story URL is not proof of publisher identity. | Implemented, review-only; DNS failed. |
| npm | [Registry search interface used by crawler](https://github.com/npm/registry/blob/main/docs/REGISTRY-API.md); package identity via registry; ranking is query-dependent; not a security endorsement. | Implemented, DNS failed. |
| PyPI | [JSON API](https://docs.pypi.org/api/json/); known project lookup; no global popularity from JSON. Avoid bulk crawling. | Implemented watchlist of ten names; no rank; DNS failed. |
| Hugging Face | [Hub API](https://huggingface.co/docs/hub/api), [rate limits](https://huggingface.co/docs/hub/rate-limits); public model records with likes; gated/private excluded. | Implemented, DNS failed. |
| DEV | [Forem API](https://developers.forem.com/api/v1); community posts, not independent proof of official resource link. | Deferred review-only connector. |
| Product Hunt | [API documentation and terms](https://api.producthunt.com/v2/docs); commercial use needs permission. | Disabled; obtain permission and credentials. |
| Steam | [Steam Web API](https://partner.steamgames.com/doc/webapi), [ISteamUserStats](https://partner.steamgames.com/doc/webapi/ISteamUserStats); game/app IDs with endpoint-specific access; concurrent players not equivalent to total users. | Deferred, no unofficial storefront scraping. |
| itch.io | [Server-side API](https://itch.io/docs/api/serverside); authenticated account/game scope, not an unrestricted discovery feed. | Deferred. |
| Apple | [App Store Connect API](https://developer.apple.com/documentation/appstoreconnectapi), scoped to authorised app/account operations. Public search availability and terms require separate validation before broad ingestion. | Deferred. |
| Google Play | [Android Publisher API](https://developers.google.com/android-publisher); developer-owned app management, not public global app search. | Disabled for generic discovery. |
| F-Droid | [Repository index format](https://f-droid.org/docs/All_our_APIs/); signed index; verify signatures and licensing before ingestion. | Deferred. |
| YouTube | [Data API quota](https://developers.google.com/youtube/v3/determine_quota_cost); credentialed public metadata only under policies, not arbitrary media downloads. | No social ingestion. |
| Instagram/Facebook | [Meta oEmbed](https://developers.facebook.com/docs/plugins/oembed/); authorised access and eligible public embeds, no universal access to video pixels or captions. | No social ingestion. |
| Reddit | [Data API Terms](https://redditinc.com/policies/data-api-terms); commercial arrangements may be necessary. | Disabled. |

## Verification evidence and limits

In addition to the existing 56 publisher-reviewed catalogue records, 40 public GitHub publisher pages were inspected through web research and recorded in reviewed-repositories.tsv (the canonical publisher path is the first column; full source URL is https://github.com/ plus that path). The descriptions are short independently written summaries of page titles/content. The manifest contains no metrics, no scrape of arbitrary links, no estimated rank, no claim of installation safety and no claims about pricing or licensing. Redirected repository aliases were adjusted to the canonical owner/path shown by the publisher page. This snapshot is not automated API success or an accuracy benchmark.

Five attempted runtime API syncs failed with DNS resolution errors in the restricted execution environment. The API implementation is not verified against live responses. Unknown identity, stale data, or no successful refresh must stay visible. HN story candidates remain in review, even when they have many points. Production quota enforcement, source terms and live integration still require approval and network availability.
