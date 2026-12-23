"""Centralized environment configuration loader and validator.

Configuration is strictly separated into 4 independent agent groups:
1. Script & Layout Planner Agent (LLM_*)
2. Text-to-Speech Agent (TTS_*)
3. Image Generation Agent (IMAGE_*) — optional supporting visuals
4. Video Rendering / Generation Agent (VIDEO_*) — Remotion default + pluggable AI video stubs

Each agent reads ONLY from its own prefix and NEVER falls back to another agent's
credentials or base URL. Fails fast on startup with descriptive errors when required
variables are missing or invalid.
"""

from __future__ import annotations

import logging
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - fallback if python-dotenv not installed yet
    def load_dotenv(*_args: object, **_kwargs: object) -> bool:
        return False


PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_LLM_SYSTEM_PROMPT = (
    "You are a Thai short-form tech news director and scriptwriter for a vertical 9:16 "
    "motion-graphic video (45-90s). Return strict JSON choosing a visual theme preset and "
    "a varied sequence of scene components (do NOT repeat the same scene type consecutively)."
)

DEFAULT_LLM_USER_PROMPT_TEMPLATE = (
    "Summarize the following news into an engaging Thai video script and design a dynamic "
    "scene-by-scene JSON storyboard:\n\n{news_content}"
)

DEFAULT_TTS_INSTRUCTIONS = (
    "Read clearly like an energetic, modern Thai tech news presenter."
)

DEFAULT_IMAGE_STYLE_PROMPT = (
    "modern editorial tech illustration, dark navy background, subtle cyan/orange accent "
    "lighting, vertical 9:16, clean negative space, no text, no watermark"
)

DEFAULT_IMAGE_NEGATIVE_PROMPT = (
    "text, letters, numbers, logo, watermark, blurry, distorted"
)

DEFAULT_VIDEO_MOTION_PROMPT = (
    "smooth subtle camera motion, cinematic lighting, no text"
)

SUPPORTED_TTS_PROVIDERS = frozenset(
    {
        "openai_compatible",
        "siliconflow",
        "azure",
        "elevenlabs",
        "deepseek",
        "openai",
        "gtts",
    }
)
SUPPORTED_TTS_FORMATS = frozenset({"mp3", "wav", "opus", "aac", "flac", "pcm"})
SUPPORTED_IMAGE_PROVIDERS = frozenset({"siliconflow", "none"})
FUTURE_AI_VIDEO_PROVIDERS = frozenset({"wan", "kling", "seedance", "veo", "siliconflow", "fal"})
SUPPORTED_VIDEO_PROVIDERS = frozenset({"remotion"}) | FUTURE_AI_VIDEO_PROVIDERS

_RESOLUTION_ALIASES = {
    "720p": "720x1280",
    "1080p": "1080x1920",
}


class ConfigError(ValueError):
    """Raised when one or more required environment variables are missing or invalid."""


def setup_logging(level_name: str = "INFO") -> None:
    """Configure root logger to write timestamped, stage-labeled logs to stdout."""
    numeric_level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)-8s | [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
        force=True,
    )


def _get_str(name: str, env: dict[str, str]) -> str:
    return env.get(name, "").strip()


def _get_prompt_str(name: str, default: str, env: dict[str, str]) -> str:
    """Read a prompt/template env var supporting single-line `\\n` escapes and multiline values."""
    if name not in env:
        return default
    raw = env[name].strip()
    if not raw:
        return default
    return raw.replace("\\n", "\n").replace("\\t", "\t")


def _get_optional_prompt_str(name: str, default: str, env: dict[str, str]) -> str:
    """Read an optional prompt var; explicit empty string clears it, unset uses default."""
    if name not in env:
        return default
    raw = env[name].strip()
    if not raw:
        return ""
    return raw.replace("\\n", "\n").replace("\\t", "\t")


def _require_str(name: str, env: dict[str, str], errors: list[str]) -> str:
    val = _get_str(name, env)
    if not val:
        errors.append(f"{name} is required and cannot be empty.")
    return val


def _require_positive_int(name: str, env: dict[str, str], errors: list[str]) -> int:
    raw = _get_str(name, env)
    if not raw:
        errors.append(f"{name} is required and must be a positive integer.")
        return 0
    try:
        value = int(raw)
        if value <= 0:
            raise ValueError
        return value
    except ValueError:
        errors.append(f"{name} must be a positive integer (got {raw!r}).")
        return 0


def _parse_optional_positive_int(
    name: str, default: int, env: dict[str, str], errors: list[str]
) -> int:
    raw = _get_str(name, env)
    if not raw:
        return default
    try:
        value = int(raw)
        if value <= 0:
            raise ValueError
        return value
    except ValueError:
        errors.append(f"{name} must be a positive integer (got {raw!r}).")
        return default


def _parse_float_range(
    name: str,
    default: float,
    min_val: float,
    max_val: float,
    env: dict[str, str],
    errors: list[str],
) -> float:
    raw = _get_str(name, env)
    if not raw:
        return default
    try:
        value = float(raw)
        if not (min_val <= value <= max_val):
            raise ValueError
        return value
    except ValueError:
        errors.append(
            f"{name} must be a number between {min_val} and {max_val} (got {raw!r})."
        )
        return default


def _require_bool(name: str, env: dict[str, str], errors: list[str]) -> bool:
    raw = _get_str(name, env).lower()
    if raw in {"true", "1", "yes", "on"}:
        return True
    if raw in {"false", "0", "no", "off"}:
        return False
    errors.append(f"{name} is required and must be 'true' or 'false' (got {raw!r}).")
    return True


def _is_container_env() -> bool:
    return Path("/.dockerenv").exists() or (os.name != "nt" and Path("/app").exists())


def _resolve_storage_dir(env_var: str, container_subdir: str, env: dict[str, str]) -> Path:
    configured = _get_str(env_var, env)
    if configured:
        normalized = configured.replace("\\", "/").rstrip("/")
        if normalized == f"/app/{container_subdir}" and not _is_container_env():
            return PROJECT_ROOT / container_subdir
        return Path(configured)

    if _is_container_env():
        return Path("/app") / container_subdir
    return PROJECT_ROOT / container_subdir


@dataclass(frozen=True)
class AppConfig:
    """Validated, immutable runtime configuration."""

    # 0. News Ingestion & Schedule
    news_rss_url: str
    run_interval_minutes: int
    max_news_per_run: int
    max_seen_history: int

    # 1. Script & Layout Planner Agent (LLM)
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_system_prompt: str
    llm_user_prompt_template: str
    script_duration_sec: int
    script_tone: str
    language: str

    # 2. Text-to-Speech Agent (TTS)
    tts_provider: str
    tts_base_url: str
    tts_api_key: str
    tts_model: str
    tts_voice: str
    tts_speed: float
    tts_format: str
    tts_timeout_sec: int
    tts_instructions: str
    tts_stability: float

    # 3. Image Generation Agent (Optional Supporting Visuals)
    image_provider: str
    image_base_url: str
    image_api_key: str
    image_model: str
    image_size: str
    image_timeout_sec: int
    image_style_prompt: str
    image_negative_prompt: str

    # 4. Video Rendering / Generation Agent (Video)
    video_provider: str
    video_base_url: str
    video_api_key: str
    video_model: str
    video_resolution: str
    video_fps: int
    video_timeout_sec: int
    video_motion_prompt: str
    channel_name: str
    require_render_preview: bool

    # 5. Approval (Discord) & Social Publishing
    require_approval: bool
    discord_webhook_url: str
    discord_mention_role_id: str
    social_publisher_provider: str
    social_publisher_api_key: str
    target_platforms: tuple[str, ...]
    facebook_page_id: str
    facebook_page_access_token: str
    facebook_graph_version: str
    facebook_label_ai_content: bool
    publish_targets: tuple[str, ...]
    youtube_client_id: str
    youtube_client_secret: str
    youtube_refresh_token: str
    youtube_privacy_status: str
    youtube_category_id: str
    tiktok_client_key: str
    tiktok_client_secret: str
    tiktok_refresh_token: str
    tiktok_privacy_level: str

    # 6. Storage & Runtime
    data_dir: Path
    output_dir: Path
    seen_news_path: Path
    http_timeout_sec: int
    log_level: str

    @property
    def video_dimensions(self) -> tuple[int, int]:
        """Return target `(width, height)` pixels parsed from `VIDEO_RESOLUTION`."""
        parts = self.video_resolution.lower().split("x")
        return (int(parts[0]), int(parts[1]))


def load_config(
    env_file: Optional[Path] = None,
    environ: Optional[dict[str, str]] = None,
    ensure_dirs: bool = True,
    dry_run: bool = False,
) -> AppConfig:
    """Load and validate all configuration parameters from environment variables."""
    if environ is None:
        dotenv_path = env_file if env_file is not None else (PROJECT_ROOT / ".env")
        if dotenv_path.exists():
            load_dotenv(dotenv_path=dotenv_path, override=False)
        env = dict(os.environ)
    else:
        env = dict(environ)

    errors: list[str] = []

    # === 0. News Ingestion & Schedule ===
    if dry_run:
        news_rss_url = _get_str("NEWS_RSS_URL", env) or "https://example.com/rss"
        run_interval_minutes = _parse_optional_positive_int("RUN_INTERVAL_MINUTES", 120, env, errors)
        max_news_per_run = _parse_optional_positive_int("MAX_NEWS_PER_RUN", 1, env, errors)
        max_seen_history = _parse_optional_positive_int("MAX_SEEN_HISTORY", 500, env, errors)
    else:
        news_rss_url = _require_str("NEWS_RSS_URL", env, errors)
        run_interval_minutes = _require_positive_int("RUN_INTERVAL_MINUTES", env, errors)
        max_news_per_run = _require_positive_int("MAX_NEWS_PER_RUN", env, errors)
        max_seen_history = _require_positive_int("MAX_SEEN_HISTORY", env, errors)

    # === 1. Script & Layout Planner Agent (LLM_*) ===
    if dry_run:
        llm_base_url = _get_str("LLM_BASE_URL", env) or "https://api.deepseek.com/v1"
        llm_model = _get_str("LLM_MODEL", env) or "deepseek-chat"
        llm_api_key = _get_str("LLM_API_KEY", env)
    else:
        llm_base_url = _require_str("LLM_BASE_URL", env, errors)
        llm_model = _require_str("LLM_MODEL", env, errors)
        llm_api_key = _require_str("LLM_API_KEY", env, errors)

    llm_system_prompt = _get_prompt_str("LLM_SYSTEM_PROMPT", DEFAULT_LLM_SYSTEM_PROMPT, env)
    llm_user_prompt_template = _get_prompt_str(
        "LLM_USER_PROMPT_TEMPLATE", DEFAULT_LLM_USER_PROMPT_TEMPLATE, env
    )
    script_duration_sec = _parse_optional_positive_int("SCRIPT_DURATION_SEC", 60, env, errors)
    script_tone = (
        _get_str("SCRIPT_TONE", env)
        or "กระชับ น่าสนใจ เข้าใจง่าย เหมือนเล่าข่าวเทคโนโลยีให้เพื่อนฟัง"
    )
    language = _get_str("LANGUAGE", env) or "th"

    # === 2. Text-to-Speech Agent (TTS_*) — strictly independent from LLM_* ===
    tts_provider = (_get_str("TTS_PROVIDER", env) or "openai_compatible").lower()
    tts_base_url = _get_str("TTS_BASE_URL", env)
    tts_api_key = _get_str("TTS_API_KEY", env)
    tts_model = _get_str("TTS_MODEL", env)
    tts_voice = _get_str("TTS_VOICE", env)
    tts_speed = _parse_float_range("TTS_SPEED", 1.0, 0.25, 4.0, env, errors)
    tts_format = (_get_str("TTS_FORMAT", env) or "mp3").lower()
    tts_timeout_sec = _parse_optional_positive_int("TTS_TIMEOUT_SEC", 120, env, errors)
    tts_instructions = _get_optional_prompt_str(
        "TTS_INSTRUCTIONS", DEFAULT_TTS_INSTRUCTIONS, env
    )
    tts_stability = _parse_float_range("TTS_STABILITY", 0.5, 0.0, 1.0, env, errors)

    if tts_format not in SUPPORTED_TTS_FORMATS:
        errors.append(
            f"TTS_FORMAT must be one of {sorted(SUPPORTED_TTS_FORMATS)} (got {tts_format!r})."
        )

    if tts_provider not in SUPPORTED_TTS_PROVIDERS:
        errors.append(
            f"TTS_PROVIDER must be one of {sorted(SUPPORTED_TTS_PROVIDERS)} (got {tts_provider!r})."
        )
    elif not dry_run:
        if tts_provider in {"openai_compatible", "siliconflow"}:
            if not tts_base_url:
                errors.append(
                    f"TTS_BASE_URL must be explicitly set when TTS_PROVIDER={tts_provider!r} "
                    "(it does not fall back to LLM_BASE_URL)."
                )
            if not tts_api_key:
                errors.append(
                    f"TTS_API_KEY is required when TTS_PROVIDER={tts_provider!r} "
                    "(separate from LLM_API_KEY)."
                )
            if not tts_model:
                errors.append(f"TTS_MODEL is required when TTS_PROVIDER={tts_provider!r}.")
            if not tts_voice:
                errors.append(f"TTS_VOICE is required when TTS_PROVIDER={tts_provider!r}.")
        elif tts_provider == "azure":
            if not tts_base_url:
                errors.append("TTS_BASE_URL is required when TTS_PROVIDER='azure'.")
            if not tts_api_key:
                errors.append("TTS_API_KEY is required when TTS_PROVIDER='azure'.")
            if not tts_voice:
                errors.append("TTS_VOICE is required when TTS_PROVIDER='azure'.")
        elif tts_provider == "elevenlabs":
            if not tts_api_key:
                errors.append("TTS_API_KEY is required when TTS_PROVIDER='elevenlabs'.")
            if not tts_voice:
                errors.append("TTS_VOICE is required when TTS_PROVIDER='elevenlabs'.")
            if not tts_model:
                tts_model = "eleven_multilingual_v2"
        elif tts_provider == "deepseek":
            if not tts_base_url:
                errors.append(
                    "TTS_BASE_URL must be explicitly set when TTS_PROVIDER='deepseek' "
                    "(does not fall back to LLM_BASE_URL)."
                )
            if not tts_api_key:
                errors.append(
                    "TTS_API_KEY is required when TTS_PROVIDER='deepseek' "
                    "(separate from LLM_API_KEY)."
                )
            if not tts_voice:
                tts_voice = "stella"
        elif tts_provider == "openai":
            if not tts_base_url:
                tts_base_url = "https://api.openai.com/v1"
            if not tts_api_key:
                errors.append("TTS_API_KEY is required when TTS_PROVIDER='openai'.")
            if not tts_model:
                tts_model = "tts-1"
            if not tts_voice:
                errors.append("TTS_VOICE is required when TTS_PROVIDER='openai'.")

    # === 3. Image Generation Agent (IMAGE_*) — optional supporting visuals ===
    image_provider = (_get_str("IMAGE_PROVIDER", env) or "none").lower()
    image_base_url = _get_str("IMAGE_BASE_URL", env) or "https://api.siliconflow.com/v1"
    image_api_key = _get_str("IMAGE_API_KEY", env)
    image_model = _get_str("IMAGE_MODEL", env) or "Qwen/Qwen-Image"
    image_size = _get_str("IMAGE_SIZE", env) or "720x1280"
    image_timeout_sec = _parse_optional_positive_int("IMAGE_TIMEOUT_SEC", 120, env, errors)
    image_style_prompt = _get_prompt_str("IMAGE_STYLE_PROMPT", DEFAULT_IMAGE_STYLE_PROMPT, env)
    image_negative_prompt = _get_optional_prompt_str(
        "IMAGE_NEGATIVE_PROMPT", DEFAULT_IMAGE_NEGATIVE_PROMPT, env
    )

    if not re.fullmatch(r"[1-9]\d*x[1-9]\d*", image_size):
        errors.append(
            f"IMAGE_SIZE must be in 'WxH' positive integer format (e.g. '720x1280', got {image_size!r})."
        )

    if image_provider not in SUPPORTED_IMAGE_PROVIDERS:
        errors.append(
            f"IMAGE_PROVIDER must be one of {sorted(SUPPORTED_IMAGE_PROVIDERS)} "
            f"(got {image_provider!r})."
        )

    # === 4. Video Rendering / Generation Agent (VIDEO_*) ===
    video_provider = (_get_str("VIDEO_PROVIDER", env) or "remotion").lower()
    video_base_url = _get_str("VIDEO_BASE_URL", env)
    video_api_key = _get_str("VIDEO_API_KEY", env)
    video_model = _get_str("VIDEO_MODEL", env)
    raw_resolution = (_get_str("VIDEO_RESOLUTION", env) or "1080x1920").lower()
    video_resolution = _RESOLUTION_ALIASES.get(raw_resolution, raw_resolution)
    video_fps = _parse_optional_positive_int("VIDEO_FPS", 30, env, errors)
    video_timeout_sec = _parse_optional_positive_int("VIDEO_TIMEOUT_SEC", 300, env, errors)
    video_motion_prompt = _get_prompt_str("VIDEO_MOTION_PROMPT", DEFAULT_VIDEO_MOTION_PROMPT, env)
    channel_name = _get_str("CHANNEL_NAME", env) or "ALONG TECH NEWS"
    raw_preview = _get_str("REQUIRE_RENDER_PREVIEW", env).lower()
    require_render_preview = raw_preview in {"true", "1", "yes", "on"}

    if not re.fullmatch(r"[1-9]\d*x[1-9]\d*", video_resolution):
        errors.append(
            f"VIDEO_RESOLUTION must be in 'WxH' format (e.g. '1080x1920', got {video_resolution!r})."
        )

    if video_provider not in SUPPORTED_VIDEO_PROVIDERS:
        errors.append(
            f"VIDEO_PROVIDER must be one of {sorted(SUPPORTED_VIDEO_PROVIDERS)} "
            f"(got {video_provider!r})."
        )

    # === 5. Approval (Discord) & Social Publishing ===
    if dry_run:
        raw_req = _get_str("REQUIRE_APPROVAL", env).lower()
        require_approval = raw_req not in {"false", "0", "no", "off"}
    else:
        require_approval = _require_bool("REQUIRE_APPROVAL", env, errors)

    discord_webhook_url = _get_str("DISCORD_WEBHOOK_URL", env)
    discord_mention_role_id = _get_str("DISCORD_MENTION_ROLE_ID", env)
    social_publisher_provider = _get_str("SOCIAL_PUBLISHER_PROVIDER", env).lower()
    social_publisher_api_key = _get_str("SOCIAL_PUBLISHER_API_KEY", env)
    facebook_page_id = _get_str("FACEBOOK_PAGE_ID", env)
    facebook_page_access_token = (
        _get_str("FACEBOOK_PAGE_ACCESS_TOKEN", env) or social_publisher_api_key
    )
    facebook_graph_version = _get_str("FACEBOOK_GRAPH_VERSION", env) or "v21.0"
    raw_fb_ai_label = _get_str("FACEBOOK_LABEL_AI_CONTENT", env).lower()
    facebook_label_ai_content = raw_fb_ai_label not in {"false", "0", "no", "off"}
    raw_platforms = _get_str("TARGET_PLATFORMS", env)
    target_platforms = tuple(
        p.strip().lower() for p in raw_platforms.split(",") if p.strip()
    )

    youtube_client_id = _get_str("YOUTUBE_CLIENT_ID", env)
    youtube_client_secret = _get_str("YOUTUBE_CLIENT_SECRET", env)
    youtube_refresh_token = _get_str("YOUTUBE_REFRESH_TOKEN", env)
    youtube_privacy_status = (_get_str("YOUTUBE_PRIVACY_STATUS", env) or "public").lower()
    youtube_category_id = _get_str("YOUTUBE_CATEGORY_ID", env) or "25"
    tiktok_client_key = _get_str("TIKTOK_CLIENT_KEY", env)
    tiktok_client_secret = _get_str("TIKTOK_CLIENT_SECRET", env)
    tiktok_refresh_token = _get_str("TIKTOK_REFRESH_TOKEN", env)
    tiktok_privacy_level = (_get_str("TIKTOK_PRIVACY_LEVEL", env) or "SELF_ONLY").upper()

    publish_targets = tuple(
        dict.fromkeys(
            p.strip().lower() for p in social_publisher_provider.split(",") if p.strip()
        )
    )
    allowed_targets = {"facebook", "youtube", "tiktok", "ayrshare"}

    if youtube_privacy_status not in {"public", "unlisted", "private"}:
        errors.append(
            f"YOUTUBE_PRIVACY_STATUS must be public, unlisted, or private (got {youtube_privacy_status!r})."
        )
    if tiktok_privacy_level not in {
        "PUBLIC_TO_EVERYONE",
        "MUTUAL_FOLLOW_FRIENDS",
        "FOLLOWER_OF_CREATOR",
        "SELF_ONLY",
    }:
        errors.append(
            "TIKTOK_PRIVACY_LEVEL must be PUBLIC_TO_EVERYONE, MUTUAL_FOLLOW_FRIENDS, "
            f"FOLLOWER_OF_CREATOR, or SELF_ONLY (got {tiktok_privacy_level!r})."
        )

    if not dry_run:
        if require_approval:
            if not discord_webhook_url:
                errors.append("DISCORD_WEBHOOK_URL is required when REQUIRE_APPROVAL='true'.")
        else:
            if not publish_targets:
                errors.append(
                    "SOCIAL_PUBLISHER_PROVIDER is required when REQUIRE_APPROVAL='false' "
                    "(e.g. 'facebook,youtube,tiktok')."
                )
            unknown = [t for t in publish_targets if t not in allowed_targets]
            if unknown:
                errors.append(
                    f"SOCIAL_PUBLISHER_PROVIDER contains unsupported value(s): {', '.join(unknown)} "
                    "(allowed: facebook, youtube, tiktok, ayrshare)."
                )
            if "facebook" in publish_targets:
                if not facebook_page_id:
                    errors.append("FACEBOOK_PAGE_ID is required when publishing to 'facebook'.")
                if not facebook_page_access_token:
                    errors.append(
                        "FACEBOOK_PAGE_ACCESS_TOKEN is required when publishing to 'facebook'."
                    )
            if "youtube" in publish_targets:
                for name, val in (
                    ("YOUTUBE_CLIENT_ID", youtube_client_id),
                    ("YOUTUBE_CLIENT_SECRET", youtube_client_secret),
                    ("YOUTUBE_REFRESH_TOKEN", youtube_refresh_token),
                ):
                    if not val:
                        errors.append(f"{name} is required when publishing to 'youtube'.")
            if "tiktok" in publish_targets:
                for name, val in (
                    ("TIKTOK_CLIENT_KEY", tiktok_client_key),
                    ("TIKTOK_CLIENT_SECRET", tiktok_client_secret),
                    ("TIKTOK_REFRESH_TOKEN", tiktok_refresh_token),
                ):
                    if not val:
                        errors.append(f"{name} is required when publishing to 'tiktok'.")
            if "ayrshare" in publish_targets:
                if not social_publisher_api_key:
                    errors.append(
                        "SOCIAL_PUBLISHER_API_KEY is required when publishing via 'ayrshare'."
                    )
                if not target_platforms:
                    errors.append(
                        "TARGET_PLATFORMS is required (comma-separated) when publishing via 'ayrshare'."
                    )

    # === 6. Storage & Runtime ===
    data_dir = _resolve_storage_dir("DATA_DIR", "data", env)
    output_dir = _resolve_storage_dir("OUTPUT_DIR", "output", env)
    http_timeout_sec = _parse_optional_positive_int("HTTP_TIMEOUT_SEC", 10, env, errors)
    log_level = _get_str("LOG_LEVEL", env).upper() or "INFO"

    if errors:
        bullet_list = "\n  - ".join(errors)
        raise ConfigError(
            f"Configuration validation failed ({len(errors)} error(s)):\n  - {bullet_list}"
        )

    if ensure_dirs:
        data_dir.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)

    return AppConfig(
        news_rss_url=news_rss_url,
        run_interval_minutes=run_interval_minutes,
        max_news_per_run=max_news_per_run,
        max_seen_history=max_seen_history,
        llm_base_url=llm_base_url,
        llm_api_key=llm_api_key,
        llm_model=llm_model,
        llm_system_prompt=llm_system_prompt,
        llm_user_prompt_template=llm_user_prompt_template,
        script_duration_sec=script_duration_sec,
        script_tone=script_tone,
        language=language,
        tts_provider=tts_provider,
        tts_base_url=tts_base_url,
        tts_api_key=tts_api_key,
        tts_model=tts_model,
        tts_voice=tts_voice,
        tts_speed=tts_speed,
        tts_format=tts_format,
        tts_timeout_sec=tts_timeout_sec,
        tts_instructions=tts_instructions,
        tts_stability=tts_stability,
        image_provider=image_provider,
        image_base_url=image_base_url,
        image_api_key=image_api_key,
        image_model=image_model,
        image_size=image_size,
        image_timeout_sec=image_timeout_sec,
        image_style_prompt=image_style_prompt,
        image_negative_prompt=image_negative_prompt,
        video_provider=video_provider,
        video_base_url=video_base_url,
        video_api_key=video_api_key,
        video_model=video_model,
        video_resolution=video_resolution,
        video_fps=video_fps,
        video_timeout_sec=video_timeout_sec,
        video_motion_prompt=video_motion_prompt,
        channel_name=channel_name,
        require_render_preview=require_render_preview,
        require_approval=require_approval,
        discord_webhook_url=discord_webhook_url,
        discord_mention_role_id=discord_mention_role_id,
        social_publisher_provider=social_publisher_provider,
        social_publisher_api_key=social_publisher_api_key,
        target_platforms=target_platforms,
        facebook_page_id=facebook_page_id,
        facebook_page_access_token=facebook_page_access_token,
        facebook_graph_version=facebook_graph_version,
        facebook_label_ai_content=facebook_label_ai_content,
        publish_targets=publish_targets,
        youtube_client_id=youtube_client_id,
        youtube_client_secret=youtube_client_secret,
        youtube_refresh_token=youtube_refresh_token,
        youtube_privacy_status=youtube_privacy_status,
        youtube_category_id=youtube_category_id,
        tiktok_client_key=tiktok_client_key,
        tiktok_client_secret=tiktok_client_secret,
        tiktok_refresh_token=tiktok_refresh_token,
        tiktok_privacy_level=tiktok_privacy_level,
        data_dir=data_dir,
        output_dir=output_dir,
        seen_news_path=data_dir / "seen_news.json",
        http_timeout_sec=http_timeout_sec,
        log_level=log_level,
    )
