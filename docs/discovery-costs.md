# Phase 3 cost sensitivity — 27 December 2026

Real cost of this local run: no purchased cloud infrastructure or paid API calls. Device electricity, internet and founder time not measured. Discovery adapters make bounded scheduled public-metadata calls, not one search per visitor; live success and source commercial quotas remain unverified. Source snapshots can be reused across readers.

Current published USD references:
- [DigitalOcean Basic Droplets](https://www.digitalocean.com/pricing/droplets): $12/month for 2 GiB/1 vCPU; $24 for 4 GiB/2 vCPU; $48 for 8 GiB/4 vCPU; $96 for 16 GiB/8 vCPU.
- [Supabase database](https://supabase.com/kb/faqs/platform/database-only-cost): $25/month Pro baseline with bundled Micro compute and 8 GB disk; larger compute/usage extra. SQLite local development does not need this. Migration for multiworker deployment is not implemented.
- [Cloudflare R2 pricing](https://developers.cloudflare.com/r2/pricing/): standard storage $0.015/GB-month plus $4.50 per million class-A and $0.36 per million class-B operations, subject to allowances. Directory metadata fits in database; no raw video storage assumed.
- [Brave Search](https://brave.com/search/api/): $5 per 1,000 search requests, before any credit. Search optional, no storage right implied; confirm plan terms.

Illustrative 30-day sizing scenarios, not tested capacity or vendor quote. Assumes optional search on 10% of analyses, one request each, no paid multimodal calls. Assumed FX ₹90/USD for comparison only (not a live rate; taxes excluded).

| Analyses/day | Monthly | Hosting (assumption) | DB | Search | Storage | Indicative total USD | INR at assumed FX |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 3,000 | $12 | $0 SQLite | $1.50 | $0 | $13.50 | ₹1,215 |
| 1,000 | 30,000 | $24 | $0 SQLite | $15 | $0 | $39 | ₹3,510 |
| 10,000 | 300,000 | $96 | $25 baseline | $150 | $0 | $271 | ₹24,390 |
| 100,000 | 3,000,000 | $384 (4 × $96) | $25 baseline | $1,500 | $0 | $1,909 | ₹171,810 |

The largest scenario will probably require more database capacity, observability, CDN/egress, queues, worker/GPU compute and legal licensing. It is a lower-bound arithmetic scenario, not a promise that four VMs can serve three million videos. Local OCR/STT uses no per-call bill but CPU time must be load tested. If every analysis uses one Brave request, search alone is $15/$150/$1,500/$15,000 per month at the four volumes (₹0.45/request at assumed FX). Multimodal tokens, ASR expenses, backups and human moderation excluded because no provider configuration and actual workload are available. Previous ₹1 target remains unproven end-to-end.
