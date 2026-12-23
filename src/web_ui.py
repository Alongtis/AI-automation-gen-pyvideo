"""Lightweight zero-dependency Web UI for managing `.env` settings, running the pipeline,
viewing live logs, and previewing rendered MP4 videos directly on Windows or Docker.

Run:
    python -m src.web_ui
    python -m src.web_ui --host 127.0.0.1 --port 8765 --open
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import unquote, urlparse

from src.config import ConfigError, PROJECT_ROOT, load_config
from src.media_gen import PENDING_PREVIEW_FILENAME, build_preview_stills

STATIC_DIR = Path(__file__).resolve().parent / "web_ui_static"
ENV_PATH = PROJECT_ROOT / ".env"
ENV_EXAMPLE_PATH = PROJECT_ROOT / ".env.example"
OUTPUT_DIR = PROJECT_ROOT / "output"
PENDING_PREVIEW_PATH = OUTPUT_DIR / PENDING_PREVIEW_FILENAME

# Schema driving the tabbed UI form
ENV_SCHEMA: list[dict[str, Any]] = [
    {
        "id": "news",
        "title": "ข่าว & ตารางเวลา",
        "icon": "📰",
        "description": "ตั้งค่า RSS Feed, ความถี่การรัน และชื่อช่อง",
        "fields": [
            {"key": "NEWS_RSS_URL", "label": "RSS Feed URL", "type": "text", "placeholder": "https://news.google.com/rss/..."},
            {"key": "CHANNEL_NAME", "label": "ชื่อช่อง (แสดงบน Intro/Outro)", "type": "text", "placeholder": "ALONG TECH NEWS"},
            {"key": "RUN_INTERVAL_MINUTES", "label": "รอบเวลารันอัตโนมัติ (นาที)", "type": "number"},
            {"key": "MAX_NEWS_PER_RUN", "label": "จำนวนข่าวสูงสุดต่อรอบ", "type": "number"},
            {"key": "MAX_SEEN_HISTORY", "label": "จำนวนประวัติข่าวกันซ้ำ", "type": "number"},
        ],
    },
    {
        "id": "llm",
        "title": "1) LLM Agent",
        "icon": "🧠",
        "description": "ตัวแทนวางแผนสคริปต์และออกแบบ Dynamic Storyboard JSON",
        "fields": [
            {"key": "LLM_BASE_URL", "label": "LLM Base URL", "type": "text", "placeholder": "https://api.deepseek.com/v1"},
            {"key": "LLM_API_KEY", "label": "LLM API Key", "type": "secret"},
            {"key": "LLM_MODEL", "label": "LLM Model", "type": "text", "placeholder": "deepseek-chat"},
            {"key": "SCRIPT_DURATION_SEC", "label": "ความยาวคลิปเป้าหมาย (วินาที)", "type": "number"},
            {"key": "LANGUAGE", "label": "ภาษา (th / en)", "type": "text"},
            {"key": "SCRIPT_TONE", "label": "น้ำเสียงและสไตล์การเล่าข่าว", "type": "text"},
            {"key": "LLM_SYSTEM_PROMPT", "label": "System Prompt", "type": "textarea"},
            {"key": "LLM_USER_PROMPT_TEMPLATE", "label": "User Prompt Template (ใช้ {news_content})", "type": "textarea"},
        ],
    },
    {
        "id": "tts",
        "title": "2) TTS Agent",
        "icon": "🎙️",
        "description": "ตัวแทนสร้างเสียงพากย์แยกอิสระ (อ่านเฉพาะ TTS_*)",
        "fields": [
            {
                "key": "TTS_PROVIDER",
                "label": "TTS Provider",
                "type": "select",
                "options": ["openai_compatible", "siliconflow", "azure", "elevenlabs", "deepseek", "openai", "gtts"],
            },
            {"key": "TTS_BASE_URL", "label": "TTS Base URL", "type": "text"},
            {"key": "TTS_API_KEY", "label": "TTS API Key", "type": "secret"},
            {"key": "TTS_MODEL", "label": "TTS Model", "type": "text"},
            {"key": "TTS_VOICE", "label": "TTS Voice", "type": "text"},
            {"key": "TTS_SPEED", "label": "ความเร็วเสียง (0.25 - 4.0)", "type": "text"},
            {
                "key": "TTS_FORMAT",
                "label": "รูปแบบไฟล์เสียง",
                "type": "select",
                "options": ["mp3", "wav", "opus", "aac", "flac"],
            },
            {"key": "TTS_TIMEOUT_SEC", "label": "Timeout (วินาที)", "type": "number"},
            {"key": "TTS_STABILITY", "label": "Stability (ElevenLabs 0.0 - 1.0)", "type": "text"},
            {"key": "TTS_INSTRUCTIONS", "label": "คำสั่งสไตล์การอ่าน (TTS Instructions)", "type": "textarea"},
        ],
    },
    {
        "id": "image",
        "title": "3) Image Agent",
        "icon": "🖼️",
        "description": "ภาพประกอบเสริม (Optional — ใช้เมื่อฉากต้องการภาพพื้นหลัง)",
        "fields": [
            {"key": "IMAGE_PROVIDER", "label": "Image Provider", "type": "select", "options": ["siliconflow", "none"]},
            {"key": "IMAGE_BASE_URL", "label": "Image Base URL", "type": "text"},
            {"key": "IMAGE_API_KEY", "label": "Image API Key", "type": "secret"},
            {"key": "IMAGE_MODEL", "label": "Image Model", "type": "text"},
            {"key": "IMAGE_SIZE", "label": "ขนาดภาพ (WxH)", "type": "text", "placeholder": "720x1280"},
            {"key": "IMAGE_TIMEOUT_SEC", "label": "Timeout (วินาที)", "type": "number"},
            {"key": "IMAGE_STYLE_PROMPT", "label": "Style Prompt", "type": "textarea"},
            {"key": "IMAGE_NEGATIVE_PROMPT", "label": "Negative Prompt", "type": "textarea"},
        ],
    },
    {
        "id": "video",
        "title": "4) Video / Remotion",
        "icon": "🎬",
        "description": "ตัวแทนเรนเดอร์วิดีโอ (ค่าเริ่มต้น Remotion + รองรับ AI Video ในอนาคต)",
        "fields": [
            {
                "key": "VIDEO_PROVIDER",
                "label": "Video Provider",
                "type": "select",
                "options": ["remotion", "wan", "kling", "seedance", "veo", "siliconflow", "fal"],
            },
            {"key": "VIDEO_RESOLUTION", "label": "ความละเอียด (WxH)", "type": "text", "placeholder": "1080x1920"},
            {"key": "VIDEO_FPS", "label": "เฟรมเรต (FPS)", "type": "number"},
            {"key": "VIDEO_TIMEOUT_SEC", "label": "Timeout การเรนเดอร์ (วินาที)", "type": "number"},
            {"key": "REQUIRE_RENDER_PREVIEW", "label": "แสดงพรีวิวตัดต่อและให้กดยืนยันก่อนเรนเดอร์", "type": "select", "options": ["false", "true"]},
            {"key": "VIDEO_BASE_URL", "label": "Video Base URL (AI Video ในอนาคต)", "type": "text"},
            {"key": "VIDEO_API_KEY", "label": "Video API Key (AI Video ในอนาคต)", "type": "secret"},
            {"key": "VIDEO_MODEL", "label": "Video Model (AI Video ในอนาคต)", "type": "text"},
            {"key": "VIDEO_MOTION_PROMPT", "label": "Motion Prompt", "type": "textarea"},
        ],
    },
    {
        "id": "social",
        "title": "Discord & Social",
        "icon": "🚀",
        "description": "ส่งตรวจผ่าน Discord หรือโพสต์อัตโนมัติลง Facebook / YouTube / TikTok",
        "fields": [
            {"key": "REQUIRE_APPROVAL", "label": "ส่งตรวจ Discord ก่อนโพสต์", "type": "select", "options": ["true", "false"]},
            {"key": "DISCORD_WEBHOOK_URL", "label": "Discord Webhook URL", "type": "secret"},
            {"key": "DISCORD_MENTION_ROLE_ID", "label": "Discord Role ID (ไม่บังคับ)", "type": "text"},
            {"key": "SOCIAL_PUBLISHER_PROVIDER", "label": "แพลตฟอร์มปลายทาง (คั่นด้วยลูกน้ำ)", "type": "text", "placeholder": "facebook,youtube,tiktok"},
            {"key": "FACEBOOK_PAGE_ID", "label": "Facebook Page ID", "type": "text"},
            {"key": "FACEBOOK_PAGE_ACCESS_TOKEN", "label": "Facebook Page Access Token", "type": "secret"},
            {"key": "FACEBOOK_GRAPH_VERSION", "label": "Facebook Graph Version", "type": "text"},
            {"key": "FACEBOOK_LABEL_AI_CONTENT", "label": "ติดป้าย AI Content บน Facebook Reels", "type": "select", "options": ["true", "false"]},
            {"key": "YOUTUBE_CLIENT_ID", "label": "YouTube Client ID", "type": "text"},
            {"key": "YOUTUBE_CLIENT_SECRET", "label": "YouTube Client Secret", "type": "secret"},
            {"key": "YOUTUBE_REFRESH_TOKEN", "label": "YouTube Refresh Token", "type": "secret"},
            {"key": "YOUTUBE_PRIVACY_STATUS", "label": "YouTube Privacy", "type": "select", "options": ["public", "unlisted", "private"]},
            {"key": "YOUTUBE_CATEGORY_ID", "label": "YouTube Category ID", "type": "text"},
            {"key": "TIKTOK_CLIENT_KEY", "label": "TikTok Client Key", "type": "text"},
            {"key": "TIKTOK_CLIENT_SECRET", "label": "TikTok Client Secret", "type": "secret"},
            {"key": "TIKTOK_REFRESH_TOKEN", "label": "TikTok Refresh Token", "type": "secret"},
            {
                "key": "TIKTOK_PRIVACY_LEVEL",
                "label": "TikTok Privacy Level",
                "type": "select",
                "options": ["SELF_ONLY", "PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR"],
            },
            {"key": "SOCIAL_PUBLISHER_API_KEY", "label": "Ayrshare API Key (optional)", "type": "secret"},
            {"key": "TARGET_PLATFORMS", "label": "Ayrshare Target Platforms", "type": "text"},
        ],
    },
    {
        "id": "system",
        "title": "System",
        "icon": "⚙️",
        "description": "พาธเก็บข้อมูล, HTTP Timeout และระดับ Log",
        "fields": [
            {"key": "DATA_DIR", "label": "Data Directory", "type": "text"},
            {"key": "OUTPUT_DIR", "label": "Output Directory", "type": "text"},
            {"key": "HTTP_TIMEOUT_SEC", "label": "HTTP Timeout (วินาที)", "type": "number"},
            {"key": "LOG_LEVEL", "label": "Log Level", "type": "select", "options": ["DEBUG", "INFO", "WARNING", "ERROR"]},
        ],
    },
]

ALL_KNOWN_KEYS = {
    field["key"] for section in ENV_SCHEMA for field in section["fields"]
}


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse a `.env` file into a key -> value dict without mutating `os.environ`."""
    values: dict[str, str] = {}
    if not path.exists():
        return values

    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            val = val[1:-1]
            val = val.replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t")
        values[key] = val
    return values


def _format_env_value(value: str) -> str:
    """Format a `.env` value safely (quoting spaces, `#`, quotes, or newlines)."""
    if value == "":
        return ""
    needs_quotes = (
        any(ch in value for ch in (" ", "\t", "\n", "\r", "#", '"', "'"))
        or value != value.strip()
    )
    if not needs_quotes:
        return value
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def save_env_file(updates: dict[str, str], target_path: Path = ENV_PATH) -> None:
    """Write `.env` cleanly, updating existing keys in place and appending any new keys."""
    existing_lines: list[str] = []
    if target_path.exists():
        existing_lines = target_path.read_text(encoding="utf-8", errors="replace").splitlines()
    elif ENV_EXAMPLE_PATH.exists():
        existing_lines = ENV_EXAMPLE_PATH.read_text(encoding="utf-8", errors="replace").splitlines()

    remaining = dict(updates)
    out_lines: list[str] = []
    key_pattern = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=")

    for line in existing_lines:
        m = key_pattern.match(line)
        if m and m.group(1) in remaining:
            key = m.group(1)
            out_lines.append(f"{key}={_format_env_value(str(remaining.pop(key)))}")
        else:
            out_lines.append(line)

    if remaining:
        out_lines.append("")
        out_lines.append("# === Added via Web UI ===")
        for key, val in remaining.items():
            out_lines.append(f"{key}={_format_env_value(str(val))}")

    target_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")


class JobRunner:
    """Manages one background pipeline subprocess at a time with thread-safe log ring buffer."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self._logs: deque[str] = deque(maxlen=1500)
        self._status: str = "idle"  # idle | running | succeeded | failed | stopped
        self._mode: str = ""
        self._started_at: Optional[float] = None
        self._finished_at: Optional[float] = None
        self._return_code: Optional[int] = None

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "status": self._status,
                "mode": self._mode,
                "running": self._proc is not None and self._proc.poll() is None,
                "started_at": self._started_at,
                "finished_at": self._finished_at,
                "return_code": self._return_code,
                "logs": list(self._logs),
            }

    def start(
        self,
        action: str,
        runtime: str,
        require_preview: Optional[bool] = None,
    ) -> tuple[bool, str]:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return False, "มีงานกำลังรันอยู่แล้ว กรุณารอให้เสร็จหรือกดหยุดก่อน"

            if action == "dry-run":
                py_args = ["-m", "src.main", "--dry-run"]
            elif action == "once":
                py_args = ["-m", "src.main", "--once"]
            elif action == "confirm-preview":
                py_args = ["-m", "src.main", "--confirm-preview"]
            else:
                return False, f"ไม่รู้จักคำสั่ง: {action}"

            if runtime == "docker":
                docker_bin = shutil.which("docker") or "docker"
                cmd = [docker_bin, "compose", "run", "--rm", "news-python-video-bot", "python", *py_args]
            else:
                cmd = [sys.executable, *py_args]

            self._logs.clear()
            self._logs.append(f"$ {' '.join(cmd)}")
            self._status = "running"
            self._mode = f"{action} ({runtime})"
            self._started_at = time.time()
            self._finished_at = None
            self._return_code = None

            env = dict(os.environ)
            env["PYTHONUNBUFFERED"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            if require_preview is not None:
                env["REQUIRE_RENDER_PREVIEW"] = "true" if require_preview else "false"

            try:
                self._proc = subprocess.Popen(
                    cmd,
                    cwd=str(PROJECT_ROOT),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=env,
                )
            except OSError as exc:
                self._status = "failed"
                self._finished_at = time.time()
                self._logs.append(f"[ERROR] Failed to start process: {exc}")
                return False, str(exc)

            thread = threading.Thread(target=self._pump_output, daemon=True)
            thread.start()
            return True, "เริ่มทำงานแล้ว"

    def _pump_output(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        for line in proc.stdout:
            with self._lock:
                self._logs.append(line.rstrip("\r\n"))
        rc = proc.wait()
        with self._lock:
            self._return_code = rc
            self._finished_at = time.time()
            if self._status != "stopped":
                self._status = "succeeded" if rc == 0 else "failed"
            self._logs.append(f"--- จบการทำงาน (exit code={rc}) ---")

    def stop(self) -> tuple[bool, str]:
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                return False, "ไม่มีงานที่กำลังรันอยู่"
            self._status = "stopped"
            self._logs.append("--- ผู้ใช้สั่งหยุดการทำงาน ---")
            try:
                self._proc.terminate()
            except OSError:
                pass
            return True, "ส่งคำสั่งหยุดการทำงานแล้ว"


RUNNER = JobRunner()


def list_output_videos() -> list[dict[str, Any]]:
    if not OUTPUT_DIR.exists():
        return []
    videos: list[dict[str, Any]] = []
    for path in sorted(OUTPUT_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
        st = path.stat()
        videos.append(
            {
                "name": path.name,
                "size_mb": round(st.st_size / (1024 * 1024), 2),
                "modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
                "url": f"/videos/{path.name}",
            }
        )
    return videos


class WebUIHandler(BaseHTTPRequestHandler):
    """HTTP handler serving the dashboard SPA, JSON APIs, and range-enabled MP4 streaming."""

    def log_message(self, format: str, *args: object) -> None:
        # Keep console clean (never log secrets)
        return

    def _send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    def _serve_video(self, filename: str) -> None:
        safe_name = Path(unquote(filename)).name
        target = (OUTPUT_DIR / safe_name).resolve()
        if not target.exists() or target.parent != OUTPUT_DIR.resolve():
            self.send_error(HTTPStatus.NOT_FOUND, "Video not found")
            return

        file_size = target.stat().st_size
        range_header = self.headers.get("Range")
        content_type = mimetypes.guess_type(str(target))[0] or "video/mp4"

        start = 0
        end = file_size - 1
        status = HTTPStatus.OK

        if range_header and range_header.startswith("bytes="):
            spec = range_header.replace("bytes=", "", 1).split(",")[0].strip()
            if "-" in spec:
                s_part, e_part = spec.split("-", 1)
                if s_part.isdigit():
                    start = int(s_part)
                if e_part.isdigit():
                    end = min(end, int(e_part))
                if start <= end < file_size:
                    status = HTTPStatus.PARTIAL_CONTENT

        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self.end_headers()

        with target.open("rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(65536, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except BrokenPipeError:
                    break
                remaining -= len(chunk)

    def _serve_preview_asset(self, rel_subpath: str) -> None:
        clean_rel = unquote(rel_subpath).lstrip("/\\")
        target = (OUTPUT_DIR / clean_rel).resolve()
        out_root = OUTPUT_DIR.resolve()
        try:
            target.relative_to(out_root)
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return
        if not target.exists() or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Preview asset not found")
            return
        content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path in {"/", "/index.html"}:
            html_file = STATIC_DIR / "index.html"
            if not html_file.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "index.html missing")
                return
            body = html_file.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/api/config":
            defaults = parse_env_file(ENV_EXAMPLE_PATH)
            current = parse_env_file(ENV_PATH)
            merged = {**defaults, **current}
            in_docker = Path("/.dockerenv").exists()
            self._send_json(
                {
                    "schema": ENV_SCHEMA,
                    "values": merged,
                    "env_exists": ENV_PATH.exists(),
                    "in_docker": in_docker,
                    "docker_available": in_docker or (shutil.which("docker") is not None),
                    "node_available": shutil.which("node") is not None,
                    "remotion_ready": (PROJECT_ROOT / "remotion" / "node_modules").exists(),
                }
            )
            return

        if path == "/api/job":
            self._send_json(RUNNER.snapshot())
            return

        if path == "/api/videos":
            self._send_json({"videos": list_output_videos()})
            return

        if path == "/api/preview":
            if not PENDING_PREVIEW_PATH.exists():
                self._send_json({"pending": False, "payload": None})
                return
            try:
                payload = json.loads(PENDING_PREVIEW_PATH.read_text(encoding="utf-8"))
                self._send_json({"pending": True, "payload": payload})
            except Exception as exc:
                self._send_json({"pending": False, "error": str(exc)}, status=500)
            return

        if path.startswith("/preview-assets/"):
            self._serve_preview_asset(path[len("/preview-assets/") :])
            return

        if path.startswith("/videos/"):
            self._serve_video(path[len("/videos/") :])
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_json_body()

        if path == "/api/config":
            values = body.get("values")
            if not isinstance(values, dict):
                self._send_json({"ok": False, "error": "Invalid payload"}, status=400)
                return
            filtered = {
                str(k): str(v)
                for k, v in values.items()
                if str(k) in ALL_KNOWN_KEYS
            }
            save_env_file(filtered, ENV_PATH)
            self._send_json({"ok": True, "message": "บันทึกไฟล์ .env เรียบร้อยแล้ว"})
            return

        if path == "/api/validate":
            values = body.get("values")
            if isinstance(values, dict):
                env_map = {str(k): str(v) for k, v in values.items()}
            else:
                env_map = parse_env_file(ENV_PATH)
            dry_run = bool(body.get("dry_run", False))
            try:
                load_config(environ=env_map, ensure_dirs=False, dry_run=dry_run)
                self._send_json({"ok": True, "errors": []})
            except ConfigError as exc:
                self._send_json({"ok": False, "errors": [str(exc)]})
            return

        if path == "/api/run":
            action = str(body.get("action") or "dry-run")
            runtime = str(body.get("runtime") or "local")
            req_preview = body.get("require_preview")
            req_preview_bool = bool(req_preview) if isinstance(req_preview, bool) else None
            ok, msg = RUNNER.start(action=action, runtime=runtime, require_preview=req_preview_bool)
            self._send_json({"ok": ok, "message": msg}, status=200 if ok else 409)
            return

        if path == "/api/preview/update":
            if not PENDING_PREVIEW_PATH.exists():
                self._send_json({"ok": False, "error": "ไม่พบงานพรีวิวที่รอการยืนยัน"}, status=404)
                return
            try:
                payload = json.loads(PENDING_PREVIEW_PATH.read_text(encoding="utf-8"))
                manifest = payload["manifest"]
                updated_props = body.get("props")
                if isinstance(updated_props, dict):
                    manifest["props"] = updated_props
                refresh_idx = body.get("refresh_clip_index")
                only_idx = int(refresh_idx) if isinstance(refresh_idx, int) else None
                cfg = load_config(dry_run=True, ensure_dirs=False)
                build_preview_stills(manifest, cfg, only_clip_index=only_idx)
                PENDING_PREVIEW_PATH.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                self._send_json({"ok": True, "payload": payload})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=500)
            return

        if path == "/api/preview/confirm":
            if not PENDING_PREVIEW_PATH.exists():
                self._send_json({"ok": False, "message": "ไม่พบงานพรีวิวที่รอการยืนยัน"}, status=404)
                return
            runtime = str(body.get("runtime") or "local")
            ok, msg = RUNNER.start(action="confirm-preview", runtime=runtime)
            self._send_json({"ok": ok, "message": msg}, status=200 if ok else 409)
            return

        if path == "/api/preview/cancel":
            if PENDING_PREVIEW_PATH.exists():
                try:
                    payload = json.loads(PENDING_PREVIEW_PATH.read_text(encoding="utf-8"))
                    manifest = payload.get("manifest") or {}
                    job_dir_str = manifest.get("job_dir")
                    if job_dir_str and not manifest.get("dry_run"):
                        job_dir = Path(job_dir_str)
                        if job_dir.exists() and job_dir.parent.resolve() == OUTPUT_DIR.resolve():
                            shutil.rmtree(job_dir, ignore_errors=True)
                except Exception:
                    pass
                PENDING_PREVIEW_PATH.unlink(missing_ok=True)
            self._send_json({"ok": True, "message": "ยกเลิกงานพรีวิวเรียบร้อยแล้ว"})
            return

        if path == "/api/stop":
            ok, msg = RUNNER.stop()
            self._send_json({"ok": ok, "message": msg})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="News Video Bot Local Web UI")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Port number (default: 8765)")
    parser.add_argument("--open", dest="open_browser", action="store_true", help="Open browser automatically")
    args = parser.parse_args(argv)

    url = f"http://{args.host}:{args.port}"
    server = ThreadingHTTPServer((args.host, args.port), WebUIHandler)
    print(f"News Video Bot Web UI running at {url}")
    print("Press Ctrl+C to stop.")

    if args.open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Web UI...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
