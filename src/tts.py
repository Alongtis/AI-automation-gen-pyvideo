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

import http.client
import io
import logging
import struct
import subprocess
import time
import wave
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import requests

from src.config import AppConfig

logger = logging.getLogger("tts")

_RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})
_MAX_ATTEMPTS = 3
_BASE_BACKOFF_SEC = 1.5

DEEPSEEK_TTS_ALLOWED_FIELDS = frozenset({"text", "voice_id", "format", "filter_markdown"})

MIN_SCENE_SILENCE_GAP_SEC = 0.15
MAX_SCENE_SILENCE_GAP_SEC = 0.35
DEFAULT_SCENE_SILENCE_GAP_SEC = 0.25

# Gentle low-mid warmth + light compression + soft limiter to prevent clipping/distortion
AUDIO_POLISH_FILTER = (
    "equalizer=f=180:width_type=o:width=1.2:g=2.5,"
    "equalizer=f=320:width_type=o:width=1.2:g=1.5,"
    "acompressor=threshold=-18dB:ratio=2.2:attack=15:release=180:makeup=1.5,"
    "alimiter=limit=0.95:attack=5:release=50"
)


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
        "User-Agent": "news-python-video-bot",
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


def _validate_wav_bytes(data: bytes) -> bytes:
    """Validate WAV bytes (including streaming WAVs with 0xFFFFFFFF size sentinel)
    and return normalized WAV bytes with accurate RIFF/data chunk sizes.
    """
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise TTSError("DeepSeek TTS returned invalid or truncated WAV header.")

    riff_size = struct.unpack_from("<I", data, 4)[0]
    is_streaming_riff = riff_size == 0 or riff_size >= 0xFFFFFF00
    if not is_streaming_riff:
        declared_size = riff_size + 8
        # Allow small padding variance, but catch truncated mid-stream cuts
        if declared_size > 44 and len(data) + 16 < declared_size:
            raise TTSError(
                f"DeepSeek TTS WAV stream truncated (received {len(data)} bytes, header declared {declared_size})."
            )

    # Walk WAV chunks to locate 'data' and patch streaming sentinel sizes if needed
    pos = 12
    data_chunk_pos = -1
    data_chunk_size = 0
    while pos + 8 <= len(data):
        chunk_id = data[pos : pos + 4]
        chunk_size = struct.unpack_from("<I", data, pos + 4)[0]
        if chunk_id == b"data":
            data_chunk_pos = pos
            data_chunk_size = chunk_size
            break
        # Advance to next chunk (WAV chunks are word-aligned)
        step = 8 + chunk_size + (chunk_size % 2)
        if step <= 8 or pos + step > len(data):
            break
        pos += step

    if data_chunk_pos != -1:
        actual_payload = len(data) - (data_chunk_pos + 8)
        if actual_payload < 256:
            raise TTSError(
                f"DeepSeek TTS WAV stream has insufficient audio data ({actual_payload} bytes)."
            )
        is_streaming_data = data_chunk_size == 0 or data_chunk_size >= 0xFFFFFF00
        if is_streaming_riff or is_streaming_data:
            buf = bytearray(data)
            struct.pack_into("<I", buf, 4, len(buf) - 8)
            struct.pack_into("<I", buf, data_chunk_pos + 4, actual_payload)
            data = bytes(buf)

    try:
        with wave.open(io.BytesIO(data), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if frames <= 0 or rate <= 0:
                raise TTSError("DeepSeek TTS returned zero-frame WAV audio.")
    except (wave.Error, EOFError) as exc:
        raise TTSError(f"DeepSeek TTS returned unreadable WAV stream: {exc}") from exc

    return data


def _build_deepseek_payload(text: str, config: AppConfig) -> dict[str, Any]:
    """Build payload containing strictly DeepSeek TTS supported fields only."""
    raw_payload: dict[str, Any] = {
        "text": text,
        "voice_id": config.tts_voice or "stella",
        "format": "wav",
        "filter_markdown": True,
    }
    return {k: v for k, v in raw_payload.items() if k in DEEPSEEK_TTS_ALLOWED_FIELDS}


def _post_stream_bytes_with_retry(
    url: str,
    *,
    headers: dict[str, str],
    timeout: int,
    provider_label: str,
    json_payload: dict[str, Any] | None = None,
    expect_wav: bool = False,
) -> bytes:
    """Execute streaming HTTP POST and force retry on mid-stream cuts, truncation, or 429/5xx."""
    last_error: Exception | None = None

    for attempt in range(1, _MAX_ATTEMPTS + 1):
        resp: requests.Response | None = None
        try:
            resp = requests.post(
                url,
                headers=headers,
                json=json_payload,
                timeout=timeout,
                stream=True,
            )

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

            chunks: list[bytes] = []
            for chunk in resp.iter_content(chunk_size=16384):
                if chunk:
                    chunks.append(chunk)
            body = b"".join(chunks)

            content_len_hdr = resp.headers.get("Content-Length")
            if content_len_hdr and content_len_hdr.strip().isdigit():
                expected_len = int(content_len_hdr.strip())
                if len(body) < expected_len:
                    raise requests.exceptions.ChunkedEncodingError(
                        f"Stream interrupted: got {len(body)} of {expected_len} bytes."
                    )

            if not body:
                raise requests.exceptions.ChunkedEncodingError("Empty audio stream received.")

            if expect_wav:
                body = _validate_wav_bytes(body)

            return body
        except (
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
            requests.exceptions.ConnectionError,
            requests.RequestException,
            http.client.IncompleteRead,
            TTSError,
        ) as exc:
            # Do not retry deterministic 4xx client errors (except 408/429 handled above)
            if isinstance(exc, TTSError) and "failed (HTTP 4" in str(exc):
                raise
            last_error = exc
            if attempt < _MAX_ATTEMPTS:
                delay = _BASE_BACKOFF_SEC * (2 ** (attempt - 1))
                logger.warning(
                    "%s TTS stream interrupted/invalid on attempt %d/%d (%s); retrying in %.1fs...",
                    provider_label,
                    attempt,
                    _MAX_ATTEMPTS,
                    exc,
                    delay,
                )
                time.sleep(delay)
                continue
            raise TTSError(
                f"{provider_label} TTS failed after {_MAX_ATTEMPTS} attempts: {exc}"
            ) from exc
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass

    raise TTSError(f"{provider_label} TTS failed: {last_error}")


def _synthesize_deepseek(text: str, audio_path: Path, config: AppConfig) -> None:
    """Synthesize speech via DeepSeek Tool API (`POST {TTS_BASE_URL}/tools/tts`)."""
    base = config.tts_base_url.rstrip("/")
    tts_url = base if base.endswith("/tools/tts") else f"{base}/tools/tts"
    headers = {
        "Authorization": f"Bearer {config.tts_api_key}",
        "Content-Type": "application/json",
    }
    payload = _build_deepseek_payload(text, config)
    wav_bytes = _post_stream_bytes_with_retry(
        tts_url,
        headers=headers,
        json_payload=payload,
        timeout=config.tts_timeout_sec,
        provider_label="deepseek",
        expect_wav=True,
    )

    if audio_path.suffix.lower() == ".wav":
        audio_path.write_bytes(wav_bytes)
        return

    tmp_wav = audio_path.with_suffix(".tmp.wav")
    tmp_wav.write_bytes(wav_bytes)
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


def probe_audio_duration(audio_path: Path, fallback_sec: float = 3.0) -> float:
    """Measure real audio duration in seconds via `ffprobe` (with WAV stdlib fallback)."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        duration = float(proc.stdout.strip())
        if duration > 0:
            return duration
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if audio_path.suffix.lower() == ".wav":
            try:
                with wave.open(str(audio_path), "rb") as wf:
                    frames = wf.getnframes()
                    rate = wf.getframerate()
                    if rate > 0 and frames > 0:
                        return frames / float(rate)
            except (OSError, wave.Error):
                pass
        logger.warning(
            "Could not probe duration of %s (%s); falling back to %.2fs.",
            audio_path.name,
            exc,
            fallback_sec,
        )
    return max(1.5, float(fallback_sec))


def _codec_args_for_format(audio_format: str) -> list[str]:
    fmt = (audio_format or "mp3").lower().lstrip(".")
    if fmt == "wav":
        return ["-codec:a", "pcm_s16le"]
    if fmt == "aac":
        return ["-codec:a", "aac", "-b:a", "192k"]
    if fmt == "opus":
        return ["-codec:a", "libopus", "-b:a", "128k"]
    if fmt == "flac":
        return ["-codec:a", "flac"]
    return ["-codec:a", "libmp3lame", "-qscale:a", "2"]


def polish_audio_file(
    input_path: Path,
    output_path: Path,
    *,
    audio_format: str = "mp3",
    filter_chain: str = AUDIO_POLISH_FILTER,
) -> Path:
    """Apply gentle FFmpeg equalizer + compressor + limiter polish to a single audio file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    in_resolved = input_path.resolve()
    out_resolved = output_path.resolve()
    same_path = in_resolved == out_resolved
    target = output_path.with_suffix(f".polished{output_path.suffix}") if same_path else output_path

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(in_resolved),
        "-af",
        filter_chain,
        *_codec_args_for_format(audio_format),
        str(target.resolve()),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if proc.returncode != 0:
            raise TTSError(f"FFmpeg audio polish failed: {(proc.stderr or '')[-400:]}")
    except FileNotFoundError as exc:
        raise TTSError("ffmpeg binary not found in PATH; required for audio polish.") from exc

    if same_path:
        target.replace(output_path)
    return output_path


def concat_and_polish_scene_audios(
    scene_audio_paths: list[Path],
    output_path: Path,
    *,
    silence_gap_sec: float = DEFAULT_SCENE_SILENCE_GAP_SEC,
    audio_format: str = "mp3",
    filter_chain: str = AUDIO_POLISH_FILTER,
) -> tuple[Path, float]:
    """Concatenate per-scene audio files with short silence gaps, apply FFmpeg polish,
    and measure the actual `duration_sec` of the combined audio file.
    """
    if not scene_audio_paths:
        raise TTSError("Cannot concatenate empty list of scene audio files.")

    clamped_gap = max(MIN_SCENE_SILENCE_GAP_SEC, min(MAX_SCENE_SILENCE_GAP_SEC, float(silence_gap_sec)))
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cmd: list[str] = ["ffmpeg", "-y"]
    for p in scene_audio_paths:
        cmd.extend(["-i", str(p.resolve())])

    filter_parts: list[str] = []
    concat_inputs: list[str] = []
    for idx in range(len(scene_audio_paths)):
        filter_parts.append(
            f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=mono,"
            f"aresample=44100[s{idx}]"
        )
        concat_inputs.append(f"[s{idx}]")
        if idx < len(scene_audio_paths) - 1:
            filter_parts.append(
                f"anullsrc=r=44100:cl=mono:d={clamped_gap:.3f}[g{idx}]"
            )
            concat_inputs.append(f"[g{idx}]")

    total_segments = len(concat_inputs)
    filter_parts.append(
        f"{''.join(concat_inputs)}concat=n={total_segments}:v=0:a=1[cat]"
    )
    filter_parts.append(f"[cat]{filter_chain}[out]")
    filter_complex = ";".join(filter_parts)

    cmd.extend(
        [
            "-filter_complex",
            filter_complex,
            "-map",
            "[out]",
            *_codec_args_for_format(audio_format),
            str(output_path.resolve()),
        ]
    )

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise TTSError(
                f"FFmpeg scene audio concat + polish failed: {(proc.stderr or '')[-400:]}"
            )
    except FileNotFoundError as exc:
        raise TTSError(
            "ffmpeg binary not found in PATH; required to concatenate and polish scene audio."
        ) from exc

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise TTSError(f"Combined polished audio file is missing or empty: {output_path}")

    measured_duration = probe_audio_duration(output_path, fallback_sec=3.0)
    logger.info(
        "Combined %d scene audio(s) with %.2fs silence gaps + FFmpeg polish -> %s (duration_sec=%.2fs)",
        len(scene_audio_paths),
        clamped_gap,
        output_path.name,
        measured_duration,
    )
    return output_path, measured_duration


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
