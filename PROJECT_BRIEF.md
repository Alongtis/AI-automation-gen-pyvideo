# Project Specification: Automated News-to-Social Video Pipeline (`news-python-video-bot`)

## 1. Objective & Architecture
Build a production-ready, containerized Python automation system that periodically fetches news from an RSS feed, generates a Thai short-form video script using a configurable OpenAI-compatible LLM API (supports OpenAI, OpenRouter, Ollama, Groq, etc.), synthesizes voiceover audio, renders a vertical (9:16) video with subtitles, and either sends it to a Discord channel for human review or publishes it directly to social media platforms.

## 2. Strict Rules & Constraints for Agent (Antigravity)
- **Zero Hardcoding:** NEVER hardcode API keys, base URLs, Discord webhooks, RSS URLs, voice IDs, intervals, or prompt parameters in the source code. Every configurable parameter MUST be loaded from environment variables via `src/config.py`.
- **Provider-Agnostic LLM:** Implement `src/scripter.py` using the standard OpenAI Python SDK (`openai`) with configurable `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` so the user can switch between OpenAI, OpenRouter, DeepSeek, Groq, or local Ollama just by editing `.env`.
- **Git & Secret Safety:**
  - Create `.gitignore` FIRST before creating any other files.
  - Ensure `.env`, `data/`, `output/`, `__pycache__/`, and `*.log` are strictly ignored by Git.
  - Provide a complete `.env.example` with clear comments explaining every variable.
- **Data Persistence (Docker Volumes):**
  - Store deduplication history in `/app/data/seen_news.json` and generated media in `/app/output/`.
  - Configure `docker-compose.yml` to mount `./data:/app/data` and `./output:/app/output` so data persists across container rebuilds.
- **Fault Tolerance & Logging:**
  - Wrap each pipeline stage in `try...except` blocks so a failure on one news item logs the error cleanly and does not crash the background scheduler loop.
  - Use Python's `logging` module outputting timestamps and stage names to `stdout` (for `docker compose logs`).
- **TTS-Friendly Script Generation:**
  - Instruct the LLM to output strict JSON only (`response_format={"type": "json_object"}`).
  - The `voiceover_script` field MUST NOT contain emojis, markdown symbols, URLs, or parentheses, and must spell out numbers/abbreviations in readable Thai so TTS pronounces them naturally.
- **Phased Execution:** Build and verify the project in 4 phases:
  - Phase 1: Project scaffolding, `.gitignore`, `.env.example`, `Dockerfile`, `docker-compose.yml`, and `src/config.py`.
  - Phase 2: RSS fetcher, full-text scraper fallback, deduplication (`seen_news.json`), and configurable LLM JSON script generator.
  - Phase 3: TTS audio generation, video assembly (API or local FFmpeg fallback), and file saving to `/app/output/`.
  - Phase 4: Discord Webhook approval notification (`REQUIRE_APPROVAL=true`) and social publishing module, plus scheduler loop.

## 3. Directory Structure
```text
news-python-video-bot/
├── .env                  # [GITIGNORED] Actual secrets and runtime config
├── .env.example          # [TRACKED] Template for all environment variables
├── .gitignore            # [TRACKED] Ignore secrets, media outputs, and state files
├── Dockerfile            # [TRACKED] Python 3.11-slim + ffmpeg + dependencies
├── docker-compose.yml    # [TRACKED] Service definition, env_file, and volume mounts
├── requirements.txt      # [TRACKED] Pinned Python dependencies
├── README.md             # [TRACKED] Setup, run, and deployment instructions
├── src/
│   ├── __init__.py
│   ├── config.py         # Load & validate environment variables (fail fast if required keys missing)
│   ├── fetcher.py        # Fetch RSS items, extract article text, check/update seen_news.json
│   ├── scripter.py       # Call OpenAI-compatible LLM API with structured JSON output
│   ├── media_gen.py      # Generate TTS audio (.mp3) and render vertical video (.mp4)
│   ├── publisher.py      # Send Discord Webhook preview with .mp4 attachment or publish via Social API
│   └── main.py           # Pipeline orchestrator + interval scheduler loop with graceful shutdown (SIGTERM/SIGINT)
├── data/                 # [GITIGNORED / VOLUME] Stores seen_news.json
└── output/               # [GITIGNORED / VOLUME] Stores generated .mp3 and .mp4 files
```

## 4. Environment Variables (`.env.example` Specification)
Include these exact variables with grouping comments:

```env
# === 1. News Ingestion & Schedule ===
NEWS_RSS_URL=[https://news.google.com/rss/search?q=เทคโนโลย](https://news.google.com/rss/search?q=เทคโนโลย)ี+AI&hl=th&gl=TH&ceid=TH:th
RUN_INTERVAL_MINUTES=120
MAX_NEWS_PER_RUN=1
MAX_SEEN_HISTORY=500

# === 2. AI Script Settings (OpenAI-Compatible) ===
# Examples:
# - OpenAI: [https://api.openai.com/v1](https://api.openai.com/v1) | gpt-4o-mini
# - OpenRouter: [https://openrouter.ai/api/v1](https://openrouter.ai/api/v1) | anthropic/claude-3.5-haiku
# - Local Ollama: [http://host.docker.internal:11434/v1](http://host.docker.internal:11434/v1) | qwen2.5:7b
LLM_BASE_URL=[https://api.openai.com/v1](https://api.openai.com/v1)
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=
SCRIPT_DURATION_SEC=40
SCRIPT_TONE=กระชับ น่าสนใจ เข้าใจง่าย เหมือนเล่าข่าวให้เพื่อนฟัง
LANGUAGE=th

# === 3. Audio & Video Settings ===
VIDEO_ASPECT_RATIO=9:16
TTS_PROVIDER=elevenlabs
TTS_VOICE_ID=
TTS_STABILITY=0.5
TTS_API_KEY=
VIDEO_RENDER_PROVIDER=creatomate
VIDEO_TEMPLATE_ID=
VIDEO_RENDER_API_KEY=

# === 4. Approval (Discord) & Social Publishing ===
REQUIRE_APPROVAL=true
DISCORD_WEBHOOK_URL=
DISCORD_MENTION_ROLE_ID=
SOCIAL_PUBLISHER_PROVIDER=ayrshare
SOCIAL_PUBLISHER_API_KEY=
TARGET_PLATFORMS=tiktok,reels,shorts
```

## 5. Pipeline Logic Details
1. **Fetch & Filter (`src/fetcher.py`):**
   - Parse `NEWS_RSS_URL` using `feedparser`.
   - Load `/app/data/seen_news.json` (create if not exists).
   - Skip entries whose `link` or `id` already exists in `seen_news.json`.
   - Take up to `MAX_NEWS_PER_RUN` new items. Attempt to fetch full article text with a timeout (`10s`); fallback to RSS summary if blocked.
2. **Generate Script (`src/scripter.py`):**
   - Initialize `OpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY)`.
   - Send title + article body requesting a JSON object with keys: `headline`, `voiceover_script`, `image_prompt`, `social_caption`, `hashtags`.
   - Validate JSON keys before proceeding.
3. **Create Audio & Video (`src/media_gen.py`):**
   - Synthesize `voiceover_script` into `/app/output/<timestamp>_audio.mp3`.
   - Render vertical video `/app/output/<timestamp>_video.mp4` using the configured render provider (include a working local `ffmpeg` fallback that combines a background image/solid canvas, audio track, and burned-in subtitles if `VIDEO_RENDER_API_KEY` is empty).
4. **Approve via Discord or Publish (`src/publisher.py`):**
   - Mark the news item as processed in `seen_news.json` (trim list to `MAX_SEEN_HISTORY`).
   - If `REQUIRE_APPROVAL=true`: Send a `multipart/form-data` POST request to `DISCORD_WEBHOOK_URL` containing a formatted embed/message (`headline`, `social_caption`, source link) AND attach the rendered `.mp4` file (handle Discord's file size limit gracefully by sending file path/link if `.mp4` exceeds 25MB).
   - If `REQUIRE_APPROVAL=false`: Post directly to `TARGET_PLATFORMS` via `SOCIAL_PUBLISHER_PROVIDER`.