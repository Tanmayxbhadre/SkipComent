# SkipComment

For Reel and Shorts link handling, optional Gemini analysis and regression checks, see [Reel analysis](docs/reel-analysis.md). Instagram links require a caption or authorized upload for resource identification unless the optional Meta integration can access the media.

**Phase 4** — [Personalization setup, checklist, security and readiness](docs/phase-4-checklist.md). Run the local app with ./Launch.command. Signed-in features require Supabase configuration in .env.

Skip the comment. Get the link.

**Phase 3** — [Discovery prototype, setup, evidence and launch gates](docs/phase3.md) · [Sources](research/discovery-sources.md) · [Costs](docs/discovery-costs.md). Current local test: 96 listings; live API refresh blocked.

**Phase 2** — [Current setup, benchmarks, API changes and limitations](docs/phase2.md). The earlier Phase 1 evaluation follows for context.

**Phase 1 verdict — CONDITIONAL GO for an authorized-upload pilot.** The paste-only product is unproven. No public Instagram or YouTube video ingestion is enabled. The ten genuine small screenshot previews all produced abstentions. In a separate controlled test the tuned local pipeline matched 16 of 19 positive media cases. See the [benchmark](docs/benchmark.md) before interpreting those results.

## Run on this Mac

From the repository root, run `./Launch.command` or open it in Finder. Open [SkipComment](http://127.0.0.1:8787) and keep Terminal open. Stop with Control-C. No Docker, accounts, external keys or paid services needed. Try **Text** with “Try gamma.app and figma.com”, or **Video** with the locally generated `.local/samples/0.mp4` after running the checks. For clearer OCR install Tesseract. The local word matcher is deliberately limited.

During Phase 1 the development sandbox denied TCP bind and Chromium startup. In Phase 3 the listener on 8790 and browser UI were verified. The live Python handler and JavaScript request client were exercised with a socket pair, including actual image and video submissions. No browser rendering, localhost listener, external search, live direct file download, named speech or semantic vision success is claimed.

## Fresh macOS Apple Silicon setup

Install Xcode Command Line Tools for Swift and Homebrew if missing. Use a local Python 3.12 environment for broad wheel compatibility. The tested Mac also has a working Python 3.14.5 installation with NumPy 2.4.6, PyTorch 2.12.0 and openai-whisper 20250625. The setup script prefers an active project .venv or compatible Python.org installation. Override PYTHON to select another executable.

```sh
brew install python@3.12 ffmpeg tesseract
"$(brew --prefix python@3.12)/bin/python3.12" -m venv .venv
source .venv/bin/activate
python -m pip install numpy openai-whisper
./scripts/setup.sh
./scripts/run.sh
```

Whisper needs a local multilingual checkpoint. To provision the free tiny model once on an internet-connected Mac, run `python -c 'import whisper; whisper.load_model("tiny",device="cpu")'` in that environment. Runtime never downloads weights. For Hindi and Marathi OCR install `brew install tesseract-lang`, verify `tesseract --list-langs` and configure OCR_LANG=eng+hin+mar. Optional Faster-Whisper needs the faster-whisper package plus a locally stored compatible CTranslate2 model. Set SPEECH=faster and SPEECH_MODEL to its directory. Use LANGUAGE_HINT only for known languages. Default auto language detection is not guaranteed to follow code switches.

Copy .env.example to .env only for customization. No configuration required for offline mode. Set OCR to auto, tesseract, apple or template. Auto tries Tesseract then Apple Vision then the compiled catalogue matcher. VISION_MODEL selects a preinstalled local Ollama multimodal model. Only BRAVE_KEY enables chargeable external search. MEDIA_HOSTS must remain empty unless exact dedicated file hosts are permitted. Do not add social platforms. Restart after configuration changes.

## Reproduce

Node 22.13+ or the tested Node 25.9 is needed only for integration tests. Run from this directory after setup.

```sh
./scripts/check.sh
. scripts/python.sh
LINKLENS_TEST=1 "$PYTHON" -m tests.benchmark.run -phase2
```

The second command sequence regenerates results-phase2.json. It uses a temporary database, local templates, no remote AI and no search. See tests/benchmark/truth.json for labels, generate.py for the ten terminal screens and demos, and routes.json for citations. The independent real screenshot run uses `LINKLENS_TEST=1 "$PYTHON" -m tests.benchmark.real` with corresponding authorized PNG previews in .local/real/0.png through 9.png. Previews are not distributed. Match SHA-256 in real-results.json to compare identical inputs. Re-running with different previews changes the experiment.

## Project map

- [Market research](research/competitor-analysis.md), [platform permissions](research/platform-feasibility.md) and [provider assessment](research/providers.md)
- [Architecture and confidence](docs/architecture.md), [SQLite migration](backend/001.sql), [API contract](docs/api.md) and [security review](docs/security.md)
- [Benchmark, limitations and Phase 2 decision gates](docs/benchmark.md), [monthly costs](docs/costs.md) and [checklist](PROGRESS.md)

Python standard-library HTTP and SQLite plus ES modules keep the implementation dependency-light. Provider functions, media processing and evidence scoring are separate modules. The catalogue intentionally restricts output to reviewed publishers. The project has no deployment configuration, login, scraping, direct messaging or public publishing.
