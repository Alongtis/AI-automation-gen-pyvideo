"""Provider-agnostic OpenAI-compatible LLM storyboard & script planner (`LLM_*`).

Generates a dynamic, non-repetitive Remotion storyboard JSON selecting from an allowlist
of visual themes and 6 animated scene component types (`hero_chips`, `numbered_list`,
`vs_compare`, `stat_bars`, `checklist`, `quote_card`), ensuring no two consecutive scenes
share the same `type`. Sanitizes all `narration` text for natural Thai TTS playback.
"""

from __future__ import annotations

import json
import logging
import random
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

from src.config import AppConfig

if TYPE_CHECKING:
    from openai import OpenAI
    from src.fetcher import NewsItem

logger = logging.getLogger("scripter")

PRIMARY_THEMES = (
    "emerald_fintech",
    "editorial_light",
    "amber_broadcast",
    "cobalt_minimal",
)

ALLOWLISTED_THEMES = (
    *PRIMARY_THEMES,
    "cyber_dark_cyan",
    "editorial_navy_red",
    "sunset_dark_orange",
    "emerald_tech_dark",
)

ALLOWLISTED_SCENE_TYPES = (
    "hero_chips",
    "numbered_list",
    "vs_compare",
    "stat_bars",
    "checklist",
    "quote_card",
)

ALLOWLISTED_MOODS = (
    "normal",
    "excited",
    "surprised",
)

FULLSCREEN_DATA_SCENE_TYPES = frozenset({"stat_bars", "vs_compare"})

_THAI_WEEKDAYS = (
    "วันจันทร์",
    "วันอังคาร",
    "วันพุธ",
    "วันพฤหัสบดี",
    "วันศุกร์",
    "วันเสาร์",
    "วันอาทิตย์",
)
_THAI_MONTHS = (
    "มกราคม",
    "กุมภาพันธ์",
    "มีนาคม",
    "เมษายน",
    "พฤษภาคม",
    "มิถุนายน",
    "กรกฎาคม",
    "สิงหาคม",
    "กันยายน",
    "ตุลาคม",
    "พฤศจิกายน",
    "ธันวาคม",
)

_EMOJI_PATTERN = re.compile(
    "["
    "\U0001F1E0-\U0001F1FF"
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U00002600-\U000026FF"
    "\U00002700-\U000027BF"
    "\U0000FE00-\U0000FE0F"
    "\U0000200D"
    "]+",
    flags=re.UNICODE,
)
_URL_PATTERN = re.compile(r"https?://\S+|www\.\S+", flags=re.IGNORECASE)
_MARKDOWN_AND_BRACKETS_PATTERN = re.compile(r"[*_#`~>|()\[\]{}<>\\]")
_HEX_COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")
_THAI_GLUED_LOWER_ENG_PATTERN = re.compile(r"([\u0E00-\u0E7F]+)([a-z]{3,})")
_KNOWN_TYPO_REPLACEMENTS = (
    (re.compile(r"\burzgent\b", flags=re.IGNORECASE), "urgent"),
    (re.compile(r"\burrgent\b", flags=re.IGNORECASE), "urgent"),
    (re.compile(r"\bbrekaing\b", flags=re.IGNORECASE), "breaking"),
)
_STRAY_GLUED_ENG_TOKENS = frozenset({"levels", "level", "urzgent", "urgent", "null", "none", "undefined"})


def lint_display_text(raw_text: str) -> str:
    """Clean LLM display text: fix known garbled typos and Thai+English token leaks."""
    text = str(raw_text or "").strip()
    if not text:
        return ""
    for pattern, replacement in _KNOWN_TYPO_REPLACEMENTS:
        text = pattern.sub(replacement, text)

    def _fix_glued(match: re.Match[str]) -> str:
        thai_part, eng_part = match.group(1), match.group(2)
        if eng_part.lower() in _STRAY_GLUED_ENG_TOKENS:
            logger.warning("Lint removed stray glued token %r from %r", eng_part, match.group(0))
            return thai_part
        return f"{thai_part} {eng_part}"

    text = _THAI_GLUED_LOWER_ENG_PATTERN.sub(_fix_glued, text)
    text = re.sub(r"[\x00-\x1f\x7f]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def pick_non_repeating_theme(
    requested: str,
    last_theme_path: Optional[Path] = None,
) -> str:
    """Validate `theme_id` and ensure consecutive clips don't repeat the previous theme."""
    last_theme = ""
    if last_theme_path and last_theme_path.exists():
        try:
            saved = json.loads(last_theme_path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                last_theme = str(saved.get("theme_id") or "").strip().lower()
        except (OSError, json.JSONDecodeError):
            last_theme = ""

    clean = (requested or "").strip().lower()
    if clean in ALLOWLISTED_THEMES and clean != last_theme:
        chosen = clean
    else:
        candidates = [t for t in PRIMARY_THEMES if t != last_theme]
        chosen = random.choice(candidates) if candidates else PRIMARY_THEMES[0]

    if last_theme_path:
        try:
            last_theme_path.parent.mkdir(parents=True, exist_ok=True)
            last_theme_path.write_text(
                json.dumps({"theme_id": chosen}, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            logger.warning("Could not persist last theme state (%s).", exc)
    return chosen


class ScriptGenerationError(RuntimeError):
    """Raised when the LLM response fails JSON parsing or storyboard validation."""


@dataclass(frozen=True)
class StoryboardScene:
    """Validated single scene in a dynamic Remotion storyboard."""

    type: str
    narration: str
    data: dict[str, Any]
    image_prompt: str = ""
    mood: str = "normal"
    beat_mood: str = ""
    emphasis: str = ""
    accent_override: str = ""
    show_mascot: bool = True


@dataclass(frozen=True)
class OutroCard:
    """Validated Outro CTA card."""

    title: str
    cta: str


@dataclass(frozen=True)
class VideoScript:
    """Validated dynamic storyboard and social metadata for one news item."""

    theme: str
    badge: str
    headline: str
    date_label: str
    scenes: tuple[StoryboardScene, ...]
    outro: OutroCard
    voiceover_script: str
    social_caption: str
    hashtags: tuple[str, ...]

    def to_storyboard_dict(self) -> dict[str, Any]:
        """Serialize core storyboard structure for Remotion `props.json`."""
        return {
            "theme": self.theme,
            "theme_id": self.theme,
            "badge": self.badge,
            "headline": self.headline,
            "date_label": self.date_label,
            "scenes": [
                {
                    "type": s.type,
                    "narration": s.narration,
                    "data": s.data,
                    "mood": s.mood,
                    "beat_mood": s.beat_mood,
                    "emphasis": s.emphasis,
                    "accent_override": s.accent_override,
                    "show_mascot": s.show_mascot,
                }
                for s in self.scenes
            ],
            "outro": {
                "title": self.outro.title,
                "cta": self.outro.cta,
            },
        }


def format_thai_date(dt: Optional[datetime] = None) -> str:
    """Format a date into a clean Thai date pill string."""
    now = dt or datetime.now()
    month = _THAI_MONTHS[now.month - 1]
    be_year = now.year + 543
    return f"{now.day} {month} {be_year}"


def sanitize_voiceover_script(raw_text: str) -> str:
    """Guarantee narration contains no URLs, emojis, markdown, parentheses, or garbled typos."""
    cleaned = _URL_PATTERN.sub(" ", raw_text)
    cleaned = _EMOJI_PATTERN.sub("", cleaned)
    cleaned = _MARKDOWN_AND_BRACKETS_PATTERN.sub(" ", cleaned)
    cleaned = lint_display_text(cleaned)
    return cleaned


def append_style_prompt(prompt: str, style_prompt: str) -> str:
    """Append `style_prompt` to an optional image prompt if not already present."""
    clean_prompt = re.sub(r"\s+", " ", prompt).strip().rstrip(",; ")
    clean_style = re.sub(r"\s+", " ", style_prompt).strip()
    if not clean_prompt:
        return ""
    if not clean_style or clean_style.lower() in clean_prompt.lower():
        return clean_prompt
    return f"{clean_prompt}, {clean_style}"


def _extract_json_object(raw_content: str) -> dict[str, Any]:
    """Parse JSON response, tolerating optional markdown code fences."""
    text = raw_content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                raise ScriptGenerationError(f"LLM did not return valid JSON: {exc}") from exc
        else:
            raise ScriptGenerationError(f"LLM did not return valid JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise ScriptGenerationError(
            f"Expected JSON object from LLM, got {type(parsed).__name__}."
        )
    return parsed


def _normalize_hashtags(raw_hashtags: Any) -> tuple[str, ...]:
    tokens: list[str] = []
    if isinstance(raw_hashtags, list):
        for item in raw_hashtags:
            if isinstance(item, str):
                tokens.extend(re.split(r"[\s,]+", item.strip()))
    elif isinstance(raw_hashtags, str):
        tokens.extend(re.split(r"[\s,]+", raw_hashtags.strip()))

    normalized: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        clean = token.strip().lstrip("#")
        if not clean:
            continue
        tag = f"#{clean}"
        lower = tag.lower()
        if lower not in seen:
            seen.add(lower)
            normalized.append(tag)
    return tuple(normalized)


def _str_list(raw: Any, fallback: list[str], limit: int = 4) -> list[str]:
    items: list[str] = []
    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, str) and entry.strip():
                items.append(lint_display_text(entry))
            elif isinstance(entry, dict):
                val = lint_display_text(str(entry.get("title") or entry.get("text") or entry.get("label") or ""))
                if val:
                    items.append(val)
    return items[:limit] if items else list(fallback[:limit])


def _normalize_scene_data(
    scene_type: str,
    raw_data: Any,
    *,
    headline: str,
    badge: str,
    narration: str,
) -> dict[str, Any]:
    """Validate and fill safe fallback props for each allowlisted `scene.type`."""
    data = raw_data if isinstance(raw_data, dict) else {}

    if scene_type == "hero_chips":
        chips = _str_list(
            data.get("chips"),
            ["คืออะไร", "ทำงานยังไง", "ใครใช้ได้", "ต้องระวังอะไร"],
            limit=4,
        )
        return {
            "badge": lint_display_text(str(data.get("badge") or badge or "ข่าวเด่น AI")),
            "headline": lint_display_text(str(data.get("headline") or headline)),
            "subtitle": lint_display_text(str(data.get("subtitle") or "")),
            "chips": chips,
        }

    if scene_type == "numbered_list":
        raw_items = data.get("items")
        items: list[dict[str, str]] = []
        if isinstance(raw_items, list):
            for idx, entry in enumerate(raw_items[:4], start=1):
                if isinstance(entry, dict):
                    title = lint_display_text(str(entry.get("title") or entry.get("label") or ""))
                    desc = lint_display_text(str(entry.get("desc") or entry.get("description") or ""))
                    num = str(entry.get("number") or f"{idx:02d}").strip()
                    if title or desc:
                        items.append({"number": num, "title": title or desc, "desc": desc if title else ""})
                elif isinstance(entry, str) and entry.strip():
                    items.append({"number": f"{idx:02d}", "title": lint_display_text(entry), "desc": ""})
        if not items:
            items = [
                {"number": "01", "title": headline, "desc": narration[:90]},
            ]
        return {
            "title": lint_display_text(str(data.get("title") or "ประเด็นสำคัญที่ต้องรู้")),
            "items": items,
        }

    if scene_type == "vs_compare":
        left_points = _str_list(
            data.get("left_points") or data.get("left"),
            ["ใช้เวลานานและต้องตั้งค่าหลายขั้น"],
            limit=3,
        )
        right_points = _str_list(
            data.get("right_points") or data.get("right"),
            ["อัตโนมัติ เร็วขึ้น และแม่นยำกว่าเดิม"],
            limit=3,
        )
        return {
            "title": lint_display_text(str(data.get("title") or "เปรียบเทียบความต่าง")),
            "left_label": lint_display_text(str(data.get("left_label") or "แบบเดิม")),
            "left_points": left_points,
            "right_label": lint_display_text(str(data.get("right_label") or "แบบใหม่")),
            "right_points": right_points,
        }

    if scene_type == "stat_bars":
        raw_stats = data.get("stats") or data.get("items")
        stats: list[dict[str, Any]] = []
        if isinstance(raw_stats, list):
            for entry in raw_stats[:3]:
                if isinstance(entry, dict):
                    label = lint_display_text(str(entry.get("label") or entry.get("title") or ""))
                    value = lint_display_text(str(entry.get("value") or entry.get("metric") or ""))
                    note = lint_display_text(str(entry.get("note") or entry.get("desc") or ""))
                    raw_pct = entry.get("percent", 75)
                    try:
                        pct = max(5, min(100, int(round(float(raw_pct)))))
                    except (TypeError, ValueError):
                        pct = 75
                    # Ensure bar percentage matches displayed % value so chart never contradicts text
                    pct_match = re.match(r"^(\d+(?:\.\d+)?)\s*%$", value)
                    if pct_match:
                        pct = max(5, min(100, int(round(float(pct_match.group(1))))))
                    if label or value:
                        stats.append(
                            {
                                "label": label or "ประสิทธิภาพ",
                                "value": value or f"{pct}%",
                                "percent": pct,
                                "note": note,
                            }
                        )
        if not stats:
            stats = [
                {"label": "ประสิทธิภาพเพิ่มขึ้น", "value": "3x", "percent": 82, "note": headline[:60]},
            ]
        return {
            "title": lint_display_text(str(data.get("title") or "ตัวเลขที่น่าจับตา")),
            "stats": stats,
        }

    if scene_type == "checklist":
        raw_items = data.get("items")
        items = []
        if isinstance(raw_items, list):
            for entry in raw_items[:4]:
                if isinstance(entry, dict):
                    title = lint_display_text(str(entry.get("title") or entry.get("text") or ""))
                    desc = lint_display_text(str(entry.get("desc") or entry.get("description") or ""))
                    if title:
                        items.append({"title": title, "desc": desc})
                elif isinstance(entry, str) and entry.strip():
                    items.append({"title": lint_display_text(entry), "desc": ""})
        if not items:
            items = [{"title": headline, "desc": narration[:90]}]
        return {
            "title": lint_display_text(str(data.get("title") or "สรุปสิ่งที่ควรเตรียมตัว")),
            "items": items,
        }

    # quote_card
    quote = lint_display_text(str(data.get("quote") or data.get("text") or narration or headline))
    return {
        "tag": lint_display_text(str(data.get("tag") or "KEY TAKEAWAY")),
        "quote": quote,
        "author": lint_display_text(str(data.get("author") or data.get("source") or badge or "สรุปประเด็นสำคัญ")),
    }


def _pick_non_repeating_type(requested: str, prev_type: Optional[str], index: int) -> str:
    """Ensure `scene.type` is in `ALLOWLISTED_SCENE_TYPES` and never equals `prev_type`."""
    clean = requested.strip().lower()
    if clean in ALLOWLISTED_SCENE_TYPES and clean != prev_type:
        return clean

    preferred_order = (
        ("hero_chips", "numbered_list", "vs_compare", "stat_bars", "checklist", "quote_card")
        if index == 0
        else ("numbered_list", "checklist", "quote_card", "vs_compare", "stat_bars", "hero_chips")
    )
    for candidate in preferred_order:
        if candidate != prev_type:
            return candidate
    return "quote_card"


def validate_and_build_script(
    payload: dict[str, Any],
    image_style_prompt: str = "",
    last_theme_path: Optional[Path] = None,
) -> VideoScript:
    """Validate LLM storyboard JSON with strict allowlists, text lint, and safe fallbacks."""
    raw_theme = str(payload.get("theme_id") or payload.get("theme") or "").strip().lower()
    theme = pick_non_repeating_theme(raw_theme, last_theme_path=last_theme_path)

    badge = lint_display_text(str(payload.get("badge") or "ข่าวเด่น AI"))
    headline = lint_display_text(str(payload.get("headline") or ""))
    date_label = lint_display_text(str(payload.get("date_label") or "")) or format_thai_date()

    raw_scenes = payload.get("scenes")
    if not headline and isinstance(raw_scenes, list) and raw_scenes:
        first = raw_scenes[0] if isinstance(raw_scenes[0], dict) else {}
        first_data = first.get("data") if isinstance(first.get("data"), dict) else {}
        headline = str(first_data.get("headline") or first_data.get("title") or "").strip()

    if not headline:
        raise ScriptGenerationError("LLM JSON missing required non-empty 'headline'.")

    scenes: list[StoryboardScene] = []
    prev_type: Optional[str] = None

    if isinstance(raw_scenes, list):
        for idx, raw_scene in enumerate(raw_scenes[:6]):
            if not isinstance(raw_scene, dict):
                continue
            narration = sanitize_voiceover_script(
                str(raw_scene.get("narration") or raw_scene.get("voiceover") or "").strip()
            )
            if not narration:
                continue

            requested_type = str(raw_scene.get("type") or "")
            resolved_type = _pick_non_repeating_type(requested_type, prev_type, idx)
            if resolved_type != requested_type.strip().lower():
                logger.warning(
                    "Scene %d adjusted type from %r to %r to satisfy allowlist / non-repeat rule.",
                    idx + 1,
                    requested_type,
                    resolved_type,
                )

            normalized_data = _normalize_scene_data(
                resolved_type,
                raw_scene.get("data"),
                headline=headline,
                badge=badge,
                narration=narration,
            )
            raw_img_prompt = str(raw_scene.get("image_prompt") or "").strip()
            styled_img = (
                append_style_prompt(raw_img_prompt, image_style_prompt)
                if raw_img_prompt
                else ""
            )

            raw_mood = str(raw_scene.get("mood") or "normal").strip().lower()
            resolved_mood = raw_mood if raw_mood in ALLOWLISTED_MOODS else "normal"

            raw_beat_mood = str(raw_scene.get("beat_mood") or "").strip().lower()
            resolved_beat_mood = raw_beat_mood if raw_beat_mood in ALLOWLISTED_MOODS else ""

            emphasis = lint_display_text(str(raw_scene.get("emphasis") or ""))[:48]
            raw_accent = str(raw_scene.get("accent_override") or "").strip()
            accent_override = raw_accent if _HEX_COLOR_PATTERN.match(raw_accent) else ""

            raw_show_mascot = raw_scene.get("show_mascot")
            if isinstance(raw_show_mascot, bool):
                show_mascot = raw_show_mascot
            elif isinstance(raw_show_mascot, str) and raw_show_mascot.strip().lower() in ("true", "false"):
                show_mascot = raw_show_mascot.strip().lower() == "true"
            else:
                show_mascot = resolved_type not in FULLSCREEN_DATA_SCENE_TYPES

            if resolved_type in FULLSCREEN_DATA_SCENE_TYPES:
                show_mascot = False

            scenes.append(
                StoryboardScene(
                    type=resolved_type,
                    narration=narration,
                    data=normalized_data,
                    image_prompt=styled_img,
                    mood=resolved_mood,
                    beat_mood=resolved_beat_mood,
                    emphasis=emphasis,
                    accent_override=accent_override,
                    show_mascot=show_mascot,
                )
            )
            prev_type = resolved_type

    if not scenes:
        raise ScriptGenerationError("LLM JSON returned zero valid scenes with narration.")

    # Guarantee 4-6 scenes by padding cleanly if LLM returned fewer than 4
    fallback_templates = [
        ("hero_chips", headline),
        ("numbered_list", "มาดูรายละเอียดสำคัญของข่าวนี้กันครับ"),
        ("checklist", "สิ่งที่ผู้ใช้งานและนักพัฒนาควรเตรียมรับมือ"),
        ("quote_card", "นี่คืออีกหนึ่งก้าวสำคัญของเทคโนโลยีที่น่าจับตาอย่างใกล้ชิด"),
    ]
    while len(scenes) < 4:
        pad_idx = len(scenes)
        req_type, pad_narration = fallback_templates[pad_idx % len(fallback_templates)]
        resolved_type = _pick_non_repeating_type(req_type, prev_type, pad_idx)
        scenes.append(
            StoryboardScene(
                type=resolved_type,
                narration=pad_narration,
                data=_normalize_scene_data(
                    resolved_type,
                    {},
                    headline=headline,
                    badge=badge,
                    narration=pad_narration,
                ),
                mood="normal",
                show_mascot=resolved_type not in FULLSCREEN_DATA_SCENE_TYPES,
            )
        )
        prev_type = resolved_type

    raw_outro = payload.get("outro") if isinstance(payload.get("outro"), dict) else {}
    outro = OutroCard(
        title=str(raw_outro.get("title") or "ติดตามข่าวเทคโนโลยีอัปเดตทุกวัน").strip(),
        cta=str(raw_outro.get("cta") or "กดติดตามไว้ไม่พลาดทุกเทรนด์ AI").strip(),
    )

    voiceover_script = " ".join(s.narration for s in scenes).strip()
    social_caption = str(payload.get("social_caption") or "").strip() or headline
    hashtags = _normalize_hashtags(payload.get("hashtags")) or ("#AI", "#TechNews", "#ข่าวไอที")

    return VideoScript(
        theme=theme,
        badge=badge,
        headline=headline,
        date_label=date_label,
        scenes=tuple(scenes[:6]),
        outro=outro,
        voiceover_script=voiceover_script,
        social_caption=social_caption,
        hashtags=hashtags,
    )


def _build_prompts(news: NewsItem, config: AppConfig) -> tuple[str, str]:
    """Construct system and user prompts from `LLM_SYSTEM_PROMPT` & `LLM_USER_PROMPT_TEMPLATE`."""
    tts_rule = (
        "Spell out numbers, percentages, currencies, and English acronyms phonetically in "
        "readable Thai inside every scene's `narration` (e.g. 'AI' -> 'เอไอ', '50%' -> 'ห้าสิบเปอร์เซ็นต์') "
        "while keeping visual numbers crisp (e.g. '17x', '50%') inside `data`."
        if config.language.lower().startswith("th")
        else "Keep `narration` natural and easy for TTS to pronounce."
    )

    schema_instructions = (
        "\n\nReturn ONLY a strict JSON object with this exact structure:\n"
        "{\n"
        f'  "theme_id": one of {list(PRIMARY_THEMES)} (pick the palette matching the news topic: editorial_light=business/policy, emerald_fintech=AI/finance/growth, amber_broadcast=breaking/security/urgent, cobalt_minimal=tech/gadgets/science),\n'
        '  "badge": short category label (e.g. "ข่าวใหญ่แห่งวงการ AI", "NEWS", "สรุปเทรนด์"),\n'
        '  "headline": short punchy Thai headline,\n'
        '  "date_label": optional Thai date string,\n'
        '  "scenes": [ 4 to 6 scene objects — NEVER repeat the same "type" consecutively ],\n'
        '  "outro": { "title": "short closing title", "cta": "short call to action" },\n'
        '  "social_caption": engaging Thai caption for social posts,\n'
        '  "hashtags": ["#AI", "#TechNews", ...]\n'
        "}\n\n"
        "Each scene object MUST have: `type`, `narration` (Thai voiceover for that scene), `data`, "
        "`mood` (one of \"normal\", \"excited\", \"surprised\"), `beat_mood` (optional second mood to shift into on the punchline/emphasis), "
        "`emphasis` (short 2-5 word Thai/number highlight pill for that scene, e.g. \"เร็วขึ้น 17 เท่า\"), and `show_mascot` (boolean).\n"
        "Set `show_mascot` to `false` for fullscreen chart/table/comparison scenes (`stat_bars`, `vs_compare`), "
        "and `true` for presenter scenes (`hero_chips`, `numbered_list`, `checklist`, `quote_card`).\n"
        "Allowed `scene.type` values and their `data` schemas:\n"
        '1. "hero_chips": { "badge": "...", "headline": "...", "subtitle": "...", "chips": ["คืออะไร", "ทำงานยังไง", "ใครใช้ได้", "ต้องระวังอะไร"] }\n'
        '2. "numbered_list": { "title": "...", "items": [{ "number": "01", "title": "...", "desc": "..." }] } (2-4 items)\n'
        '3. "vs_compare": { "title": "...", "left_label": "แบบเดิม", "left_points": ["..."], "right_label": "แบบใหม่", "right_points": ["..."] }\n'
        '4. "stat_bars": { "title": "...", "stats": [{ "label": "...", "value": "17x", "percent": 85, "note": "..." }] } (1-3 stats)\n'
        '5. "checklist": { "title": "...", "items": [{ "title": "...", "desc": "..." }] } (2-4 items)\n'
        '6. "quote_card": { "tag": "KEY TAKEAWAY", "quote": "...", "author": "..." }\n\n'
        f"Target total spoken duration: ~{config.script_duration_sec} seconds. Tone: {config.script_tone}.\n"
        "STRICT RULES:\n"
        "- NEVER include emojis, markdown (*, #, _, `, ~), URLs, or parentheses inside `narration`.\n"
        "- Double-check Thai spelling and NEVER glue random English words onto Thai words (no typos like 'ธนาคารlevels' or 'urzgent').\n"
        "- In `stat_bars`, when `value` is a percentage (e.g. '90%'), `percent` MUST equal that exact number.\n"
        f"- {tts_rule}\n"
        "- Do NOT repeat the same `scene.type` in two consecutive scenes."
    )

    system_prompt = f"{config.llm_system_prompt.strip()}{schema_instructions}"

    news_content = (
        f"News Title: {news.title}\n"
        f"Published: {news.published or 'Recent'}\n"
        f"Source Link: {news.link}\n\n"
        f"Article Content:\n{news.content}"
    )

    template = config.llm_user_prompt_template
    if "{news_content}" in template:
        user_prompt = template.replace("{news_content}", news_content)
    else:
        user_prompt = f"{template.rstrip()}\n\n{news_content}"

    return system_prompt, user_prompt


def generate_script(
    news: NewsItem,
    config: AppConfig,
    client: Optional[OpenAI] = None,
) -> VideoScript:
    """Call the configured OpenAI-compatible LLM and return a validated storyboard `VideoScript`."""
    if client is not None:
        llm_client = client
    else:
        from openai import OpenAI as _OpenAI

        llm_client = _OpenAI(
            base_url=config.llm_base_url,
            api_key=config.llm_api_key,
            timeout=float(max(config.http_timeout_sec, 60)),
        )

    system_prompt, user_prompt = _build_prompts(news, config)
    logger.info(
        "Generating dynamic storyboard (~%ss, %s) via model=%s for: %s",
        config.script_duration_sec,
        config.language,
        config.llm_model,
        news.title,
    )

    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    last_exc: Optional[ScriptGenerationError] = None
    for attempt in range(1, 3):
        response = llm_client.chat.completions.create(
            model=config.llm_model,
            response_format={"type": "json_object"},
            messages=messages,
        )

        choices = getattr(response, "choices", None) or []
        if not choices or not getattr(choices[0], "message", None):
            last_exc = ScriptGenerationError("LLM returned an empty choices list.")
            continue

        raw_content = choices[0].message.content or ""
        if not raw_content.strip():
            last_exc = ScriptGenerationError("LLM returned empty message content.")
            continue

        try:
            payload = _extract_json_object(raw_content)
            script = validate_and_build_script(
                payload,
                image_style_prompt=config.image_style_prompt,
                last_theme_path=config.data_dir / "last_theme.json",
            )
            logger.info(
                "Generated valid storyboard | theme=%s | scenes=%d (%s)",
                script.theme,
                len(script.scenes),
                ", ".join(s.type for s in script.scenes),
            )
            return script
        except ScriptGenerationError as exc:
            last_exc = exc
            if attempt < 2:
                logger.warning("Storyboard validation failed (%s); retrying once...", exc)
                messages.append({"role": "assistant", "content": raw_content})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your JSON failed validation: {exc}. Return a complete JSON object "
                            "with theme, badge, headline, 4-6 scenes (each with type, narration, data), "
                            "and outro."
                        ),
                    }
                )

    raise last_exc or ScriptGenerationError("LLM storyboard generation failed.")
