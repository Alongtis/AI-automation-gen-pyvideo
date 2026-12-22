# Automated News-to-Social Video Pipeline (`news-python-video-bot`)

Production-ready, containerized Python automation system that periodically fetches news from an RSS feed, generates a TTS-friendly Thai short-form video script using any OpenAI-compatible LLM API, synthesizes voiceover audio, renders a vertical (`9:16`) video with burned-in subtitles, and either sends it to a Discord channel for review or publishes it directly to social media.

---

## Features

- **Zero Hardcoding & Fail-Fast Config (`src/config.py`)**: All API keys, RSS feeds, LLM endpoints, voice settings, intervals, and prompt parameters are loaded from `.env` and validated at startup.
- **RSS Ingestion & Deduplication (`src/fetcher.py`)**: Fetches entries via `feedparser`, scrapes full article text with a configurable HTTP timeout (falling back cleanly to the RSS summary if blocked), and tracks processed items in `data/seen_news.json` (trimmed to `MAX_SEEN_HISTORY`).
- **Provider-Agnostic LLM Scripting (`src/scripter.py`)**: Uses the standard `openai` Python SDK with configurable `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` (OpenAI, OpenRouter, Groq, DeepSeek, or local Ollama). Forces structured JSON output and sanitizes `voiceover_script` for natural Thai TTS pronunciation.
- **TTS & Vertical Video Rendering (`src/media_gen.py`)**: Supports `elevenlabs`, `openai`, and `gtts` TTS providers, and `creatomate` cloud rendering with an automatic **local `ffmpeg` fallback** that burns in Thai `.ass` subtitles (`Headline` + timed `Caption`) onto a `1080x1920` canvas.
- **Discord Approval or Direct Publishing (`src/publisher.py`)**:
  - `REQUIRE_APPROVAL=true`: Sends a rich Discord embed with optional Role mention and attaches the `.mp4` (gracefully sends the file path instead if the video exceeds Discord's 25 MB limit).
  - `REQUIRE_APPROVAL=false`: Uploads and publishes directly to `TARGET_PLATFORMS` via `SOCIAL_PUBLISHER_PROVIDER` (Ayrshare).
- **Fault-Tolerant Scheduler (`src/main.py`)**: Isolates errors per news item, logs timestamped stages to `stdout`, and supports graceful shutdown on `SIGTERM` / `SIGINT` plus a `--once` single-run flag.

---

## Quick Start (Docker Compose — Recommended)

### 1. Create `.env` from template
```bash
cp .env.example .env
```
*(On Windows PowerShell: `Copy-Item .env.example .env`)*

### 2. Configure `.env`
Fill in at minimum:
- **LLM**: `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`
- **TTS**: `TTS_PROVIDER` (`elevenlabs`, `openai`, or `gtts`), `TTS_API_KEY`, `TTS_VOICE_ID`
- **Video Render**: Leave `VIDEO_RENDER_API_KEY` empty to use the built-in local `ffmpeg` renderer (with Thai fonts pre-installed in the Docker image), or configure `VIDEO_RENDER_API_KEY` + `VIDEO_TEMPLATE_ID` for Creatomate.
- **Delivery**:
  - For Discord review (`REQUIRE_APPROVAL=true`): set `DISCORD_WEBHOOK_URL` (and optionally `DISCORD_MENTION_ROLE_ID`).
  - For auto-publishing (`REQUIRE_APPROVAL=false`): set `SOCIAL_PUBLISHER_PROVIDER=ayrshare`, `SOCIAL_PUBLISHER_API_KEY`, and `TARGET_PLATFORMS`.

#### Switching LLM Providers (Edit `.env` Only)
| Provider | `LLM_BASE_URL` | Example `LLM_MODEL` |
|---|---|---|
| **OpenAI** | `https://api.openai.com/v1` | `gpt-4o-mini` |
| **OpenRouter** | `https://openrouter.ai/api/v1` | `anthropic/claude-3.5-haiku` |
| **Groq** | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` |
| **Local Ollama** | `http://host.docker.internal:11434/v1` | `qwen2.5:7b` (`LLM_API_KEY=ollama`) |

### 3. Build & Run
```bash
docker compose up -d --build
```

### 4. View Logs & Stop
```bash
# Follow timestamped pipeline logs
docker compose logs -f

# Run a single one-off cycle manually
docker compose run --rm news-python-video-bot python -m src.main --once

# Stop cleanly (triggers SIGTERM graceful shutdown)
docker compose down
```

Persistent files are automatically mounted to your host:
- `./data/seen_news.json` — deduplication history
- `./output/<timestamp>_audio.mp3` & `<timestamp>_video.mp4` — generated media

---

## Publishing to Facebook, YouTube Shorts & TikTok

Set `REQUIRE_APPROVAL=false` and list the platforms (comma-separated):

```env
SOCIAL_PUBLISHER_PROVIDER=facebook,youtube,tiktok
```

Each platform is published independently: if one fails, the others still post, the
news item is marked as seen, and a summary (✅/❌ per platform) is sent to Discord when
`DISCORD_WEBHOOK_URL` is set.

| Platform | Required `.env` | How to get it |
|---|---|---|
| Facebook Reels | `FACEBOOK_PAGE_ID`, `FACEBOOK_PAGE_ACCESS_TOKEN` | Business-type Meta app + Graph API Explorer (`pages_manage_posts`, `publish_video`) |
| YouTube Shorts | `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` | Google Cloud OAuth "Desktop app" client, then `python -m src.oauth_helper youtube` |
| TikTok | `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_REFRESH_TOKEN` | TikTok developer app (Content Posting API, Direct Post), then `python -m src.oauth_helper tiktok` |

Run the helper inside Docker:

```bash
docker compose run --rm news-python-video-bot python -m src.oauth_helper youtube
docker compose run --rm news-python-video-bot python -m src.oauth_helper tiktok
```

> **Platform limits:** Google API projects that haven't passed YouTube's audit upload as
> **private** only. TikTok apps that haven't passed TikTok's audit can only post as
> `SELF_ONLY` (visible only to you). The bot downgrades the privacy level automatically
> instead of failing.

---

## Local Development (Without Docker)

Ensure Python 3.11+ and `ffmpeg` (with Thai system fonts) are installed, then:

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
# Edit .env with your credentials

# Run once for testing
python -m src.main --once

# Or run continuous scheduler loop
python -m src.main
```

---

## Project Structure

```text
news-python-video-bot/
├── .env                  # [GITIGNORED] Actual secrets and runtime config
├── .env.example          # Environment variable template with comments
├── .gitignore            # Ignores .env, data/, output/, __pycache__/, *.log
├── Dockerfile            # Python 3.11-slim + ffmpeg + Thai fonts
├── docker-compose.yml    # Service definition, env_file, and volume mounts
├── requirements.txt      # Pinned Python dependencies
├── README.md             # Setup & deployment guide
├── src/
│   ├── __init__.py
│   ├── config.py         # Fail-fast env loader & stdout logging setup
│   ├── fetcher.py        # RSS parser, article scraper fallback, seen_news.json
│   ├── scripter.py       # OpenAI-compatible JSON script generator & TTS sanitizer
│   ├── media_gen.py      # TTS audio synthesis & Creatomate / local FFmpeg renderer
│   ├── publisher.py      # Discord Webhook approval & Ayrshare social publisher
│   └── main.py           # Pipeline orchestrator & SIGTERM/SIGINT scheduler loop
├── data/                 # [GITIGNORED / VOLUME] seen_news.json
└── output/               # [GITIGNORED / VOLUME] Generated .mp3 and .mp4 files
```
"# AI-automation-gen-pyvideo" 
