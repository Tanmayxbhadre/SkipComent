# Reel and Shorts analysis

## Optional Gemini analysis

Create a new key in Google AI Studio and put it in the local `.env` file as
`GEMINI_API_KEY`. Set `GEMINI_MODEL` to a video-capable model available to
your project, such as `gemini-4-hydrogen`. Restart with `./Launch.command`.
Never commit or share the key. Check Google’s quotas and pricing before use.

Public YouTube links are passed to Gemini for video analysis. Images and videos
uploaded by the user are also sent to Google when configured and under 14 MB.
Larger uploads use the local pipeline. Gemini requests use `store: false`.
Google’s public YouTube input does not support arbitrary Instagram URLs.
Instagram requires authorized access or a user-provided upload or caption.
Gemini can misidentify tools. Only catalogue-reviewed publisher URLs are linked.
Names without a reviewed URL are displayed separately. API failures fall back
to local upload analysis or a request for additional input.

## Request flow

1. The homepage sends the link to `POST /api/analyze/url`. The server validates HTTPS, host, credentials, path and platform ID. Instagram posts and Reels and YouTube Shorts are recognized as sources.
2. Connected Instagram professional accounts can supply their own recent post captions and, when Meta returns an authorized video URL, video for frame and audio analysis. The server accepts only HTTPS Meta CDN URLs from the matched API response, checks and pins public DNS addresses, rejects redirects and limits download size and time. Other social links return `needs_input` when no authorized input is available. The UI offers screenshot, video and caption entry. The fallback keeps the validated source link as a reference while analysing the supplied evidence.
3. With `YOUTUBE_API_KEY` configured, the server requests the title and channel through the fixed YouTube Data API `videos.list` endpoint. These details are displayed with a source link. They are not used as identification evidence. Missing keys, unavailable videos and API errors produce a fallback.
4. A user-provided caption or authorized upload starts a separate job. Local OCR or speech processing supplies evidence to the catalogue matcher. Only reviewed publisher URLs can appear in results. Optional live publisher checks use the catalogue ID and never the source URL.
5. Results distinguish identified resources, possible matches and abstentions. The original social link is retained in the browser for reference only.

The matcher also checks previously verified directory listings. An exact listing
URL can identify a registry entry, while a name alone is shown as a possible
match. Other explicit HTTPS links are displayed separately as unverified input
links. They are never fetched or presented as official publisher websites.
The default local catalogue is limited, so a caption may still yield no match.

## Connect your own Instagram professional account

Use Meta’s [Instagram API with Instagram Login](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/) and obtain an access token for the professional account with `instagram_business_basic` permission. Set `INSTAGRAM_USER_ID` and `INSTAGRAM_ACCESS_TOKEN` in your local `.env`, then restart SkipComment. Keep the token private. The app checks up to three pages of that account’s media and analyses the matching caption. It does not analyse video frames or audio from the link.

The connection cannot retrieve arbitrary creators’ posts. A missing, expired or inaccessible token, a post outside the recent pages, or an empty caption produces the upload fallback. An identified link must still be supported by the caption and the reviewed catalogue.

## Restrictions and configuration

- [Instagram oEmbed](https://developers.facebook.com/docs/instagram-platform/oembed/) is for displaying embeds. Meta explicitly prohibits extracting or deriving information from that endpoint for other purposes. SkipComment does not use it for recognition. Arbitrary public post captions and video are not available through the current integration.
- [YouTube videos.list](https://developers.google.com/youtube/v3/docs/videos/list) can return public snippet fields with an API key. Enable YouTube Data API v3 in a Google Cloud project, restrict the key appropriately, set `YOUTUBE_API_KEY` in the local `.env`, and restart. Review [YouTube developer policies](https://developers.google.com/youtube/terms/developer-policies/) before extending usage. No video download or automatic transcript extraction is enabled.
- Facebook and TikTok links currently use the same upload fallback. Access to creator media requires an appropriate authorized integration.
- Screenshots require FFmpeg and FFprobe. On macOS, run `./scripts/setup.sh` to prepare Apple Vision and the offline catalogue matcher, then use `./Launch.command`. If Vision is unavailable, the compact matcher can recognize some clearly separated catalogue words without NumPy. It can miss or misread text. Review the evidence before using a suggested link. A caption containing a publisher name or domain can provide useful evidence.
- `MEDIA_HOSTS` permits only exact operator-approved direct file hosts. Social hosts are excluded. Direct retrieval still checks resolved public addresses, pins the connection and rejects redirects.

## Diagnostics

The server prints source platform, source type and metadata status without logging URLs, captions or API keys. Analysis failures log the input kind and exception class. A source URL is validated independently from publisher candidates. Unreviewed domains are omitted, while deceptive forms such as a reviewed domain followed by an unrelated suffix can produce a warning.

Restart the Python process after updating code or configuration. A browser refresh alone cannot reload imported backend modules. The homepage checks the analysis protocol and warns when an older backend is still running.

## Caption and upload requests

The URL endpoint accepts an optional `context` containing a user-provided caption. For social links, this starts caption analysis without calling Meta. Text requests accept an optional `source_url` and image/video requests accept an encoded `X-Source-Url` header. The server validates and stores the canonical source for display only. It never fetches that reference. An upload or caption can still produce no match when the evidence does not identify a reviewed resource.

Meta timeouts, invalid tokens, missing permissions and the 5258005 restriction are reported separately. A successful token configuration alone does not grant access to arbitrary public Reels.

## Verification

`./scripts/check.sh` runs unit tests and the frontend HTTP-handler integration with generated media. Provider responses are mocked in tests.

For an offline Chrome DOM regression check, run the following after the check script.

```sh
. scripts/python.sh
LINKLENS_TEST=1 "$PYTHON" -m tests.integration.browser_fixture
```

Open `.local/browser-flow.html` in Chrome. It exercises the current frontend with recorded responses from the real HTTP handler, including an actual screenshot analysis result. This fixture uses simulated fetch and navigation, so it does not establish live TCP or external API connectivity.

## Optional public professional-account lookup

Business Discovery uses the Instagram API with Facebook Login. It can return
captions and permalinks for some other Business or Creator accounts. It needs
an eligible app user's connected professional account and a Facebook User
access token. It does not resolve an arbitrary shortcode to a creator. The
user supplies the creator username in the optional lookup field.

1. Create or use an Instagram professional account you control and link it to
   a Facebook Page. A separate SkipComment brand account is optional.
2. In Meta Developers, configure Facebook Login for Business for that account.
   Request only permissions needed for Business Discovery. Meta lists
   `instagram_basic`, `instagram_manage_insights` and
   `pages_read_engagement`, with additional requirements for certain
   Business Manager roles. Check the current reference before granting access.
3. Obtain the Facebook User access token and the connected Instagram user ID
   through Meta's authorized flow. Set the two variables below in your local
   `.env`. Never put tokens in frontend code or share them in chat.

   ```text
   INSTAGRAM_DISCOVERY_USER_ID=
   INSTAGRAM_FACEBOOK_ACCESS_TOKEN=
   ```

4. Restart the server. Paste a Reel or post URL, expand **Look up a professional
   creator**, and enter the creator username. The server checks up to three
   pages and accepts a caption only when the returned permalink matches the
   submitted shortcode.

The app does not download Instagram media. Personal, private, age-gated,
inaccessible, older or captionless posts may not be available. A configured
credential is not proof of permission or live connectivity. Development mode
and standard access restrict who can use the app. Broader access may require
Meta App Review and applicable access approvals. No Meta configuration or
live token has been verified by the automated tests.

[Meta Business Discovery](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/business-discovery)
and [the permission reference](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/business_discovery)
describe the supported accounts and permissions.

## Unified Login for the connected Instagram account

Meta's Unified Login uses a Business Integration System User Access Token
with `graph.facebook.com`. Set `INSTAGRAM_UNIFIED_USER_ID` to the selected
Instagram account ID and `INSTAGRAM_UNIFIED_ACCESS_TOKEN` to the issued token.
The server reads the account's media captions and matches the submitted
permalink. It cannot retrieve arbitrary creators' posts or analyse video
frames from a URL.

For local setup, run `python3 scripts/configure_instagram.py ACCOUNT_ID` from
the project root and paste the token into the one-time localhost form. This
writes the ignored `.env` file with owner-only permissions. Restart the server
after saving. Do not put the token in source control or chat.

[Meta's Unified Login documentation](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login)
describes the token and API host. A successful configuration does not establish
live API connectivity. The server needs network access to `graph.facebook.com`.
