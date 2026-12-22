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
