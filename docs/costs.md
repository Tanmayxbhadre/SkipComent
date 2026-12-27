# Illustrative monthly operating costs • 27 December 2026

Prices in USD before tax. [DigitalOcean Basic](https://www.digitalocean.com/pricing/droplets) lists $24/month for 2 vCPU, 4 GiB, 80 GiB SSD and 4,000 GiB transfer. [Brave Search](https://api-dashboard.search.brave.com/app/plans?tab=normal) lists $5/1,000 requests. Ignore credits and discounts. Planning conversion ₹90/USD is an assumption, not a current FX quote.

Assume 30 days, 8 CPU-worker seconds per analysis including local OCR and ASR, one concurrent job per instance at 60% utilization, 6,480 jobs/day per instance. This is a sizing assumption, not a Linux throughput measurement. Use Linux Tesseract and CPU Whisper, no paid multimodal calls. Assume one search on 25% of submissions, no caching discount. SQLite, OS, weights and temporary storage fit on included disks, with raw clips deleted. Count one extra identical host for coordination/database at multi-worker volumes. No persistent object storage.

|Daily|Workers|Worker hosting incl. local AI|Additional DB host|Remote AI / extra storage|Search|Total USD|₹ per analysis|
|---:|---:|---:|---:|---:|---:|---:|---:|
|100|1|24|0|0|3.75|27.75|0.83|
|1,000|1|24|0|0|37.50|61.50|0.18|
|10,000|2|48|24|0|375|447|0.13|
|100,000|16|384|24|0|3,750|4,158|0.12|

Marginal search expectation ₹0.1125 per submission, or ₹0.45 if every submission searches once. Offline prototype uses zero paid services. Figures exclude taxes, support, licences, backups, high availability, load balancing, monitoring, overages and abuse. No capacity claim for SQLite across hosts. The two larger scenarios require a queue, shared database, load testing and a different serving configuration. Full-length narrated clips could dominate CPU. At 40 seconds per analysis, worker capacity drops to 1,296/day. Check actual model, host rates, regional taxes and permission costs before budgeting.
