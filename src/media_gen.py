"""Media pipeline orchestrator connecting TTS, optional Image Generation, and Remotion Video.

Coordinates the 3 media agents while keeping each strictly isolated:
- TTS synthesis (`src/tts.py`, reading `TTS_*`) — generates per-scene audio and measures exact duration
- Optional supporting image generation (`src/image_gen.py`, reading `IMAGE_*`)
- Pluggable video rendering (`src/video_provider.py`, reading `VIDEO_*`, default `remotion`)

Supports `--dry-run` mock mode with zero external API calls, generating valid local
WAV audio per scene (pure Python `wave`, no external binary needed) and rendering all 6
Remotion scene components to verify visuals and Thai typography.
"""

from __future__ import annotations

import logging
import math
import shutil
import struct
import subprocess
import wave
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import requests

from src.config import AppConfig
from src.scripter import VideoScript
from src.tts import (
    DEFAULT_SCENE_SILENCE_GAP_SEC,
    TTSError,
    concat_and_polish_scene_audios,
    polish_audio_file,
    probe_audio_duration,
    synthesize_speech,
)
from src.video_provider import VideoRenderError, render_remotion_preview_stills, render_video

logger = logging.getLogger("media_gen")

INTRO_DURATION_SEC = 2.0
OUTRO_DURATION_SEC = 3.0
SCENE_PADDING_SEC = DEFAULT_SCENE_SILENCE_GAP_SEC
PENDING_PREVIEW_FILENAME = "pending_preview.json"


class MediaGenerationError(RuntimeError):
    """Raised when TTS synthesis, image generation, or video rendering fails."""


@dataclass(frozen=True)
class GeneratedMedia:
    """Paths and metadata for generated audio and video artifacts."""

    timestamp: str
    audio_path: Path
    video_path: Path
    duration_sec: float
    renderer_used: str
    props_path: Optional[Path] = None


def _generate_unique_timestamp(output_dir: Path) -> str:
    base = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = base
    counter = 1
    while (output_dir / f"{candidate}_video.mp4").exists():
        candidate = f"{base}_{counter:02d}"
        counter += 1
    return candidate


def _write_dry_run_wav(target_path: Path, duration_sec: float = 2.6, freq_hz: float = 330.0) -> Path:
    """Generate a gentle, valid PCM WAV audio clip using Python stdlib (no ffmpeg required)."""
    sample_rate = 22050
    num_samples = int(sample_rate * duration_sec)
    amplitude = 900  # soft background chime (~2.7% full scale)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(target_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            t = i / sample_rate
            # Soft fade-in / fade-out envelope so clips never click
            env = min(1.0, t / 0.15, max(0.0, (duration_sec - t) / 0.15))
            sample = int(amplitude * env * math.sin(2.0 * math.pi * freq_hz * t))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return target_path


_NEWS_IMAGE_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
_IMAGE_SCENE_PREFERENCE = frozenset({"hero_chips", "quote_card", "numbered_list", "checklist"})


def _download_news_image(
    url: str,
    target_stem_path: Path,
    timeout_sec: int = 12,
) -> Optional[Path]:
    """Download a real image from a news article and verify it is a valid non-tiny image."""
    if not url or not url.startswith(("http://", "https://")):
        return None
    try:
        resp = requests.get(
            url,
            headers={
                "User-Agent": _NEWS_IMAGE_USER_AGENT,
                "Accept": "image/avif,image/webp,image/png,image/jpeg,*/*;q=0.8",
            },
            timeout=timeout_sec,
            allow_redirects=True,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        logger.info("Skipping news image %s (%s).", url, exc)
        return None

    content_type = (resp.headers.get("Content-Type") or "").lower().split(";")[0].strip()
    ext_map = {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }
    ext = ext_map.get(content_type)
    if not ext:
        lower_url = url.lower().split("?")[0]
        for candidate in (".jpg", ".jpeg", ".png", ".webp"):
            if lower_url.endswith(candidate):
                ext = ".jpg" if candidate == ".jpeg" else candidate
                break
    if not ext:
        logger.info("Skipping non-raster news image %s (Content-Type=%r).", url, content_type)
        return None

    raw = resp.content or b""
    if len(raw) < 4096 or len(raw) > 12_000_000:
        logger.info("Skipping news image %s (unexpected size=%d bytes).", url, len(raw))
        return None

    out_path = target_stem_path.with_suffix(ext)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(raw)
    return out_path


def prepare_media_job(
    script: VideoScript,
    config: AppConfig,
    timestamp: Optional[str] = None,
    dry_run: bool = False,
    news_image_urls: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Generate per-scene TTS audio, optional visuals, and `props.json` without rendering MP4 yet."""
    config.output_dir.mkdir(parents=True, exist_ok=True)
    ts = timestamp or _generate_unique_timestamp(config.output_dir)
    job_dir = config.output_dir / f"job_{ts}"
    job_dir.mkdir(parents=True, exist_ok=True)

    video_path = config.output_dir / f"{ts}_video.mp4"
    fps = config.video_fps
    intro_frames = int(round(INTRO_DURATION_SEC * fps))
    outro_frames = int(round(OUTRO_DURATION_SEC * fps))

    staged_files: dict[str, Path] = {}
    scene_props: list[dict[str, Any]] = []
    primary_audio_path: Optional[Path] = None
    total_scene_sec = 0.0

    downloaded_news_images: list[str] = []
    if not dry_run and news_image_urls:
        for img_idx, url in enumerate(news_image_urls, start=1):
            if len(downloaded_news_images) >= 3:
                break
            saved_news_img = _download_news_image(
                url,
                job_dir / f"news_img_{img_idx}",
                timeout_sec=max(10, config.http_timeout_sec),
            )
            if saved_news_img and saved_news_img.exists():
                staged_files[saved_news_img.name] = saved_news_img
                downloaded_news_images.append(f"media/{ts}/{saved_news_img.name}")
        if downloaded_news_images:
            logger.info(
                "Downloaded %d real news image(s) for storyboard visuals.",
                len(downloaded_news_images),
            )

    news_img_cursor = 0
    raw_scene_audio_files: list[Path] = []

    for idx, scene in enumerate(script.scenes, start=1):
        if dry_run:
            audio_filename = f"scene_{idx}.wav"
            audio_file = job_dir / audio_filename
            _write_dry_run_wav(audio_file, duration_sec=2.8, freq_hz=260.0 + idx * 35.0)
            raw_scene_audio_files.append(audio_file)
        else:
            raw_ext = "wav" if config.tts_provider == "deepseek" else config.tts_format
            raw_audio_file = job_dir / f"scene_{idx}_raw.{raw_ext}"
            audio_filename = f"scene_{idx}.{config.tts_format}"
            audio_file = job_dir / audio_filename
            try:
                synthesize_speech(scene.narration, raw_audio_file, config)
                polish_audio_file(
                    raw_audio_file,
                    audio_file,
                    audio_format=config.tts_format,
                )
            except TTSError as exc:
                raise MediaGenerationError(f"Scene {idx} TTS failed: {exc}") from exc
            raw_scene_audio_files.append(raw_audio_file)

        if primary_audio_path is None:
            primary_audio_path = audio_file

        staged_files[audio_filename] = audio_file
        measured_sec = probe_audio_duration(audio_file, fallback_sec=4.0)
        scene_sec = measured_sec + SCENE_PADDING_SEC
        scene_frames = max(int(round(2.0 * fps)), math.ceil(scene_sec * fps))
        total_scene_sec += scene_frames / float(fps)

        image_rel_path: Optional[str] = None
        if downloaded_news_images and scene.type in _IMAGE_SCENE_PREFERENCE:
            if news_img_cursor < len(downloaded_news_images):
                image_rel_path = downloaded_news_images[news_img_cursor]
                news_img_cursor += 1
            elif scene.type == "quote_card":
                image_rel_path = downloaded_news_images[0]

        if (
            image_rel_path is None
            and not dry_run
            and scene.image_prompt
            and config.image_provider == "siliconflow"
            and config.image_api_key
        ):
            from src.image_gen import ImageGenerationError, generate_supporting_image

            img_filename = f"scene_{idx}.png"
            img_file = job_dir / img_filename
            try:
                saved = generate_supporting_image(scene.image_prompt, img_file, config)
                if saved and saved.exists():
                    staged_files[img_filename] = saved
                    image_rel_path = f"media/{ts}/{img_filename}"
            except ImageGenerationError as exc:
                logger.warning(
                    "Optional supporting image for scene %d failed (%s); continuing with motion graphics.",
                    idx,
                    exc,
                )

        scene_props.append(
            {
                "type": scene.type,
                "narration": scene.narration,
                "data": scene.data,
                "mood": scene.mood,
                "beat_mood": scene.beat_mood,
                "emphasis": scene.emphasis,
                "accent_override": scene.accent_override,
                "show_mascot": scene.show_mascot,
                "mascot_side": "left" if (idx - 1) % 2 == 0 else "right",
                "durationInFrames": scene_frames,
                "audioSrc": f"media/{ts}/{audio_filename}",
                "imageSrc": image_rel_path,
            }
        )

    combined_voiceover_sec: Optional[float] = None
    if not dry_run and raw_scene_audio_files:
        combined_audio_file = job_dir / f"voiceover_combined.{config.tts_format}"
        try:
            primary_audio_path, combined_voiceover_sec = concat_and_polish_scene_audios(
                raw_scene_audio_files,
                combined_audio_file,
                silence_gap_sec=SCENE_PADDING_SEC,
                audio_format=config.tts_format,
            )
        except TTSError as exc:
            raise MediaGenerationError(
                f"Combined scene audio concat/polish failed: {exc}"
            ) from exc

    props: dict[str, Any] = {
        "theme": script.theme,
        "theme_id": script.theme,
        "badge": script.badge,
        "headline": script.headline,
        "date_label": script.date_label,
        "channel_name": config.channel_name,
        "fps": fps,
        "introDurationInFrames": intro_frames,
        "outroDurationInFrames": outro_frames,
        "scenes": scene_props,
        "outro": {
            "title": script.outro.title,
            "cta": script.outro.cta,
        },
    }

    measured_voiceover_sec = (
        combined_voiceover_sec if combined_voiceover_sec is not None else total_scene_sec
    )
    total_duration = INTRO_DURATION_SEC + measured_voiceover_sec + OUTRO_DURATION_SEC

    return {
        "timestamp": ts,
        "dry_run": dry_run,
        "job_dir": str(job_dir),
        "video_path": str(video_path),
        "primary_audio_path": str(primary_audio_path or (job_dir / "scene_1.wav")),
        "duration_sec": round(total_duration, 2),
        "staged_files": {k: str(v) for k, v in staged_files.items()},
        "props": props,
        "clips": [],
    }


def build_preview_stills(
    manifest: dict[str, Any],
    config: AppConfig,
    only_clip_index: Optional[int] = None,
) -> dict[str, Any]:
    """Render Remotion JPEG preview stills for a prepared manifest (all clips or 1 clip)."""
    job_dir = Path(manifest["job_dir"])
    previews_dir = job_dir / "previews"
    staged_files = {k: Path(v) for k, v in (manifest.get("staged_files") or {}).items()}
    try:
        clips = render_remotion_preview_stills(
            props=manifest["props"],
            previews_dir=previews_dir,
            work_dir=job_dir,
            config=config,
            job_id=str(manifest["timestamp"]),
            staged_files=staged_files,
            only_clip_index=only_clip_index,
        )
    except (VideoRenderError, NotImplementedError) as exc:
        raise MediaGenerationError(str(exc)) from exc

    ts = str(manifest["timestamp"])
    for clip in clips:
        clip["preview_url"] = f"/preview-assets/job_{ts}/previews/{clip['preview_file']}"
        if clip.get("audio_file"):
            clip["audio_url"] = f"/preview-assets/job_{ts}/{clip['audio_file']}"
        else:
            clip["audio_url"] = None

    manifest["clips"] = clips
    manifest["updated_at"] = datetime.now().isoformat(timespec="seconds")
    return manifest


def render_prepared_media(
    manifest: dict[str, Any],
    config: AppConfig,
    cleanup_job_dir: bool = True,
) -> GeneratedMedia:
    """Render final MP4 from a prepared (and optionally user-edited) manifest."""
    ts = str(manifest["timestamp"])
    dry_run = bool(manifest.get("dry_run", False))
    job_dir = Path(manifest["job_dir"])
    video_path = Path(manifest["video_path"])
    primary_audio_path = Path(manifest.get("primary_audio_path") or (job_dir / "scene_1.wav"))
    staged_files = {k: Path(v) for k, v in (manifest.get("staged_files") or {}).items()}
    props = manifest["props"]

    try:
        try:
            render_video(
                props=props,
                output_path=video_path,
                work_dir=job_dir,
                config=config,
                job_id=ts,
                staged_files=staged_files,
            )
        except (VideoRenderError, NotImplementedError) as exc:
            raise MediaGenerationError(str(exc)) from exc

        return GeneratedMedia(
            timestamp=ts,
            audio_path=primary_audio_path,
            video_path=video_path,
            duration_sec=float(manifest.get("duration_sec") or 0.0),
            renderer_used=config.video_provider,
            props_path=job_dir / "props.json",
        )
    finally:
        if cleanup_job_dir and not dry_run and job_dir.exists():
            shutil.rmtree(job_dir, ignore_errors=True)


def generate_media(
    script: VideoScript,
    config: AppConfig,
    timestamp: Optional[str] = None,
    dry_run: bool = False,
    news_image_urls: tuple[str, ...] = (),
) -> GeneratedMedia:
    """Generate per-scene TTS audio, optional visuals, `props.json`, and render final MP4."""
    manifest = prepare_media_job(
        script=script,
        config=config,
        timestamp=timestamp,
        dry_run=dry_run,
        news_image_urls=news_image_urls,
    )
    return render_prepared_media(manifest=manifest, config=config, cleanup_job_dir=True)
