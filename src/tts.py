"""Dedicated Text-to-Speech (TTS) synthesis module.

Reads exclusively from `TTS_*` settings on `AppConfig` and never depends on
`LLM_*`, `IMAGE_*`, or `VIDEO_*` credentials or URLs.

Supported `TTS_PROVIDER` values:
- `openai_compatible` (default): `POST {TTS_BASE_URL}/audio/speech`
- `siliconflow`: OpenAI-compatible `POST {TTS_BASE_URL}/audio/speech`
- `openai`: OpenAI `POST {TTS_BASE_URL}/audio/speech`
- `azure`: Azure Speech SSML or Azure OpenAI `/audio/speech`
- `elevenlabs`: ElevenLabs `/v1/text-to-speech/{voice}`
- `deepseek`: DeepSeek Tool API `/tools/tts` (WAV transcoded to target format)
- `gtts`: Local Google Translate TTS fallback (no API key required)
"""

from __future__ import annotations

import logging
import subprocess
import time
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import requests

from src.config import AppConfig

logger = logging.getLogger("tts")

_RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})
_MAX_ATTEMPTS = 3
_BASE_BACKOFF_SEC = 1.5


class TTSError(RuntimeError):
    """Raised when TTS configuration validation or synthesis fails."""


def _model_supports_instructions(provider: str, model: str) -> bool:
    """Return True when the selected provider/model is known to accept `instructions`."""
    m = (model or "").strip().lower()
    if not m:
        return False
    # OpenAI gpt-4o-mini-tts and instruction-capable TTS models
    if "gpt-4o" in m and "tts" in m:
        return True
    if "instruct" in m:
        return True
    if provider == "openai_compatible" and "mini-tts" in m:
        return True
    return False


def validate_tts_config(config: AppConfig) -> None:
    """Validate that required `TTS_*` settings are present for the selected provider."""
    provider = config.tts_provider.lower()
    missing: list[str] = []

    if provider in {"openai_compatible", "siliconflow"}:
        if not config.tts_base_url:
            missing.append("TTS_BASE_URL")
        if not config.tts_api_key:
            missing.append("TTS_API_KEY")
        if not config.tts_model:
            missing.append("TTS_MODEL")
        if not config.tts_voice:
            missing.append("TTS_VOICE")
    elif provider == "openai":
        if not config.tts_api_key:
            missing.append("TTS_API_KEY")
        if not config.tts_voice:
            missing.append("TTS_VOICE")
    elif provider == "azure":
        if not config.tts_base_url:
            missing.append("TTS_BASE_URL")
        if not config.tts_api_key:
            missing.append("TTS_API_KEY")
        if not config.tts_voice:
            missing.append("TTS_VOICE")
    elif provider == "elevenlabs":
        if not config.tts_api_key:
            missing.append("TTS_API_KEY")
        if not config.tts_voice:
            missing.append("TTS_VOICE")
    elif provider == "deepseek":
        if not config.tts_base_url:
            missing.append("TTS_BASE_URL")
        if not config.tts_api_key:
            missing.append("TTS_API_KEY")
    elif provider == "gtts":
        return
    else:
        raise TTSError(f"Unsupported TTS_PROVIDER: {config.tts_provider!r}")

    if missing:
        raise TTSError(
            f"TTS provider {provider!r} is missing required setting(s): {', '.join(missing)}"
        )


def _post_with_retry(
    url: str,
    *,
    headers: dict[str, str],
    timeout: int,
    provider_label: str,
    json_payload: dict[str, Any] | None = None,
    data: bytes | str | None = None,
) -> requests.Response:
    """Execute HTTP POST with exponential backoff on timeouts and HTTP 429/5xx."""
    last_error: Exception | None = None

    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            resp = requests.post(
                url,
                headers=headers,
                json=json_payload,
                data=data,
                timeout=timeout,
            )
        except requests.Timeout as exc:
            last_error = exc
            if attempt < _MAX_ATTEMPTS:
                delay = _BASE_BACKOFF_SEC * (2 ** (attempt - 1))
                logger.warning(
                    "%s TTS request timed out (attempt %d/%d); retrying in %.1fs...",
                    provider_label,
                    attempt,
                    _MAX_ATTEMPTS,
                    delay,
                )
                time.sleep(delay)
                continue
            raise TTSError(
                f"{provider_label} TTS request timed out after {_MAX_ATTEMPTS} attempts."
            ) from exc
        except requests.RequestException as exc:
            last_error = exc
            if attempt < _MAX_ATTEMPTS:
                delay = _BASE_BACKOFF_SEC * (2 ** (attempt - 1))
                logger.warning(
                    "%s TTS network error on attempt %d/%d (%s); retrying in %.1fs...",
                    provider_label,
                    attempt,
                    _MAX_ATTEMPTS,
                    type(exc).__name__,
                    delay,
                )
                time.sleep(delay)
                continue
            raise TTSError(f"{provider_label} TTS request failed: {exc}") from exc

        if resp.status_code in _RETRYABLE_STATUS_CODES:
            body_preview = (resp.text or "")[:300]
            if attempt < _MAX_ATTEMPTS:
                delay = _BASE_BACKOFF_SEC * (2 ** (attempt - 1))
                logger.warning(
                    "%s TTS returned HTTP %d (attempt %d/%d): %s; retrying in %.1fs...",
                    provider_label,
                    resp.status_code,
                    attempt,
                    _MAX_ATTEMPTS,
                    body_preview,
                    delay,
                )
                time.sleep(delay)
                continue
            raise TTSError(
                f"{provider_label} TTS failed with HTTP {resp.status_code} after "
                f"{_MAX_ATTEMPTS} attempts: {body_preview}"
            )

        if resp.status_code >= 400:
            raise TTSError(
                f"{provider_label} TTS failed (HTTP {resp.status_code}): {(resp.text or '')[:300]}"
            )

        return resp

    raise TTSError(f"{provider_label} TTS failed: {last_error}")


def _synthesize_openai_compatible(text: str, audio_path: Path, config: AppConfig) -> None:
    """Synthesize speech via OpenAI-compatible `POST {TTS_BASE_URL}/audio/speech`."""
    base = (config.tts_base_url or "https://api.openai.com/v1").rstrip("/")
    url = base if base.endswith("/audio/speech") else f"{base}/audio/speech"

    headers = {
        "Authorization": f"Bearer {config.tts_api_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": config.tts_model or "tts-1",
        "input": text,
        "voice": config.tts_voice,
        "speed": config.tts_speed,
        "response_format": config.tts_format,
    }
    if config.tts_instructions and _model_supports_instructions(
        config.tts_provider, config.tts_model
    ):
        payload["instructions"] = config.tts_instructions

    logger.info(
        "Calling %s TTS endpoint=%s model=%s voice=%s format=%s speed=%.2f",
        config.tts_provider,
        url,
        payload["model"],
        payload["voice"],
        payload["response_format"],
        payload["speed"],
    )
    resp = _post_with_retry(
        url,
        headers=headers,
        json_payload=payload,
        timeout=config.tts_timeout_sec,
        provider_label=config.tts_provider,
    )
    audio_path.write_bytes(resp.content)


def _synthesize_azure(text: str, audio_path: Path, config: AppConfig) -> None:
    """Synthesize speech via Azure Speech REST API (SSML) or Azure OpenAI `/audio/speech`."""
    base = config.tts_base_url.rstrip("/")
    if "/audio/speech" in base or "/openai/" in base:
        url = base if "/audio/speech" in base else f"{base}/audio/speech"
        headers = {
            "api-key": config.tts_api_key,
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": config.tts_model or "tts-1",
            "input": text,
            "voice": config.tts_voice,
            "speed": config.tts_speed,
            "response_format": config.tts_format,
        }
        if config.tts_instructions and _model_supports_instructions("azure", config.tts_model):
            payload["instructions"] = config.tts_instructions
        resp = _post_with_retry(
            url,
            headers=headers,
            json_payload=payload,
            timeout=config.tts_timeout_sec,
            provider_label="azure",
        )
        audio_path.write_bytes(resp.content)
        return

    # Standard Azure Cognitive Services Speech endpoint
    url = base if base.endswith("/cognitiveservices/v1") else f"{base}/cognitiveservices/v1"
    lang_tag = "th-TH" if config.language.lower().startswith("th") else "en-US"
    rate_pct = int(round((config.tts_speed - 1.0) * 100))
    rate_str = f"{rate_pct:+d}%"
    ssml = (
        f"<speak version='1.0' xml:lang='{lang_tag}'>"
        f"<voice name='{xml_escape(config.tts_voice)}'>"
        f"<prosody rate='{rate_str}'>{xml_escape(text)}</prosody>"
        "</voice></speak>"
    )
    headers = {
        "Ocp-Apim-Subscription-Key": config.tts_api_key,
        "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": "audio-24khz-96kbitrate-mono-mp3",
        "User-Agent": "news-video-bot",
    }
    resp = _post_with_retry(
        url,
        headers=headers,
        data=ssml.encode("utf-8"),
        timeout=config.tts_timeout_sec,
        provider_label="azure",
    )
    audio_path.write_bytes(resp.content)


def _synthesize_elevenlabs(text: str, audio_path: Path, config: AppConfig) -> None:
    base = (config.tts_base_url or "https://api.elevenlabs.io/v1").rstrip("/")
    url = f"{base}/text-to-speech/{config.tts_voice}"
    headers = {
        "xi-api-key": config.tts_api_key,
        "Accept": "audio/mpeg",
        "Content-Type": "application/json",
    }
    payload = {
        "text": text,
        "model_id": config.tts_model or "eleven_multilingual_v2",
        "voice_settings": {
            "stability": config.tts_stability,
            "similarity_boost": 0.75,
        },
    }
    resp = _post_with_retry(
        url,
        headers=headers,
        json_payload=payload,
        timeout=config.tts_timeout_sec,
        provider_label="elevenlabs",
    )
    audio_path.write_bytes(resp.content)


def _synthesize_deepseek(text: str, audio_path: Path, config: AppConfig) -> None:
    """Synthesize speech via DeepSeek Tool API (`POST {TTS_BASE_URL}/tools/tts`)."""
    base = config.tts_base_url.rstrip("/")
    tts_url = base if base.endswith("/tools/tts") else f"{base}/tools/tts"
    headers = {
        "Authorization": f"Bearer {config.tts_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "text": text,
        "voice_id": config.tts_voice or "stella",
        "format": "wav",
        "filter_markdown": True,
    }
    resp = _post_with_retry(
        tts_url,
        headers=headers,
        json_payload=payload,
        timeout=config.tts_timeout_sec,
        provider_label="deepseek",
    )

    tmp_wav = audio_path.with_suffix(".tmp.wav")
    tmp_wav.write_bytes(resp.content)
    try:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(tmp_wav.resolve()),
                "-codec:a",
                "libmp3lame",
                "-qscale:a",
                "2",
                str(audio_path.resolve()),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            raise TTSError(
                f"FFmpeg WAV-to-MP3 conversion failed: {(proc.stderr or '')[-400:]}"
            )
    except FileNotFoundError as exc:
        raise TTSError(
            "ffmpeg binary not found in PATH; required to convert DeepSeek WAV audio to MP3."
        ) from exc
    finally:
        if tmp_wav.exists():
            try:
                tmp_wav.unlink()
            except OSError:
                pass


def _synthesize_gtts(text: str, audio_path: Path, config: AppConfig) -> None:
    try:
        from gtts import gTTS
    except ImportError as exc:
        raise TTSError(
            "gTTS package is not installed; cannot use TTS_PROVIDER='gtts'."
        ) from exc

    tts = gTTS(text=text, lang=config.language.split("-")[0].lower())
    tts.save(str(audio_path))


def synthesize_speech(
    text: str,
    audio_path: Path,
    config: AppConfig,
) -> Path:
    """Synthesize `text` to `audio_path` using the configured `TTS_PROVIDER`."""
    validate_tts_config(config)
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    provider = config.tts_provider.lower()
    logger.info("Synthesizing voiceover via provider=%s into %s", provider, audio_path.name)

    if provider in {"openai_compatible", "siliconflow", "openai"}:
        _synthesize_openai_compatible(text, audio_path, config)
    elif provider == "azure":
        _synthesize_azure(text, audio_path, config)
    elif provider == "elevenlabs":
        _synthesize_elevenlabs(text, audio_path, config)
    elif provider == "deepseek":
        _synthesize_deepseek(text, audio_path, config)
    elif provider == "gtts":
        _synthesize_gtts(text, audio_path, config)
    else:
        raise TTSError(f"Unsupported TTS_PROVIDER: {config.tts_provider!r}")

    if not audio_path.exists() or audio_path.stat().st_size == 0:
        raise TTSError(
            f"TTS provider '{provider}' produced an empty or missing file at {audio_path}"
        )

    logger.info(
        "Saved voiceover audio: %s (%d bytes)",
        audio_path,
        audio_path.stat().st_size,
    )
    return audio_path
