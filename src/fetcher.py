"""RSS news ingestion, full-article text scraping fallback, and deduplication state.

Responsibilities:
- Fetch RSS feed entries from `config.news_rss_url` using `feedparser`.
- Maintain deduplication history in `config.seen_news_path` (`seen_news.json`).
- Skip entries whose `id` or `link` already exists in `seen_news.json`.
- Extract full article text with HTTP timeout (`config.http_timeout_sec`),
  gracefully falling back to the cleaned RSS summary if scraping fails or is blocked.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin, urlparse

import feedparser
import requests
from bs4 import BeautifulSoup

from src.config import AppConfig

logger = logging.getLogger("fetcher")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

MIN_SCRAPED_TEXT_CHARS = 120


@dataclass(frozen=True)
class NewsItem:
    """Normalized news article ready for script generation."""

    item_id: str
    title: str
    link: str
    published: str
    summary: str
    content: str
    used_full_text: bool
    image_urls: tuple[str, ...] = ()


_IGNORED_IMAGE_PATTERNS = (
    "favicon",
    "sprite",
    "spacer",
    "pixel",
    "1x1",
    "avatar",
    "badge",
    "emoji",
    "doubleclick",
    "google-analytics",
    "googlesyndication",
    "gstatic.com/images/branding",
)


def _is_valid_news_image_url(url: str) -> bool:
    """Filter out non-HTTP URLs, SVGs, icons, and tracking pixels."""
    clean = (url or "").strip()
    if not clean or clean.startswith("data:"):
        return False
    parsed = urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False
    lower = clean.lower()
    path_lower = parsed.path.lower()
    if path_lower.endswith((".svg", ".ico", ".gif")):
        return False
    if any(token in lower for token in _IGNORED_IMAGE_PATTERNS):
        return False
    return True


def _parse_int_attr(value: Any) -> int:
    try:
        return int(str(value).strip().rstrip("px"))
    except (TypeError, ValueError):
        return 0


def _extract_images_from_soup(
    soup: BeautifulSoup,
    base_url: str,
    limit: int = 4,
) -> list[str]:
    """Extract main cover and article images from parsed HTML (og:image first)."""
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(raw_url: str) -> None:
        if len(candidates) >= limit:
            return
        resolved = urljoin(base_url, (raw_url or "").strip())
        if _is_valid_news_image_url(resolved) and resolved not in seen:
            seen.add(resolved)
            candidates.append(resolved)

    # 1. Social / OpenGraph cover image meta tags
    meta_selectors = (
        ("meta", {"property": "og:image:secure_url"}),
        ("meta", {"property": "og:image"}),
        ("meta", {"name": "twitter:image"}),
        ("meta", {"name": "twitter:image:src"}),
    )
    for tag_name, attrs in meta_selectors:
        for meta in soup.find_all(tag_name, attrs=attrs):
            content = meta.get("content")
            if isinstance(content, str):
                _add(content)

    # 2. Content images inside <article> or <main>
    container = soup.find("article") or soup.find("main") or soup.body or soup
    for img in container.find_all("img"):
        if len(candidates) >= limit:
            break
        width = _parse_int_attr(img.get("width"))
        height = _parse_int_attr(img.get("height"))
        if (width and width < 180) or (height and height < 120):
            continue
        raw_src = (
            img.get("data-src")
            or img.get("data-original")
            or img.get("data-lazy-src")
            or img.get("src")
            or ""
        )
        if isinstance(raw_src, str):
            _add(raw_src)

    return candidates


def _extract_rss_images(entry: Any, raw_summary: str, limit: int = 4) -> list[str]:
    """Extract fallback image URLs from RSS media tags, enclosures, or summary HTML."""
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(raw_url: str) -> None:
        if len(candidates) >= limit:
            return
        clean = (raw_url or "").strip()
        if _is_valid_news_image_url(clean) and clean not in seen:
            seen.add(clean)
            candidates.append(clean)

    for key in ("media_content", "media_thumbnail", "enclosures", "links"):
        items = entry.get(key) if hasattr(entry, "get") else None
        if isinstance(items, list):
            for item in items:
                if not isinstance(item, dict):
                    continue
                mime = str(item.get("type") or "").lower()
                if key in ("enclosures", "links") and mime and not mime.startswith("image/"):
                    continue
                url = item.get("url") or item.get("href")
                if isinstance(url, str):
                    _add(url)

    if raw_summary and "<img" in raw_summary.lower():
        summary_soup = _make_soup(raw_summary)
        for img in summary_soup.find_all("img"):
            src = img.get("src")
            if isinstance(src, str):
                _add(src)

    return candidates


def _make_soup(html: str) -> BeautifulSoup:
    """Parse HTML using lxml when available, falling back to stdlib html.parser."""
    try:
        return BeautifulSoup(html, "lxml")
    except Exception:
        return BeautifulSoup(html, "html.parser")


def _clean_html_to_text(raw_html: str) -> str:
    """Strip HTML tags and normalize whitespace."""
    if not raw_html:
        return ""
    soup = _make_soup(raw_html)
    for tag in soup(["script", "style", "noscript", "iframe"]):
        tag.decompose()
    text = soup.get_text(separator=" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def load_seen_records(seen_news_path: Path) -> list[dict[str, str]]:
    """Load deduplication records from `seen_news.json`, creating it if absent."""
    if not seen_news_path.exists():
        seen_news_path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write_json(seen_news_path, {"seen": []})
        return []

    try:
        raw_text = seen_news_path.read_text(encoding="utf-8").strip()
        if not raw_text:
            return []
        data = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning(
            "Failed to parse %s (%s). Starting with empty seen history.",
            seen_news_path,
            exc,
        )
        return []

    raw_items: list[Any]
    if isinstance(data, dict) and isinstance(data.get("seen"), list):
        raw_items = data["seen"]
    elif isinstance(data, list):
        raw_items = data
    else:
        logger.warning("Unexpected format in %s; resetting in memory.", seen_news_path)
        return []

    normalized: list[dict[str, str]] = []
    for entry in raw_items:
        if isinstance(entry, str) and entry.strip():
            val = entry.strip()
            normalized.append({"id": val, "link": val})
        elif isinstance(entry, dict):
            rec_id = str(entry.get("id", "")).strip()
            rec_link = str(entry.get("link", "")).strip()
            if rec_id or rec_link:
                normalized.append(
                    {
                        "id": rec_id,
                        "link": rec_link,
                        "title": str(entry.get("title", "")).strip(),
                        "processed_at": str(entry.get("processed_at", "")).strip(),
                    }
                )
    return normalized


def _atomic_write_json(target_path: Path, payload: Any) -> None:
    """Write JSON atomically via a temporary file in the same directory."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(f"{target_path.suffix}.tmp")
    tmp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(tmp_path, target_path)


def is_news_seen(
    item_id: str, link: str, seen_records: list[dict[str, str]]
) -> bool:
    """Return True if either `item_id` or `link` matches any record in `seen_records`."""
    known_keys: set[str] = set()
    for rec in seen_records:
        if rec.get("id"):
            known_keys.add(rec["id"])
        if rec.get("link"):
            known_keys.add(rec["link"])

    if item_id and item_id in known_keys:
        return True
    if link and link in known_keys:
        return True
    return False


def mark_news_seen(
    seen_news_path: Path,
    item: NewsItem,
    max_seen_history: int,
) -> None:
    """Record a processed `NewsItem` in `seen_news.json` and trim to `max_seen_history`."""
    records = load_seen_records(seen_news_path)
    if not is_news_seen(item.item_id, item.link, records):
        records.append(
            {
                "id": item.item_id,
                "link": item.link,
                "title": item.title,
                "processed_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    if max_seen_history > 0 and len(records) > max_seen_history:
        records = records[-max_seen_history:]

    _atomic_write_json(seen_news_path, {"seen": records})
    logger.info(
        "Recorded item in seen_news.json (total tracked: %d/%d): %s",
        len(records),
        max_seen_history,
        item.title,
    )


def _extract_google_news_article_id(url: str) -> str:
    """Return the Google News article token if `url` is a Google News article link, else ''."""
    parsed = urlparse((url or "").strip())
    if not parsed.netloc.lower().endswith("news.google.com"):
        return ""
    match = re.search(r"/(?:rss/)?(?:articles|read)/([^/?#]+)", parsed.path)
    return match.group(1) if match else ""


def _decode_legacy_gnews_id(article_id: str) -> str:
    """Try offline base64 decode for legacy (non-AU_yqL) Google News article IDs."""
    try:
        padded = article_id + "=" * (-len(article_id) % 4)
        raw = base64.urlsafe_b64decode(padded)
    except Exception:
        return ""
    if b"AU_yqL" in raw:
        return ""
    match = re.search(rb"https?://[^\x00-\x20\"'<>\\]+", raw)
    if not match:
        return ""
    try:
        candidate = match.group(0).decode("utf-8", errors="ignore").strip()
    except Exception:
        return ""
    return candidate if candidate.startswith(("http://", "https://")) else ""


def _parse_gnews_batchexecute_url(body_text: str) -> str:
    """Extract the resolved publisher URL from a Google News `batchexecute` response."""
    if not body_text:
        return ""
    for line in body_text.splitlines():
        trimmed = line.strip()
        if not trimmed or trimmed.startswith(")]}'") or "garturlres" not in trimmed:
            continue
        try:
            outer = json.loads(trimmed)
        except json.JSONDecodeError:
            continue
        if isinstance(outer, list):
            for item in outer:
                if isinstance(item, list) and len(item) >= 3 and isinstance(item[2], str):
                    try:
                        inner = json.loads(item[2])
                    except json.JSONDecodeError:
                        continue
                    if (
                        isinstance(inner, list)
                        and len(inner) >= 2
                        and isinstance(inner[1], str)
                        and inner[1].startswith(("http://", "https://"))
                    ):
                        return inner[1].strip()
    # Regex fallback if outer JSON framing changes slightly
    match = re.search(r'garturlres\\",\\"(https?://[^\\"]+)', body_text)
    if match:
        return match.group(1).strip()
    return ""


def resolve_google_news_url(url: str, timeout_sec: int = 10) -> str:
    """Resolve a `news.google.com/rss/articles/...` wrapper link to the real publisher URL."""
    article_id = _extract_google_news_article_id(url)
    if not article_id:
        return url

    legacy_url = _decode_legacy_gnews_id(article_id)
    if legacy_url:
        return legacy_url

    headers = {
        "User-Agent": USER_AGENT,
        "Accept-Language": "th,en-US;q=0.9,en;q=0.8",
    }
    try:
        stub_resp = requests.get(
            f"https://news.google.com/articles/{article_id}",
            headers=headers,
            timeout=timeout_sec,
            allow_redirects=True,
        )
        stub_resp.raise_for_status()
    except requests.RequestException as exc:
        logger.info("Google News stub fetch failed (%s); keeping original URL.", exc)
        return url

    final_stub_url = str(getattr(stub_resp, "url", "") or "")
    if final_stub_url and not urlparse(final_stub_url).netloc.lower().endswith("news.google.com"):
        return final_stub_url

    sg_match = re.search(r'data-n-a-sg="([^"]+)"', stub_resp.text)
    ts_match = re.search(r'data-n-a-ts="([^"]+)"', stub_resp.text)
    if not sg_match or not ts_match:
        logger.info("Google News signature/timestamp not found for article_id=%s.", article_id[:24])
        return url

    signature = sg_match.group(1)
    try:
        timestamp = int(ts_match.group(1))
    except ValueError:
        return url

    inner_req = json.dumps(
        [
            "garturlreq",
            [
                ["X", "X", ["X", "X"], None, None, 1, 1, "TH:th", None, 1, None, None, None, None, None, 0, 1],
                "X",
                "X",
                1,
                [1, 1, 1],
                1,
                1,
                None,
                0,
                0,
                None,
                0,
            ],
            article_id,
            timestamp,
            signature,
        ],
        separators=(",", ":"),
    )
    f_req = json.dumps([[["Fbv4je", inner_req, None, "generic"]]], separators=(",", ":"))

    try:
        batch_resp = requests.post(
            "https://news.google.com/_/DotsSplashUi/data/batchexecute",
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            },
            data=f"f.req={quote(f_req)}",
            timeout=timeout_sec,
        )
        batch_resp.raise_for_status()
    except requests.RequestException as exc:
        logger.info("Google News batchexecute decode failed (%s); keeping original URL.", exc)
        return url

    decoded_url = _parse_gnews_batchexecute_url(batch_resp.text)
    if decoded_url:
        logger.info("Resolved Google News link -> %s", decoded_url)
        return decoded_url
    return url


def scrape_article_content_and_images(
    url: str,
    timeout_sec: int,
) -> tuple[str, list[str]]:
    """Download `url` and extract both readable article body text and image URLs.

    Returns `("", [])` on network error or non-HTML response so callers can fall back cleanly.
    """
    if not url:
        return "", []

    target_url = resolve_google_news_url(url, timeout_sec=timeout_sec)

    try:
        response = requests.get(
            target_url,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "th,en-US;q=0.9,en;q=0.8"},
            timeout=timeout_sec,
            allow_redirects=True,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.info("Full-text scrape skipped for %s (%s); using RSS summary.", target_url, exc)
        return "", []

    content_type = response.headers.get("Content-Type", "").lower()
    if content_type and "html" not in content_type and "xml" not in content_type:
        logger.info("Non-HTML content-type (%s) at %s; using RSS summary.", content_type, url)
        return "", []

    soup = _make_soup(response.text)
    final_url = str(getattr(response, "url", "") or url)
    images = _extract_images_from_soup(soup, final_url, limit=4)

    for noise in soup(
        ["script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg"]
    ):
        noise.decompose()

    container = soup.find("article") or soup.find("main") or soup.body or soup
    paragraphs = [
        re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
        for p in container.find_all("p")
    ]
    meaningful = [p for p in paragraphs if len(p) >= 25]
    joined = "\n".join(meaningful).strip()

    if len(joined) < MIN_SCRAPED_TEXT_CHARS:
        logger.info(
            "Scraped text too short (%d chars) from %s; falling back to RSS summary.",
            len(joined),
            url,
        )
        return "", images

    # Cap article body length to avoid blowing up LLM token budgets on giant pages
    return joined[:8000], images


def scrape_article_text(url: str, timeout_sec: int) -> str:
    """Attempt to download and extract readable article body text from `url`."""
    text, _ = scrape_article_content_and_images(url, timeout_sec=timeout_sec)
    return text


def _fetch_raw_feed(rss_url: str, timeout_sec: int) -> feedparser.FeedParserDict:
    """Download RSS XML with explicit HTTP timeout and parse via `feedparser`."""
    response = requests.get(
        rss_url,
        headers={"User-Agent": USER_AGENT},
        timeout=timeout_sec,
    )
    response.raise_for_status()
    parsed = feedparser.parse(response.content)
    if getattr(parsed, "bozo", False) and not getattr(parsed, "entries", None):
        bozo_exc = getattr(parsed, "bozo_exception", "Malformed RSS feed")
        raise ValueError(f"Invalid RSS feed from {rss_url}: {bozo_exc}")
    return parsed


def fetch_unseen_news(config: AppConfig) -> list[NewsItem]:
    """Fetch up to `config.max_news_per_run` unseen news articles from `config.news_rss_url`."""
    logger.info("Fetching RSS feed: %s", config.news_rss_url)
    feed = _fetch_raw_feed(config.news_rss_url, timeout_sec=config.http_timeout_sec)
    entries = getattr(feed, "entries", []) or []
    logger.info("RSS feed returned %d entries.", len(entries))

    seen_records = load_seen_records(config.seen_news_path)
    selected: list[NewsItem] = []
    batch_keys: set[str] = set()

    for entry in entries:
        if len(selected) >= config.max_news_per_run:
            break

        link = str(entry.get("link", "")).strip()
        raw_id = str(entry.get("id") or entry.get("guid") or link).strip()
        title = _clean_html_to_text(str(entry.get("title", "")).strip())

        if not title or (not raw_id and not link):
            continue

        if raw_id in batch_keys or (link and link in batch_keys):
            continue

        if is_news_seen(raw_id, link, seen_records):
            continue

        raw_summary = str(
            entry.get("summary") or entry.get("description") or ""
        ).strip()
        summary = _clean_html_to_text(raw_summary)
        published = str(entry.get("published") or entry.get("updated") or "").strip()

        scraped_body, article_images = scrape_article_content_and_images(
            link, timeout_sec=config.http_timeout_sec
        )
        if scraped_body:
            content = scraped_body
            used_full_text = True
        else:
            content = summary or title
            used_full_text = False

        rss_images = _extract_rss_images(entry, raw_summary, limit=4)
        merged_images: list[str] = []
        for img_url in (*article_images, *rss_images):
            if img_url not in merged_images:
                merged_images.append(img_url)
            if len(merged_images) >= 4:
                break

        batch_keys.add(raw_id)
        if link:
            batch_keys.add(link)

        selected.append(
            NewsItem(
                item_id=raw_id,
                title=title,
                link=link,
                published=published,
                summary=summary,
                content=content,
                used_full_text=used_full_text,
                image_urls=tuple(merged_images),
            )
        )
        logger.info(
            "Selected unseen news [%d/%d] (full_text=%s, images=%d): %s",
            len(selected),
            config.max_news_per_run,
            used_full_text,
            len(merged_images),
            title,
        )

    if not selected:
        logger.info("No new unseen news items found in this cycle.")

    return selected
