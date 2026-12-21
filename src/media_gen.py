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

from src.config import AppConfig
from src.scripter import VideoScript
from src.video_provider import VideoRenderError, render_video

logger = logging.getLogger("media_gen")

INTRO_DURATION_SEC = 2.0
OUTRO_DURATION_SEC = 3.0
SCENE_PADDING_SEC = 0.35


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


def probe_audio_duration(audio_path: Path, fallback_sec: float = 3.0) -> float:
    """Measure exact audio duration in seconds via `wave` (for WAV) or `ffprobe`."""
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate > 0 and frames > 0:
                    return frames / float(rate)
        except (OSError, wave.Error):
            pass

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
        logger.warning(
            "Could not probe duration of %s (%s); falling back to %.2fs.",
            audio_path.name,
            exc,
            fallback_sec,
        )
    return max(1.5, float(fallback_sec))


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


def generate_media(
    script: VideoScript,
    config: AppConfig,
    timestamp: Optional[str] = None,
    dry_run: bool = False,
) -> GeneratedMedia:
    """Generate per-scene TTS audio, optional visuals, `props.json`, and render final MP4."""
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

    try:
        for idx, scene in enumerate(script.scenes, start=1):
            if dry_run:
                audio_filename = f"scene_{idx}.wav"
                audio_file = job_dir / audio_filename
                # Slight pitch variation per scene so transitions are audible
                _write_dry_run_wav(audio_file, duration_sec=2.8, freq_hz=260.0 + idx * 35.0)
            else:
                from src.tts import TTSError, synthesize_speech

                audio_filename = f"scene_{idx}.{config.tts_format}"
                audio_file = job_dir / audio_filename
                try:
                    synthesize_speech(scene.narration, audio_file, config)
                except TTSError as exc:
                    raise MediaGenerationError(
                        f"Scene {idx} TTS failed: {exc}"
                    ) from exc

            if primary_audio_path is None:
                primary_audio_path = audio_file

            staged_files[audio_filename] = audio_file
            measured_sec = probe_audio_duration(audio_file, fallback_sec=4.0)
            scene_sec = measured_sec + SCENE_PADDING_SEC
            scene_frames = max(int(round(2.0 * fps)), math.ceil(scene_sec * fps))
            total_scene_sec += scene_frames / float(fps)

            image_rel_path: Optional[str] = None
            if (
                not dry_run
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
                    "show_mascot": scene.show_mascot,
                    "durationInFrames": scene_frames,
                    "audioSrc": f"media/{ts}/{audio_filename}",
                    "imageSrc": image_rel_path,
                }
            )

        props: dict[str, Any] = {
            "theme": script.theme,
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

        total_duration = INTRO_DURATION_SEC + total_scene_sec + OUTRO_DURATION_SEC
        return GeneratedMedia(
            timestamp=ts,
            audio_path=primary_audio_path or (job_dir / "scene_1.wav"),
            video_path=video_path,
            duration_sec=total_duration,
            renderer_used=config.video_provider,
            props_path=job_dir / "props.json",
        )
    finally:
        # Keep props.json in job_dir for dry-run inspection; clean up raw temp files on normal runs
        if not dry_run and job_dir.exists():
            shutil.rmtree(job_dir, ignore_errors=True)
