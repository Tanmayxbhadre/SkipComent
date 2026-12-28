# Local API

Phase 2 requires a consistent X-Visitor header for analyses, results, feedback, events and cancellation. Use a fresh 128-bit random value per browser, encoded as 32 lowercase hex digits. See [Phase 2](phase2.md).

Base URL `http://127.0.0.1:8787`. All responses use JSON except the three UI assets. Use Content-Length. No multipart or chunked request support.

|Method and path|Body / response|
|---|---|
|GET /api/health|Status, catalogue size, FFmpeg presence and search flag. Does not probe model health|
|POST /api/analyze/url|JSON `{"url":"https://…"}`. Canonical Reel, Shorts, YouTube watch or youtu.be, Facebook reel, TikTok video and approved direct video paths|
|POST /api/analyze/text|JSON `{"text":"Try gamma.app and figma.com"}` up to 5,000 characters|
|POST /api/analyze/image|Raw image/png, image/jpeg or image/webp bytes up to 8 MiB|
|POST /api/analyze/video|Raw video/mp4, video/quicktime or video/webm up to 32 MiB and 90 seconds|
|GET /api/jobs/{job_id}|Current status, stage and result_id when complete|
|GET /api/results/{result_id}|Method, source, notes, resources, alternatives and message|
|GET /api/resources/{resource_id}|Catalogue item by domain ID, e.g. gamma.app|
|POST /api/feedback|JSON result_id, resource_id and boolean correct, replaces previous feedback on that pair|

For media, optionally send URL-encoded description or authorized captions in X-Context, max 3,000 decoded characters. One submission has one source. An upload after a social link is independently labeled upload. Each result includes reviewed publisher link, partial platforms, nullable price, description, category, evidence, heuristic points, label and optional timestamp in seconds. No probabilities.

```sh
visitor=$(openssl rand -hex 16)
base=http://127.0.0.1:8787
curl -H "X-Visitor: $visitor" "$base/api/health"
curl -H "X-Visitor: $visitor" -H 'Content-Type: application/json' -d '{"text":"Try gamma.app and figma.com"}' "$base/api/analyze/text"
curl -H "X-Visitor: $visitor" -H 'Content-Type: image/png' --data-binary @screenshot.png "$base/api/analyze/image"
curl -H "X-Visitor: $visitor" "$base/api/jobs/$JOB_ID"
curl -H "X-Visitor: $visitor" "$base/api/results/$JOB_ID"
curl -H "X-Visitor: $visitor" -H 'Content-Type: application/json' -d "{\"result_id\":\"$JOB_ID\",\"resource_id\":\"gamma.app\",\"correct\":true}" "$base/api/feedback"
```

New job returns 202, job_id, queued and cached false. Reuse returns 200 with cached true for completed jobs. A queued duplicate reuses the job. Poll until completed or failed. A social source returns 200 with needs_input and analysis_method none, without a job or inference. Its metadata status is unsupported, not_configured, unavailable or available. Available YouTube title and channel fields are for display. See [Reel analysis](reel-analysis.md). A completed analysis can have zero resources. Direct retrieval failure is a failed job. Error statuses include 400 malformed input, 403 forbidden origin, 404 missing/expired, 413 size, 429 throttle and 503 queue capacity.
