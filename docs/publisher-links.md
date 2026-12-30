# Publisher website links

Results from the reviewed catalogue link directly to the publisher. For names
outside the catalogue, SkipComment can look up candidate homepages using the
existing Brave Search key, or optionally Gemini Google Search grounding.

To enable the latter, set `GEMINI_PUBLISHER_SEARCH=1` in the server's private
.env alongside a working `GEMINI_API_KEY`. Restart the server. This can make
additional billable Gemini/search requests. Brave is used when `BRAVE_KEY` is
set. Do not commit keys.

A visible website hint or explicit HTTPS link can also be checked without
search. Candidates must have a matching domain label and matching homepage
title or site name. The site-provided favicon is fetched with public-address
checks, DNS pinning, size limits and same-site redirects. SVGs are restricted
to a safe subset. Missing icons use the generic globe.

A matching title and domain are evidence of a match, not proof of ownership.
Ambiguous names, inaccessible sites, nonmatching domains and unsupported
searches remain suggestions. No URL is fabricated for these cases. Search
and site requests may fail due to network restrictions or provider limits.
