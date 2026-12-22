"""Approval delivery (Discord Webhook) and direct social media publishing.

Responsibilities:
- Mark processed news items in `seen_news.json` (trimmed to `MAX_SEEN_HISTORY`).
- When `REQUIRE_APPROVAL=true`: send a formatted Discord embed (`headline`,
  `social_caption`, hashtags, source link) with the rendered `.mp4` attached via
  `multipart/form-data`. Gracefully omits the binary attachment and reports the
  output file path if the `.mp4` exceeds Discord's 25 MB limit (or HTTP 413).
- When `REQUIRE_APPROVAL=false`: publish directly to `TARGET_PLATFORMS` via
  `SOCIAL_PUBLISHER_PROVIDER` (e.g., Ayrshare).
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from src.config import AppConfig
from src.fetcher import NewsItem, mark_news_seen
from src.media_gen import GeneratedMedia
from src.scripter import VideoScript

logger = logging.getLogger("publisher")

DISCORD_MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024  # 25 MB standard Discord limit


class PublishError(RuntimeError):
    """Raised when Discord delivery or social media publishing fails."""


@dataclass(frozen=True)
class PublishResult:
    """Outcome summary returned after publishing or submitting for approval."""

    mode: str  # "discord_approval" | "social_direct"
    attached_video: bool
    detail: str


def _format_caption_with_hashtags(script: VideoScript) -> str:
    hashtags_line = " ".join(script.hashtags).strip()
    if hashtags_line:
        return f"{script.social_caption}\n\n{hashtags_line}"
    return script.social_caption


def _build_discord_payload(
    news: NewsItem,
    script: VideoScript,
    media: GeneratedMedia,
    config: AppConfig,
    oversized_note: bool = False,
) -> dict[str, Any]:
    """Build Discord Webhook JSON payload with role mention and rich embed."""
    content_parts: list[str] = []
    if config.discord_mention_role_id:
        content_parts.append(f"<@&{config.discord_mention_role_id}>")
    content_parts.append("วิดีโอข่าวใหม่พร้อมตรวจสอบแล้วครับ")

    file_size_mb = media.video_path.stat().st_size / (1024 * 1024)
    caption_block = _format_caption_with_hashtags(script)
    # Discord embed description limit is 4096 chars
    if len(caption_block) > 3900:
        caption_block = caption_block[:3897] + "..."

    source_value = "N/A"
    if news.link:
        md_link = f"[อ่านข่าวต้นฉบับ]({news.link})"
        if len(md_link) <= 1024:
            source_value = md_link
        elif len(news.link) <= 1024:
            source_value = news.link
        else:
            source_value = news.link[:1020] + "..."

    fields: list[dict[str, Any]] = [
        {
            "name": "Source",
            "value": source_value,
            "inline": False,
        },
        {
            "name": "Video Info",
            "value": (
                f"Duration: `{media.duration_sec:.1f}s` | "
                f"Size: `{file_size_mb:.2f} MB` | "
                f"Renderer: `{media.renderer_used}`"
            ),
            "inline": False,
        },
    ]

    if oversized_note:
        fields.append(
            {
                "name": "Attachment Skipped",
                "value": (
                    f"ไฟล์วิดีโอมีขนาด `{file_size_mb:.2f} MB` เกินขีดจำกัดการแนบไฟล์ของ Discord\n"
                    f"สามารถเปิดดูไฟล์ได้จากพาธ: `{media.video_path}`"
                ),
                "inline": False,
            }
        )

    embed: dict[str, Any] = {
        "title": (script.headline or "ข่าวเทคโนโลยีใหม่")[:256],
        "description": caption_block,
        "color": 0x3B82F6,
        "fields": fields,
        "footer": {"text": f"news-python-video-bot • {media.video_path.name}"[:2048]},
    }
    if news.link and news.link.startswith(("http://", "https://")) and len(news.link) <= 2000:
        embed["url"] = news.link

    return {
        "content": " ".join(content_parts),
        "embeds": [embed],
    }


def _send_discord_approval(
    news: NewsItem,
    script: VideoScript,
    media: GeneratedMedia,
    config: AppConfig,
) -> PublishResult:
    """Send approval embed and (if <= 25 MB) `.mp4` attachment to Discord Webhook."""
    video_size = media.video_path.stat().st_size
    timeout = max(config.http_timeout_sec, 60)

    if video_size > DISCORD_MAX_ATTACHMENT_BYTES:
        logger.warning(
            "Video %s is %.2f MB (exceeds 25 MB Discord limit); sending path reference instead.",
            media.video_path.name,
            video_size / (1024 * 1024),
        )
        payload = _build_discord_payload(news, script, media, config, oversized_note=True)
        resp = requests.post(config.discord_webhook_url, json=payload, timeout=timeout)
        if resp.status_code >= 400:
            raise PublishError(
                f"Discord webhook failed ({resp.status_code}): {resp.text[:300]}"
            )
        return PublishResult(
            mode="discord_approval",
            attached_video=False,
            detail=f"Sent Discord embed with file path (video size {video_size} bytes > 25 MB)",
        )

    payload = _build_discord_payload(news, script, media, config, oversized_note=False)
    with media.video_path.open("rb") as video_fh:
        resp = requests.post(
            config.discord_webhook_url,
            data={"payload_json": json.dumps(payload, ensure_ascii=False)},
            files={"files[0]": (media.video_path.name, video_fh, "video/mp4")},
            timeout=timeout,
        )

    if resp.status_code == 413:
        logger.warning(
            "Discord returned 413 Payload Too Large for %s; retrying with file path notice.",
            media.video_path.name,
        )
        fallback_payload = _build_discord_payload(
            news, script, media, config, oversized_note=True
        )
        retry = requests.post(
            config.discord_webhook_url, json=fallback_payload, timeout=timeout
        )
        if retry.status_code >= 400:
            raise PublishError(
                f"Discord fallback webhook failed ({retry.status_code}): {retry.text[:300]}"
            )
        return PublishResult(
            mode="discord_approval",
            attached_video=False,
            detail="Sent Discord embed with file path after HTTP 413",
        )

    if resp.status_code >= 400:
        raise PublishError(
            f"Discord webhook failed ({resp.status_code}): {resp.text[:300]}"
        )

    logger.info(
        "Sent video %s to Discord Webhook for approval.",
        media.video_path.name,
    )
    return PublishResult(
        mode="discord_approval",
        attached_video=True,
        detail=f"Sent Discord embed + attached {media.video_path.name}",
    )


def _publish_via_ayrshare(
    script: VideoScript,
    media: GeneratedMedia,
    config: AppConfig,
) -> PublishResult:
    """Upload `.mp4` to Ayrshare and publish across `config.target_platforms`."""
    headers = {"Authorization": f"Bearer {config.social_publisher_api_key}"}
    timeout = max(config.http_timeout_sec, 120)

    # 1. Upload video binary to Ayrshare media endpoint
    logger.info("Uploading %s to Ayrshare media storage...", media.video_path.name)
    with media.video_path.open("rb") as video_fh:
        upload_resp = requests.post(
            "https://api.ayrshare.com/api/media/upload",
            headers=headers,
            files={"file": (media.video_path.name, video_fh, "video/mp4")},
            timeout=timeout,
        )

    if upload_resp.status_code >= 400:
        raise PublishError(
            f"Ayrshare media upload failed ({upload_resp.status_code}): {upload_resp.text[:300]}"
        )

    upload_data = upload_resp.json()
    media_url = upload_data.get("url") or upload_data.get("accessUrl")
    if not media_url:
        raise PublishError(f"Ayrshare media upload did not return a URL: {upload_data!r}")

    # 2. Create social post targeting configured platforms
    post_payload = {
        "post": _format_caption_with_hashtags(script),
        "platforms": list(config.target_platforms),
        "mediaUrls": [media_url],
        "isVideo": True,
    }
    post_resp = requests.post(
        "https://api.ayrshare.com/api/post",
        headers={**headers, "Content-Type": "application/json"},
        json=post_payload,
        timeout=timeout,
    )
    if post_resp.status_code >= 400:
        raise PublishError(
            f"Ayrshare publish failed ({post_resp.status_code}): {post_resp.text[:300]}"
        )

    platforms_str = ", ".join(config.target_platforms)
    logger.info("Published video via Ayrshare to platforms: %s", platforms_str)
    return PublishResult(
        mode="social_direct",
        attached_video=True,
        detail=f"Published to {platforms_str} via Ayrshare",
    )


def _format_facebook_description(
    news: NewsItem,
    script: VideoScript,
    config: AppConfig | None = None,
) -> str:
    parts = [script.headline.strip(), "", _format_caption_with_hashtags(script)]
    if config is not None and getattr(config, "facebook_label_ai_content", False):
        disclosure = (
            "หมายเหตุ: ภาพประกอบและเสียงพากย์สร้างด้วย AI"
            if config.language.lower().startswith("th")
            else "Note: Visuals and voiceover are AI-generated."
        )
        parts.extend(["", disclosure])
    if news.link:
        parts.extend(["", f"ที่มา: {news.link}"])
    return "\n".join(parts).strip()


def _resolve_facebook_page_credentials(config: AppConfig) -> tuple[str, str]:
    """Verify `(page_id, page_access_token)`, auto-exchanging a User Token via `/me/accounts` if needed."""
    ver = config.facebook_graph_version.strip("/")
    configured_page_id = config.facebook_page_id.strip()
    token = config.facebook_page_access_token.strip()

    try:
        me_resp = requests.get(
            f"https://graph.facebook.com/{ver}/me",
            params={"fields": "id,name", "access_token": token},
            timeout=15,
        )
        if me_resp.status_code == 200:
            me_data = me_resp.json()
            me_id = str(me_data.get("id", "")).strip()
            me_name = me_data.get("name", "")
            if me_id == configured_page_id:
                logger.info("Verified Facebook Page Token for page '%s' (id=%s).", me_name, me_id)
                return configured_page_id, token

            # Token belongs to a User (or different Page); try exchanging via /me/accounts
            acct_resp = requests.get(
                f"https://graph.facebook.com/{ver}/me/accounts",
                params={"fields": "id,name,access_token", "access_token": token},
                timeout=15,
            )
            if acct_resp.status_code == 200:
                pages = acct_resp.json().get("data") or []
                for p in pages:
                    if str(p.get("id", "")).strip() == configured_page_id and p.get("access_token"):
                        logger.info(
                            "Auto-exchanged User Token -> Page Access Token for '%s' (id=%s).",
                            p.get("name"),
                            configured_page_id,
                        )
                        return configured_page_id, str(p["access_token"]).strip()

                if len(pages) == 1 and pages[0].get("id") and pages[0].get("access_token"):
                    found_id = str(pages[0]["id"]).strip()
                    logger.warning(
                        "FACEBOOK_PAGE_ID=%s did not match; auto-using sole managed page '%s' (id=%s).",
                        configured_page_id,
                        pages[0].get("name"),
                        found_id,
                    )
                    return found_id, str(pages[0]["access_token"]).strip()

                if pages:
                    available = ", ".join(f"{p.get('name')} (id={p.get('id')})" for p in pages)
                    logger.warning(
                        "FACEBOOK_PAGE_ID=%s not in managed pages: [%s]",
                        configured_page_id,
                        available,
                    )
    except requests.RequestException:
        pass

    return configured_page_id, token


def _publish_facebook_page_video_fallback(
    news: NewsItem,
    script: VideoScript,
    media: GeneratedMedia,
    config: AppConfig,
    page_id: str | None = None,
    token: str | None = None,
) -> PublishResult:
    """Fallback uploader using standard Facebook Page Videos endpoint (`/{page_id}/videos`)."""
    ver = config.facebook_graph_version.strip("/")
    resolved_page_id = page_id or config.facebook_page_id
    resolved_token = token or config.facebook_page_access_token
    url = f"https://graph-video.facebook.com/{ver}/{resolved_page_id}/videos"
    description = _format_facebook_description(news, script, config)
    timeout = max(config.http_timeout_sec, 180)
    label_ai = bool(getattr(config, "facebook_label_ai_content", False))

    logger.info(
        "Uploading %s via standard Facebook Page Video endpoint (page_id=%s, ai_label=%s)...",
        media.video_path.name,
        resolved_page_id,
        label_ai,
    )
    form_data: dict[str, str] = {
        "access_token": resolved_token,
        "title": script.headline[:250],
        "description": description,
    }
    if label_ai:
        form_data["is_ai_generated"] = "true"

    with media.video_path.open("rb") as video_fh:
        resp = requests.post(
            url,
            data=form_data,
            files={"source": (media.video_path.name, video_fh, "video/mp4")},
            timeout=timeout,
        )

    if resp.status_code == 400 and label_ai and "is_ai_generated" in (resp.text or ""):
        logger.warning(
            "Facebook Page Videos endpoint rejected is_ai_generated on %s; retrying with caption disclosure only.",
            ver,
        )
        form_data.pop("is_ai_generated", None)
        with media.video_path.open("rb") as video_fh:
            resp = requests.post(
                url,
                data=form_data,
                files={"source": (media.video_path.name, video_fh, "video/mp4")},
                timeout=timeout,
            )

    if resp.status_code >= 400:
        raise PublishError(
            f"Facebook Page video upload failed ({resp.status_code}): {resp.text[:400]}"
        )

    video_id = resp.json().get("id", "unknown")
    logger.info("Published Facebook Page Video successfully (video_id=%s).", video_id)
    return PublishResult(
        mode="social_direct",
        attached_video=True,
        detail=f"Published to Facebook Page Videos (video_id={video_id})",
    )


def _publish_via_facebook(
    news: NewsItem,
    script: VideoScript,
    media: GeneratedMedia,
    config: AppConfig,
) -> PublishResult:
    """Publish vertical video directly to Facebook Page Reels via Meta Graph API (3-step upload)."""
    page_id, token = _resolve_facebook_page_credentials(config)

    # Facebook Reels requires duration between 3 and 90 seconds; use Page Videos outside that range
    if media.duration_sec < 3.0 or media.duration_sec > 90.0:
        logger.info(
            "Video duration %.1fs is outside Facebook Reels 3-90s window; using Page Videos endpoint.",
            media.duration_sec,
        )
        return _publish_facebook_page_video_fallback(
            news, script, media, config, page_id=page_id, token=token
        )

    ver = config.facebook_graph_version.strip("/")
    reels_endpoint = f"https://graph.facebook.com/{ver}/{page_id}/video_reels"
    timeout = max(config.http_timeout_sec, 180)

    try:
        # Step 1: Initialize Reel upload session
        logger.info("Initializing Facebook Reel upload session for page_id=%s...", page_id)
        init_resp = requests.post(
            reels_endpoint,
            json={"upload_phase": "start", "access_token": token},
            timeout=timeout,
        )
        if init_resp.status_code >= 400:
            raise PublishError(
                f"Reels start phase failed ({init_resp.status_code}): {init_resp.text[:300]}"
            )

        init_data = init_resp.json()
        video_id = init_data.get("video_id")
        if not video_id:
            raise PublishError(f"Reels start phase missing video_id: {init_data!r}")

        upload_url = (
            init_data.get("upload_url")
            or f"https://rupload.facebook.com/video-upload/{ver}/{video_id}"
        )

        # Step 2: Upload binary MP4 to rupload.facebook.com
        file_size = media.video_path.stat().st_size
        logger.info(
            "Uploading %s (%d bytes) to Facebook Reels rupload (video_id=%s)...",
            media.video_path.name,
            file_size,
            video_id,
        )
        with media.video_path.open("rb") as video_fh:
            upload_resp = requests.post(
                upload_url,
                headers={
                    "Authorization": f"OAuth {token}",
                    "offset": "0",
                    "file_size": str(file_size),
                    "Content-Type": "application/octet-stream",
                },
                data=video_fh,
                timeout=timeout,
            )
        if upload_resp.status_code >= 400:
            raise PublishError(
                f"Reels binary upload failed ({upload_resp.status_code}): {upload_resp.text[:300]}"
            )

        # Step 3: Finish session and publish Reel with caption + hashtags + AI disclosure label
        description = _format_facebook_description(news, script, config)
        label_ai = bool(getattr(config, "facebook_label_ai_content", False))
        finish_data: dict[str, str] = {
            "access_token": token,
            "video_id": video_id,
            "upload_phase": "finish",
            "video_state": "PUBLISHED",
            "description": description,
        }
        if label_ai:
            finish_data["is_ai_generated"] = "true"

        finish_resp = requests.post(
            reels_endpoint,
            data=finish_data,
            timeout=timeout,
        )
        if (
            finish_resp.status_code == 400
            and label_ai
            and "is_ai_generated" in (finish_resp.text or "")
        ):
            logger.warning(
                "Facebook Reels finish phase rejected is_ai_generated on %s; "
                "retrying without parameter (consider upgrading FACEBOOK_GRAPH_VERSION).",
                ver,
            )
            finish_data.pop("is_ai_generated", None)
            finish_resp = requests.post(
                reels_endpoint,
                data=finish_data,
                timeout=timeout,
            )

        if finish_resp.status_code >= 400:
            raise PublishError(
                f"Reels finish phase failed ({finish_resp.status_code}): {finish_resp.text[:300]}"
            )

        logger.info(
            "Published Facebook Reel successfully (video_id=%s, ai_label=%s)!",
            video_id,
            "is_ai_generated" in finish_data,
        )
        result = PublishResult(
            mode="social_direct",
            attached_video=True,
            detail=f"Published to Facebook Reels (video_id={video_id})",
        )
    except PublishError as exc:
        logger.warning(
            "Facebook Reels upload encountered error (%s); attempting Page Video fallback...",
            exc,
        )
        result = _publish_facebook_page_video_fallback(
            news, script, media, config, page_id=page_id, token=token
        )

    return result


# ---------------------------------------------------------------------------
# YouTube Shorts (YouTube Data API v3)
# ---------------------------------------------------------------------------


def _youtube_access_token(config: AppConfig) -> str:
    """Exchange the long-lived YouTube OAuth refresh token for a short-lived access token."""
    resp = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": config.youtube_client_id,
            "client_secret": config.youtube_client_secret,
            "refresh_token": config.youtube_refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    if resp.status_code >= 400:
        raise PublishError(f"YouTube token refresh failed ({resp.status_code}): {resp.text[:300]}")
    token = resp.json().get("access_token")
    if not token:
        raise PublishError("YouTube token refresh returned no access_token.")
    return token


def _publish_via_youtube(
    news: NewsItem,
    script: VideoScript,
    media: GeneratedMedia,
    config: AppConfig,
) -> PublishResult:
    """Upload the vertical video as a YouTube Short via resumable upload."""
    access_token = _youtube_access_token(config)

    # YouTube titles are max 100 chars; keep room for the #Shorts tag
    title = f"{script.headline.strip()[:88]} #Shorts"
    description = _format_facebook_description(news, script)
    if "#shorts" not in description.lower():
        description = f"{description}\n\n#Shorts"
    tags = [t.lstrip("#") for t in script.hashtags][:15]
    file_size = media.video_path.stat().st_size
    timeout = max(config.http_timeout_sec, 300)

    logger.info("Initializing YouTube resumable upload (%d bytes)...", file_size)
    init_resp = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos",
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(file_size),
            "X-Upload-Content-Type": "video/mp4",
        },
        json={
            "snippet": {
                "title": title,
                "description": description[:4900],
                "tags": tags,
                "categoryId": config.youtube_category_id,
                "defaultLanguage": config.language,
            },
            "status": {
                "privacyStatus": config.youtube_privacy_status,
                "selfDeclaredMadeForKids": False,
            },
        },
        timeout=60,
    )
    if init_resp.status_code >= 400:
        raise PublishError(
            f"YouTube upload init failed ({init_resp.status_code}): {init_resp.text[:400]}"
        )
    upload_url = init_resp.headers.get("Location")
    if not upload_url:
        raise PublishError("YouTube upload init returned no Location header.")

    with media.video_path.open("rb") as video_fh:
        upload_resp = requests.put(
            upload_url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "video/mp4",
                "Content-Length": str(file_size),
            },
            data=video_fh,
            timeout=timeout,
        )
    if upload_resp.status_code not in (200, 201):
        raise PublishError(
            f"YouTube video upload failed ({upload_resp.status_code}): {upload_resp.text[:400]}"
        )

    video_id = upload_resp.json().get("id", "unknown")
    logger.info(
        "Published YouTube Short (video_id=%s, privacy=%s).",
        video_id,
        config.youtube_privacy_status,
    )
    return PublishResult(
        mode="social_direct",
        attached_video=True,
        detail=f"YouTube Shorts https://youtube.com/shorts/{video_id} ({config.youtube_privacy_status})",
    )


# ---------------------------------------------------------------------------
# TikTok (Content Posting API v2 - Direct Post)
# ---------------------------------------------------------------------------

TIKTOK_API = "https://open.tiktokapis.com/v2"
_TIKTOK_MIN_CHUNK = 5 * 1024 * 1024
_TIKTOK_CHUNK = 10 * 1024 * 1024


def _tiktok_token_store(config: AppConfig) -> Path:
    return config.data_dir / "tiktok_token.json"


def _tiktok_access_token(config: AppConfig) -> str:
    """Refresh TikTok access token; TikTok may rotate refresh tokens, so persist the newest one."""
    store = _tiktok_token_store(config)
    refresh_token = config.tiktok_refresh_token
    if store.exists():
        try:
            saved = json.loads(store.read_text(encoding="utf-8"))
            refresh_token = saved.get("refresh_token") or refresh_token
        except (OSError, json.JSONDecodeError):
            pass

    resp = requests.post(
        f"{TIKTOK_API}/oauth/token/",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "client_key": config.tiktok_client_key,
            "client_secret": config.tiktok_client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        timeout=30,
    )
    data = resp.json() if resp.content else {}
    if resp.status_code >= 400 or not data.get("access_token"):
        raise PublishError(f"TikTok token refresh failed ({resp.status_code}): {resp.text[:300]}")

    new_refresh = data.get("refresh_token")
    if new_refresh:
        try:
            store.parent.mkdir(parents=True, exist_ok=True)
            store.write_text(
                json.dumps({"refresh_token": new_refresh, "open_id": data.get("open_id")}),
                encoding="utf-8",
            )
        except OSError as exc:
            logger.warning("Could not persist rotated TikTok refresh token: %s", exc)
    return data["access_token"]


def _tiktok_check(resp: requests.Response, stage: str) -> dict[str, Any]:
    try:
        body = resp.json()
    except ValueError:
        body = {}
    err = (body.get("error") or {}) if isinstance(body, dict) else {}
    if resp.status_code >= 400 or (err.get("code") and err.get("code") != "ok"):
        raise PublishError(f"TikTok {stage} failed ({resp.status_code}): {resp.text[:400]}")
    return body.get("data") or {}


def _publish_via_tiktok(
    news: NewsItem,
    script: VideoScript,
    media: GeneratedMedia,
    config: AppConfig,
) -> PublishResult:
    """Direct-post the video to TikTok via Content Posting API (FILE_UPLOAD)."""
    access_token = _tiktok_access_token(config)
    auth_json = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; charset=UTF-8",
    }

    # 1. Query creator info to pick an allowed privacy level
    creator = _tiktok_check(
        requests.post(f"{TIKTOK_API}/post/publish/creator_info/query/", headers=auth_json, timeout=30),
        "creator_info",
    )
    allowed = creator.get("privacy_level_options") or ["SELF_ONLY"]
    privacy = config.tiktok_privacy_level if config.tiktok_privacy_level in allowed else (
        "SELF_ONLY" if "SELF_ONLY" in allowed else allowed[0]
    )
    if privacy != config.tiktok_privacy_level:
        logger.warning(
            "TikTok privacy %s not allowed for this account/app (allowed=%s); using %s.",
            config.tiktok_privacy_level,
            allowed,
            privacy,
        )

    max_dur = creator.get("max_video_post_duration_sec")
    if max_dur and media.duration_sec > float(max_dur):
        raise PublishError(
            f"Video {media.duration_sec:.1f}s exceeds TikTok max {max_dur}s for this creator."
        )

    # 2. Init upload with chunk plan (last chunk absorbs remainder)
    video_size = media.video_path.stat().st_size
    if video_size <= _TIKTOK_MIN_CHUNK:
        chunk_size, chunk_count = video_size, 1
    else:
        chunk_size = _TIKTOK_CHUNK
        chunk_count = max(1, video_size // chunk_size)

    caption = f"{script.headline}\n\n{_format_caption_with_hashtags(script)}"[:2200]
    init = _tiktok_check(
        requests.post(
            f"{TIKTOK_API}/post/publish/video/init/",
            headers=auth_json,
            json={
                "post_info": {
                    "title": caption,
                    "privacy_level": privacy,
                    "disable_comment": False,
                    "disable_duet": False,
                    "disable_stitch": False,
                    "is_aigc": True,
                },
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": video_size,
                    "chunk_size": chunk_size,
                    "total_chunk_count": chunk_count,
                },
            },
            timeout=60,
        ),
        "video/init",
    )
    publish_id = init.get("publish_id")
    upload_url = init.get("upload_url")
    if not publish_id or not upload_url:
        raise PublishError(f"TikTok init returned no publish_id/upload_url: {init!r}")

    # 3. Upload chunks with Content-Range
    logger.info("Uploading %d bytes to TikTok in %d chunk(s)...", video_size, chunk_count)
    with media.video_path.open("rb") as fh:
        for idx in range(chunk_count):
            start = idx * chunk_size
            end = video_size - 1 if idx == chunk_count - 1 else start + chunk_size - 1
            fh.seek(start)
            payload = fh.read(end - start + 1)
            put = requests.put(
                upload_url,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(payload)),
                    "Content-Range": f"bytes {start}-{end}/{video_size}",
                },
                data=payload,
                timeout=max(config.http_timeout_sec, 300),
            )
            if put.status_code not in (200, 201, 206):
                raise PublishError(
                    f"TikTok chunk {idx + 1}/{chunk_count} upload failed ({put.status_code}): {put.text[:300]}"
                )

    # 4. Poll publish status briefly (processing continues server-side either way)
    status = "PROCESSING_UPLOAD"
    for _ in range(12):
        time.sleep(5)
        try:
            st = _tiktok_check(
                requests.post(
                    f"{TIKTOK_API}/post/publish/status/fetch/",
                    headers=auth_json,
                    json={"publish_id": publish_id},
                    timeout=30,
                ),
                "status/fetch",
            )
        except PublishError as exc:
            logger.warning("TikTok status check failed: %s", exc)
            break
        status = st.get("status", status)
        if status == "FAILED":
            raise PublishError(f"TikTok publish failed: {st.get('fail_reason', 'unknown')}")
        if status == "PUBLISH_COMPLETE":
            break

    logger.info("TikTok post submitted (publish_id=%s, status=%s, privacy=%s).", publish_id, status, privacy)
    return PublishResult(
        mode="social_direct",
        attached_video=True,
        detail=f"TikTok publish_id={publish_id} status={status} ({privacy})",
    )


# ---------------------------------------------------------------------------
# Multi-platform orchestration
# ---------------------------------------------------------------------------


def _publish_to_targets(
    news: NewsItem,
    script: VideoScript,
    media: GeneratedMedia,
    config: AppConfig,
) -> PublishResult:
    """Publish to every target in `config.publish_targets`; succeed if at least one works."""
    handlers = {
        "facebook": lambda: _publish_via_facebook(news, script, media, config),
        "youtube": lambda: _publish_via_youtube(news, script, media, config),
        "tiktok": lambda: _publish_via_tiktok(news, script, media, config),
        "ayrshare": lambda: _publish_via_ayrshare(script, media, config),
    }
    successes: list[str] = []
    failures: list[str] = []

    for target in config.publish_targets:
        handler = handlers.get(target)
        if handler is None:
            failures.append(f"{target}: unsupported")
            continue
        try:
            res = handler()
            successes.append(f"{target}: {res.detail}")
        except Exception as exc:  # isolate each platform
            logger.exception("[publisher:%s] publish failed", target)
            failures.append(f"{target}: {str(exc)[:200]}")

    if config.discord_webhook_url and (successes or failures):
        lines = [f"📣 ผลการโพสต์: **{script.headline}**"]
        lines += [f"✅ {s}" for s in successes]
        lines += [f"❌ {f}" for f in failures]
        try:
            requests.post(
                config.discord_webhook_url,
                json={"content": "\n".join(lines)[:1900]},
                timeout=15,
            )
        except requests.RequestException:
            pass

    if not successes:
        raise PublishError("All publish targets failed: " + " | ".join(failures))

    return PublishResult(
        mode="social_direct",
        attached_video=True,
        detail="; ".join(successes) + (f" | failed: {'; '.join(failures)}" if failures else ""),
    )


def publish_or_request_approval(
    news: NewsItem,
    script: VideoScript,
    media: GeneratedMedia,
    config: AppConfig,
) -> PublishResult:
    """Deliver video for Discord approval or publish directly, then mark news as seen."""
    if not media.video_path.exists():
        raise PublishError(f"Rendered video file does not exist: {media.video_path}")

    if config.require_approval:
        result = _send_discord_approval(news, script, media, config)
    else:
        result = _publish_to_targets(news, script, media, config)

    # Mark item processed in seen_news.json only after successful delivery/publish
    mark_news_seen(
        seen_news_path=config.seen_news_path,
        item=news,
        max_seen_history=config.max_seen_history,
    )
    return result
