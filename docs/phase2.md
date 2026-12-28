# SkipComment Phase 2 validation • 27 December 2026

**Conditional go for a controlled study. Hold Phase 3 distribution.** Public social links alone cannot supply footage in this implementation. Captions, descriptions and uploads are separate inputs. The directory has 56 publisher records. Matching remains bounded by those records and cannot guarantee unknown publishers, arbitrary logo identification, current pricing or app store ownership.

|Measure|Phase 1|Phase 2|
|---|---:|---:|
|Social URLs processed|0/30|0/30|
|Real 256 px screenshot previews|0/10|0/10|
|Controlled images exact|9/10|9/10|
|Controlled videos exact on positives|7/9|7/9|
|Correct controlled media links|21/21|21/21|
|Controlled media false positives|0/1|0/1|
|Authored text positives|7/7|7/7|
|Mean / P95 controlled media seconds|0.351 / 0.297|0.343 / 0.350|
|Immediate repeat mean|0.59 ms|0.56 ms|
|API spend|₹0|₹0|

[Controlled rerun](../tests/benchmark/results-phase2.json) and [real rerun](../tests/benchmark/real-results-phase2.json). All ten input hashes matched the baseline. The local word matcher abstained on every real preview. No real link precision estimate is possible. Mean time was 155 ms and P95 176 ms for these previews. The controlled rerun used the rebuilt word bank with 20 immediate cache hits, 36 MiB process peak RSS and 568 MiB largest child. Timings include service polling, excluding browser, transfer and cold installation. No evidence of improved accuracy. One media negative cannot establish a false-positive target. Reaching 100 genuine cases, paired URL/upload conversion, native multilingual narration and independent visual testing remain outstanding. See benchmark.md for development-set limitations.

## Running and testing

Use ./Launch.command and open http://127.0.0.1:8787. Run scripts/setup.sh again after catalogue changes. scripts/check.sh runs Python tests, generates fixtures and exercises the actual frontend request client through a socket pair. With jsdom available to Node, run LINKLENS_TEST=1 node tests/integration/ui.cjs for DOM flows. DOM tests simulate nine window settings without a layout engine. Local TCP binding was denied by the workspace. No claims for browser rendering, Lighthouse, installed PWA or real Supabase login. Use LINKLENS_TEST=1 "$PYTHON" -m tests.benchmark.run -phase2 after sourcing scripts/python.sh. The separate real benchmark now refuses nonmatching hashes and preserves the original report.

## Configuration

No account required. Optional Supabase requires backend/supabase.sql applied to an authorized project, SUPABASE_HOST set to the project hostname and SUPABASE_PUBLISHABLE_KEY set only on the server. Configure the email OTP template with {{ .Token }} and Google OAuth plus the exact http://127.0.0.1:8787/auth/callback redirect. No admin key. Sessions use opaque HTTP-only SameSite cookies backed by server memory and expire within an hour. The cloud library is one validated document per owner under RLS. Sign in again after restart. Deletion clears library data, not the provider identity. Verify two independent test accounts before enabling sync. See [PKCE](https://supabase.com/docs/guides/auth/sessions/pkce-flow) and [RLS](https://supabase.com/docs/guides/database/postgres/row-level-security).

Private API calls require X-Visitor, a random 32-character lowercase hex browser secret. Jobs, cache, results, cancellation and feedback are scoped to it. Guest history and saves use local storage. Source context remains in session storage. Private routes use noindex and no-store. Never expose this development HTTP server publicly. Isolate decoders before accepting public uploads. Treat feedback as untrusted and review aliases manually.

GET /api/directory?days=7 returns catalogue and activity. POST /api/cancel accepts job_id and stops at stage boundaries. POST /api/clear deletes visitor jobs and activity. POST /api/event accepts resource_id, action and result_id for discoveries. Counts use one browser per resource, action and UTC day. Trends decay over 1, 7 or 30 days, include growth and recalculate on request. Three distinct browsers required by default. Bot detection is basic. This measures local activity only.

## Instagram URL fix and regression checks

Both /p/ and /reel/ are accepted. The browser opens a caption or upload prompt directly. The server returns needs_input with the original shortcode and source type. No private access or automatic Instagram media extraction is attempted. Restart an older Python process to update the raw API. Frontend changes load on refresh.

20 Python tests and the DOM flow suite passed. Network, PKCE exchange and cancellation queue tests use mocks. Follow-up text and uploads can include X-Prior with the earlier result ID. Only the same visitor can reuse evidence. The original source is retained in tab storage. Screenshots, descriptions and clips remain independent of any social link.
