"""Optional Image Generation Agent (`IMAGE_*`).

Reads exclusively from `IMAGE_*` settings on `AppConfig`. Used only when a scene
explicitly requests a supporting background/illustration and `IMAGE_PROVIDER=siliconflow`
with a valid `IMAGE_API_KEY`.
"""

from __future__ import annotations

import base64
import logging
import time
from pathlib import Path
from typing import Any, Optional

import requests

from src.config import AppConfig
from src.scripter import append_style_prompt

logger = logging.getLogger("image_gen")

_RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})
_MAX_ATTEMPTS = 3
_BASE_BACKOFF_SEC = 1.5


class ImageGenerationError(RuntimeError):
    """Raised when image generation fails after retries."""


def _model_supports_negative_prompt(model: str) -> bool:
    m = (model or "").strip().lower()
    if not m or "flux.1-schnell" in m or "flux-1-schnell" in m:
        return False
    return True


def _request_with_retry(
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    timeout: int,
    label: str,
    json_payload: dict[str, Any] | None = None,
) -> requests.Response:
    last_exc: Exception | None = None
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            if method.upper() == "POST":
                resp = requests.post(url, headers=headers, json=json_payload, timeout=timeout)
            else:
                resp = requests.get(url, headers=headers, timeout=timeout)
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < _MAX_ATTEMPTS:
                time.sleep(_BASE_BACKOFF_SEC * (2 ** (attempt - 1)))
                continue
            raise ImageGenerationError(f"{label} failed: {exc}") from exc

        if resp.status_code in _RETRYABLE_STATUS_CODES and attempt < _MAX_ATTEMPTS:
            time.sleep(_BASE_BACKOFF_SEC * (2 ** (attempt - 1)))
            continue
        return resp

    raise ImageGenerationError(f"{label} failed: {last_exc}")


def _extract_image_source(data: dict[str, Any]) -> tuple[Optional[str], Optional[str]]:
    for container_key in ("images", "data"):
        items = data.get(container_key)
        if isinstance(items, list) and items:
            first = items[0]
            if isinstance(first, dict):
                url = first.get("url")
                if isinstance(url, str) and url.strip():
                    return url.strip(), None
                b64 = first.get("b64_json") or first.get("b64") or first.get("image")
                if isinstance(b64, str) and b64.strip():
                    return None, b64.strip()
    return None, None


def generate_supporting_image(
    prompt: str,
    target_path: Path,
    config: AppConfig,
) -> Optional[Path]:
    """Generate an optional supporting image via SiliconFlow, or return None if disabled."""
    if config.image_provider != "siliconflow" or not config.image_api_key or not prompt.strip():
        return None

    base = config.image_base_url.rstrip("/")
    url = base if base.endswith("/images/generations") else f"{base}/images/generations"
    headers = {
        "Authorization": f"Bearer {config.image_api_key}",
        "Content-Type": "application/json",
    }

    styled_prompt = append_style_prompt(prompt, config.image_style_prompt)
    payload: dict[str, Any] = {
        "model": config.image_model,
        "prompt": styled_prompt,
        "image_size": config.image_size,
        "batch_size": 1,
    }
    if config.image_negative_prompt and _model_supports_negative_prompt(config.image_model):
        payload["negative_prompt"] = config.image_negative_prompt

    resp = _request_with_retry(
        "POST",
        url,
        headers=headers,
        timeout=config.image_timeout_sec,
        label="SiliconFlow Image",
        json_payload=payload,
    )
    if resp.status_code >= 400:
        raise ImageGenerationError(
            f"SiliconFlow Image failed (HTTP {resp.status_code}): {(resp.text or '')[:300]}"
        )

    data = resp.json()
    img_url, b64_data = _extract_image_source(data if isinstance(data, dict) else {})
    if b64_data:
        raw_bytes = base64.b64decode(b64_data.split(",", 1)[-1])
    elif img_url:
        dl = _request_with_retry(
            "GET",
            img_url,
            headers={"User-Agent": "news-python-video-bot/2.0"},
            timeout=config.image_timeout_sec,
            label="SiliconFlow Image download",
        )
        if dl.status_code >= 400:
            raise ImageGenerationError(f"Image download failed (HTTP {dl.status_code}).")
        raw_bytes = dl.content
    else:
        raise ImageGenerationError("SiliconFlow response contained no image URL or base64 data.")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(raw_bytes)
    return target_path
