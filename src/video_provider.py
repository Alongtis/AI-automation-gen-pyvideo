"""Pluggable Video Rendering / Generation Agent (`VIDEO_*`).

Reads exclusively from `VIDEO_*` settings on `AppConfig`:
- `remotion` (default): Renders dynamic 9:16 React + TypeScript motion-graphic videos
  via `npx remotion render` driven by structured `props.json` (`H.264`, `yuv420p`, `AAC`).
- Future AI Video providers (`wan`, `kling`, `seedance`, `veo`, `siliconflow`, `fal`):
  Cleanly registered adapter stubs raising `NotImplementedError` with config guidance.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from src.config import AppConfig, FUTURE_AI_VIDEO_PROVIDERS, PROJECT_ROOT

logger = logging.getLogger("video_provider")

REMOTION_DIR = PROJECT_ROOT / "remotion"
REMOTION_COMPOSITION_ID = "NewsVideo"


class VideoRenderError(RuntimeError):
    """Raised when video rendering or assembly fails."""


def _npx_executable() -> str:
    """Return the appropriate `npx` binary name for the current OS."""
    if os.name == "nt":
        return shutil.which("npx.cmd") or "npx.cmd"
    return shutil.which("npx") or "npx"


def render_remotion_video(
    *,
    props: dict[str, Any],
    output_path: Path,
    work_dir: Path,
    config: AppConfig,
    job_id: str,
    staged_files: dict[str, Path] | None = None,
) -> Path:
    """Render a vertical MP4 using the local Remotion project and `props.json`."""
    if not (REMOTION_DIR / "package.json").exists():
        raise VideoRenderError(
            f"Remotion project not found at {REMOTION_DIR}. "
            "Ensure `remotion/` exists and dependencies are installed (`npm install`)."
        )

    work_dir.mkdir(parents=True, exist_ok=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    public_job_dir = REMOTION_DIR / "public" / "media" / job_id
    if staged_files:
        public_job_dir.mkdir(parents=True, exist_ok=True)
        for rel_name, src_path in staged_files.items():
            if src_path.exists():
                shutil.copy2(src_path, public_job_dir / rel_name)

    props_path = (work_dir / "props.json").resolve()
    props_path.write_text(
        json.dumps(props, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    width, height = config.video_dimensions
    cmd = [
        _npx_executable(),
        "remotion",
        "render",
        "src/index.ts",
        REMOTION_COMPOSITION_ID,
        str(output_path.resolve()),
        f"--props={props_path}",
        f"--width={width}",
        f"--height={height}",
        "--codec=h264",
        "--image-format=jpeg",
        "--jpeg-quality=85",
        "--x264-preset=veryfast",
        "--pixel-format=yuv420p",
        "--audio-codec=aac",
        "--log=error",
    ]

    intro_frames = int(props.get("introDurationInFrames") or 60)
    outro_frames = int(props.get("outroDurationInFrames") or 90)
    scene_frames = sum(
        int(s.get("durationInFrames") or 90)
        for s in props.get("scenes", [])
        if isinstance(s, dict)
    )
    total_frames = max(1, intro_frames + scene_frames + outro_frames)
    effective_timeout = max(int(config.video_timeout_sec), 600, int(total_frames * 0.45))

    logger.info(
        "Rendering Remotion video (%dx%d @ %dfps, theme=%s, scenes=%d, frames=%d, timeout=%ds) -> %s",
        width,
        height,
        config.video_fps,
        props.get("theme"),
        len(props.get("scenes", [])),
        total_frames,
        effective_timeout,
        output_path.name,
    )
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(REMOTION_DIR),
            capture_output=True,
            text=True,
            timeout=effective_timeout,
        )
    except FileNotFoundError as exc:
        raise VideoRenderError(
            "Could not execute `npx` for Remotion rendering. Install Node.js LTS and run `npm install` in `remotion/`."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise VideoRenderError(
            f"Remotion render timed out after {effective_timeout}s."
        ) from exc
    finally:
        if public_job_dir.exists():
            shutil.rmtree(public_job_dir, ignore_errors=True)

    if proc.returncode != 0:
        err_tail = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip()[-1200:]
        raise VideoRenderError(
            f"Remotion render failed (exit code {proc.returncode}): {err_tail}"
        )

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise VideoRenderError(
            f"Remotion exited 0 but output file is missing or empty: {output_path}"
        )

    logger.info(
        "Remotion render complete: %s (%.2f MB)",
        output_path.name,
        output_path.stat().st_size / (1024 * 1024),
    )
    return output_path


def render_remotion_preview_stills(
    *,
    props: dict[str, Any],
    previews_dir: Path,
    work_dir: Path,
    config: AppConfig,
    job_id: str,
    staged_files: dict[str, Path] | None = None,
    only_clip_index: int | None = None,
) -> list[dict[str, Any]]:
    """Render fast half-res JPEG still previews for Intro, each Scene, and Outro."""
    if not (REMOTION_DIR / "package.json").exists():
        raise VideoRenderError(f"Remotion project not found at {REMOTION_DIR}.")

    work_dir.mkdir(parents=True, exist_ok=True)
    previews_dir.mkdir(parents=True, exist_ok=True)

    public_job_dir = REMOTION_DIR / "public" / "media" / job_id
    if staged_files:
        public_job_dir.mkdir(parents=True, exist_ok=True)
        for rel_name, src_path in staged_files.items():
            if src_path.exists():
                shutil.copy2(src_path, public_job_dir / rel_name)

    props_path = (work_dir / "props.json").resolve()
    props_path.write_text(
        json.dumps(props, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    fps = max(1, int(props.get("fps") or config.video_fps or 30))
    intro_frames = max(30, int(props.get("introDurationInFrames") or 60))
    outro_frames = max(45, int(props.get("outroDurationInFrames") or 90))
    scenes = [s for s in props.get("scenes", []) if isinstance(s, dict)]

    clips: list[dict[str, Any]] = []
    cursor = 0
    clips.append(
        {
            "index": 0,
            "kind": "intro",
            "label": "Intro",
            "scene_type": "intro",
            "start_frame": cursor,
            "duration_frames": intro_frames,
            "duration_sec": round(intro_frames / fps, 2),
            "sample_frame": cursor + min(intro_frames - 2, max(12, int(intro_frames * 0.65))),
            "audio_file": None,
        }
    )
    cursor += intro_frames

    for idx, scene in enumerate(scenes, start=1):
        dur = max(45, int(scene.get("durationInFrames") or 90))
        audio_src = str(scene.get("audioSrc") or "")
        audio_file = Path(audio_src).name if audio_src else None
        clips.append(
            {
                "index": idx,
                "kind": "scene",
                "scene_index": idx - 1,
                "label": f"ฉาก {idx}",
                "scene_type": str(scene.get("type") or "scene"),
                "start_frame": cursor,
                "duration_frames": dur,
                "duration_sec": round(dur / fps, 2),
                "sample_frame": cursor + min(dur - 5, max(18, int(dur * 0.62))),
                "audio_file": audio_file,
            }
        )
        cursor += dur

    outro_idx = len(scenes) + 1
    clips.append(
        {
            "index": outro_idx,
            "kind": "outro",
            "label": "Outro",
            "scene_type": "outro",
            "start_frame": cursor,
            "duration_frames": outro_frames,
            "duration_sec": round(outro_frames / fps, 2),
            "sample_frame": cursor + min(outro_frames - 2, max(15, int(outro_frames * 0.55))),
            "audio_file": None,
        }
    )

    width, height = config.video_dimensions
    try:
        for clip in clips:
            c_idx = int(clip["index"])
            still_name = f"clip_{c_idx}.jpg"
            still_path = (previews_dir / still_name).resolve()
            clip["preview_file"] = still_name

            if only_clip_index is not None and c_idx != only_clip_index and still_path.exists():
                continue

            cmd = [
                _npx_executable(),
                "remotion",
                "still",
                "src/index.ts",
                REMOTION_COMPOSITION_ID,
                str(still_path),
                f"--props={props_path}",
                f"--frame={clip['sample_frame']}",
                f"--width={width}",
                f"--height={height}",
                "--scale=0.5",
                "--image-format=jpeg",
                "--jpeg-quality=82",
                "--log=error",
            ]
            logger.info(
                "Rendering preview still %s (frame=%d)...",
                still_name,
                clip["sample_frame"],
            )
            proc = subprocess.run(
                cmd,
                cwd=str(REMOTION_DIR),
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode != 0:
                err_tail = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip()[-600:]
                raise VideoRenderError(
                    f"Remotion still preview failed for {still_name}: {err_tail}"
                )
    except FileNotFoundError as exc:
        raise VideoRenderError("Could not execute `npx` for Remotion still preview.") from exc
    except subprocess.TimeoutExpired as exc:
        raise VideoRenderError("Remotion still preview timed out.") from exc
    finally:
        if public_job_dir.exists():
            shutil.rmtree(public_job_dir, ignore_errors=True)

    return clips


def _make_future_ai_video_stub(provider_name: str) -> Callable[..., Path]:
    def _stub(**kwargs: Any) -> Path:
        config: AppConfig = kwargs["config"]
        raise NotImplementedError(
            f"AI video provider '{provider_name}' is not implemented yet. "
            f"To enable '{provider_name}' in a future adapter, configure VIDEO_PROVIDER={provider_name}, "
            "VIDEO_BASE_URL, VIDEO_API_KEY, VIDEO_MODEL, and VIDEO_MOTION_PROMPT in .env "
            f"(currently VIDEO_MODEL={config.video_model!r}). "
            "Switch VIDEO_PROVIDER=remotion to use the built-in dynamic Remotion renderer."
        )

    return _stub


VIDEO_PROVIDER_REGISTRY: dict[str, Callable[..., Path]] = {
    "remotion": render_remotion_video,
    **{name: _make_future_ai_video_stub(name) for name in sorted(FUTURE_AI_VIDEO_PROVIDERS)},
}


def render_video(
    *,
    props: dict[str, Any],
    output_path: Path,
    work_dir: Path,
    config: AppConfig,
    job_id: str,
    staged_files: dict[str, Path] | None = None,
) -> Path:
    """Dispatch video rendering to the configured `VIDEO_PROVIDER`."""
    provider = config.video_provider.lower()
    handler = VIDEO_PROVIDER_REGISTRY.get(provider)
    if handler is None:
        raise VideoRenderError(
            f"Unsupported VIDEO_PROVIDER={config.video_provider!r}. "
            f"Supported: {sorted(VIDEO_PROVIDER_REGISTRY)}."
        )
    return handler(
        props=props,
        output_path=output_path,
        work_dir=work_dir,
        config=config,
        job_id=job_id,
        staged_files=staged_files,
    )
