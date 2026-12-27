# Phase 1 design

```mermaid
flowchart TD
  A[Local browser] --> B[HTTP validation]
  B --> C{Source}
  C -->|Social or unapproved| D[Request another input]
  C -->|Text or upload| E{SQLite cache}
  C -->|Approved file| E
  E -->|Hit| R[Result and evidence]
  E -->|Miss| F[Bounded worker]
  F -->|Approved URL| G[Pinned HTTPS]
  G --> H[FFmpeg]
  F -->|Upload| H
  H --> I[OCR and optional vision]
  H --> J[Whisper]
  F -->|Text| K[Rank catalogue]
  I --> K
  J --> K
  K --> L{Search enabled}
  L -->|Yes| M[Brave domain check]
  L -->|No| N[Reviewed publisher filter]
  M --> N
  N --> R
  R --> O[Feedback]
```

The repository root is the project root. Frontend ES modules talk to one loopback Python process. The controller holds a small queue and media in memory only until processing. One worker bounds concurrent model use. The FFmpeg probe validates stream layout, dimensions and duration. A scene threshold and periodic sampling select up to 18 frames. A grayscale difference filter removes repeats and at most ten frames enter OCR. Very busy clips can exhaust the early frame budget. With local vision enabled only two grayscale-derived JPEGs are submitted. ASR runs in a separate process on 16 kHz mono audio. Times are seconds from decoder output. Output evidence contains curated names and terms, not raw text.

Provider boundaries are read_words, speech.py, providers.vision and providers.search. An optional [Ollama generate](https://docs.ollama.com/api/generate) adapter restricts suggestions to known names. Brave checks up to four existing candidates in a single query and compares search titles and exact domains. It cannot resolve arbitrary unknown products, app listings, discontinued brands or redirects. No live search key was used. News, marketing sites and third-party links are never promoted automatically. [Publisher catalogue](../backend/catalog.tsv) contains the 24 official source hosts checked on 27 December 2026. Platform lists are partial. Only [Gamma pricing](https://gamma.app/pricing) is classified, other prices are unknown.

Exact domain starts at 96, a typical name at 83, speech-only name at 78, template match at 72, spelling or model suggestion at 52. Common words in descriptions need context. Two matching feature terms can suggest an alternative. Independent speech and visual evidence can add 10, feature overlap up to 6 and a search check 4. Scores cap at 100. Visual suggestions or feature hints alone cannot pass 69. Below 50 no match appears. A conflicting description-only name is demoted. These are conservative rules, with limitations on negation, co-occurrence and lookalike screens.

SQLite migration 001 runs idempotently at startup and seeds categories, aliases and publisher rows. Content and settings digests deduplicate in-flight and completed work. Job IDs double as result IDs. Expiration deletes dependent evidence, feedback and search counts. A single process is required. Restart discards interrupted jobs. Revisit cache version whenever changing recognition semantics.
