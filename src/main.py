"""Pipeline orchestrator and interval scheduler with graceful shutdown.

Entrypoints:
- `python -m src.main` (interval scheduler)
- `python -m src.main --once` (single live pipeline cycle)
- `python -m src.main --dry-run` (mock Remotion render testing all 6 scene types without API calls)
"""

from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import threading
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

from src.config import AppConfig, ConfigError, load_config, setup_logging
from src.media_gen import (
    PENDING_PREVIEW_FILENAME,
    build_preview_stills,
    generate_media,
    prepare_media_job,
    render_prepared_media,
)
from src.scripter import (
    OutroCard,
    StoryboardScene,
    VideoScript,
    format_thai_date,
    generate_script,
)

if TYPE_CHECKING:
    from src.fetcher import NewsItem

logger = logging.getLogger("main")


def build_dry_run_script() -> VideoScript:
    """Create a rich Thai tech news storyboard exercising ALL 6 Remotion scene types."""
    scenes = (
        StoryboardScene(
            type="hero_chips",
            narration="วงการเอไอสั่นสะเทือนอีกครั้ง เมื่อโมเดลรุ่นใหม่เปิดตัวพร้อมความเร็วที่เหนือกว่าเดิมหลายเท่า",
            mood="normal",
            beat_mood="excited",
            emphasis="เร็วขึ้น 17 เท่า",
            show_mascot=True,
            data={
                "badge": "ข่าวใหญ่แห่งวงการ AI",
                "headline": "เปิดตัวโมเดล AI รุ่นใหม่ เร็วขึ้น 17 เท่า ใช้งานได้จริงวันนี้",
                "subtitle": "สรุปครบในคลิปเดียว ทั้งความสามารถ จุดเด่น และสิ่งที่ต้องรู้",
                "chips": ["คืออะไร", "ทำงานยังไง", "ใครใช้ได้", "ต้องระวังอะไร"],
            },
        ),
        StoryboardScene(
            type="numbered_list",
            narration="มาดูสี่จุดเด่นสำคัญ หนึ่ง เข้าใจภาษาไทยเป็นธรรมชาติ สอง รองรับงานโค้ดและวิดีโอ สาม ต้นทุนลดลง และสี่ เชื่อมต่อเครื่องมือได้ทันทีครับ",
            mood="normal",
            beat_mood="surprised",
            emphasis="4 จุดเด่นเปลี่ยนเกม",
            show_mascot=True,
            data={
                "title": "4 จุดเด่นที่เปลี่ยนเกมการทำงาน",
                "items": [
                    {"number": "01", "title": "เข้าใจภาษาไทยเป็นธรรมชาติ", "desc": "ตอบคำถามและสรุปเอกสารยาวได้แม่นยำกว่าเดิม"},
                    {"number": "02", "title": "รองรับงานโค้ดและวิดีโอ", "desc": "ช่วยเขียนโปรแกรมและวางโครงสร้างงานอัตโนมัติ"},
                    {"number": "03", "title": "ต้นทุนการใช้งานลดลง", "desc": "ประหยัดค่าเอพีไอสำหรับทีมเล็กและสตาร์ทอัป"},
                    {"number": "04", "title": "เชื่อมต่อเครื่องมือได้ทันที", "desc": "ทำงานร่วมกับเวิร์กโฟลว์เดิมได้แบบไร้รอยต่อ"},
                ],
            },
        ),
        StoryboardScene(
            type="vs_compare",
            narration="เทียบให้เห็นชัดๆ ระหว่างการทำงานแบบเดิมกับแบบใหม่ที่ใช้เอไอช่วยวางแผน",
            mood="normal",
            show_mascot=False,
            data={
                "title": "เทียบชัดๆ แบบเดิม vs แบบใหม่",
                "left_label": "แบบเดิม",
                "left_points": [
                    "ต้องตัดต่อและจัดเลย์เอาต์เองทุกคลิป",
                    "ใช้เวลาหลายชั่วโมงต่อหนึ่งข่าว",
                    "หน้าตาซ้ำเดิม ปรับธีมยาก",
                ],
                "right_label": "แบบใหม่",
                "right_points": [
                    "เอไอวางสตอรีบอร์ดและเลือกฉากอัตโนมัติ",
                    "เรนเดอร์วิดีโอโมชันกราฟิกเสร็จในไม่กี่นาที",
                    "เปลี่ยนธีมและเลย์เอาต์ได้หลากหลายไม่ซ้ำซาก",
                ],
            },
        ),
        StoryboardScene(
            type="stat_bars",
            narration="ดูตัวเลขทดสอบจริง ความเร็วประมวลผลพุ่งขึ้นสิบเจ็ดเท่า และประหยัดเวลาผลิตคอนเทนต์ได้สูงสุดเก้าสิบเปอร์เซ็นต์",
            mood="surprised",
            show_mascot=False,
            data={
                "title": "ตัวเลขทดสอบประสิทธิภาพจริง",
                "stats": [
                    {"label": "ความเร็วประมวลผล", "value": "17x", "percent": 92, "note": "เทียบกับระบบรุ่นก่อนหน้า"},
                    {"label": "ลดเวลาผลิตคอนเทนต์", "value": "90%", "percent": 90, "note": "จากหลายชั่วโมงเหลือไม่กี่นาที"},
                    {"label": "ความแม่นยำภาษาไทย", "value": "96%", "percent": 96, "note": "ทดสอบกับชุดข้อมูลข่าวเทคโนโลยี"},
                ],
            },
        ),
        StoryboardScene(
            type="checklist",
            narration="ใครที่ควรเริ่มลองใช้งานตั้งแต่วันนี้ ลองเช็กตามรายการนี้เลยครับ",
            mood="normal",
            show_mascot=True,
            data={
                "title": "ใครควรเริ่มใช้งานทันที",
                "items": [
                    {"title": "ครีเอเตอร์และเพจข่าว", "desc": "ผลิตคลิปสั้นแนวตั้งลง Reels, Shorts และ TikTok ได้ทุกวัน"},
                    {"title": "ทีมการตลาดและธุรกิจ", "desc": "สรุปข้อมูลสินค้าและเทรนด์ตลาดเป็นวิดีโอเข้าใจง่าย"},
                    {"title": "นักพัฒนาและสายเทค", "desc": "ปรับแต่งคอมโพเนนต์และเชื่อมต่อ API ได้อิสระ"},
                ],
            },
        ),
        StoryboardScene(
            type="quote_card",
            narration="เทคโนโลยีไม่ได้มาแทนที่คนทำงาน แต่คนที่ใช้เทคโนโลยีเป็นจะก้าวไปได้เร็วกว่าเสมอ",
            mood="excited",
            show_mascot=True,
            data={
                "tag": "KEY TAKEAWAY",
                "quote": "AI ไม่ได้มาแทนที่คนทำงาน แต่คนที่ใช้ AI เป็นจะสร้างผลงานได้เร็วและโดดเด่นกว่าเดิมหลายเท่า",
                "author": "ALONG TECH NEWS",
            },
        ),
    )

    return VideoScript(
        theme="emerald_fintech",
        badge="ข่าวใหญ่แห่งวงการ AI",
        headline="เปิดตัวโมเดล AI รุ่นใหม่ เร็วขึ้น 17 เท่า",
        date_label=format_thai_date(),
        scenes=scenes,
        outro=OutroCard(
            title="อัปเดตข่าว AI และเทคโนโลยีทุกวัน",
            cta="กดติดตามไว้ จะได้ไม่พลาดเทรนด์สำคัญ",
        ),
        voiceover_script=" ".join(s.narration for s in scenes),
        social_caption="อัปเดตข่าวเทคโนโลยี AI ล่าสุด (โหมดทดสอบ Dry Run — Remotion Dynamic Pipeline)",
        hashtags=("#AI", "#TechNews", "#ข่าวไอที", "#Remotion"),
    )


def _pending_preview_path(config: AppConfig) -> Path:
    return config.output_dir / PENDING_PREVIEW_FILENAME


def _save_pending_preview(
    config: AppConfig,
    manifest: dict[str, Any],
    script: VideoScript,
    news: Optional[NewsItem] = None,
) -> Path:
    payload: dict[str, Any] = {
        "status": "awaiting_confirm",
        "manifest": manifest,
        "script": {
            "theme": script.theme,
            "badge": script.badge,
            "headline": script.headline,
            "date_label": script.date_label,
            "voiceover_script": script.voiceover_script,
            "social_caption": script.social_caption,
            "hashtags": list(script.hashtags),
            "outro": asdict(script.outro),
            "scenes": [asdict(s) for s in script.scenes],
        },
        "news": {
            "item_id": news.item_id,
            "title": news.title,
            "link": news.link,
            "published": news.published,
            "summary": news.summary,
            "content": news.content,
            "used_full_text": news.used_full_text,
            "image_urls": list(news.image_urls),
        }
        if news is not None
        else None,
    }
    target = _pending_preview_path(config)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def run_dry_run(config: AppConfig, force_preview: bool = False) -> int:
    """Execute a local Remotion render (or pre-render preview) using the built-in 6-scene mock storyboard."""
    logger.info("=== Starting news-python-video-bot DRY-RUN (zero external API calls) ===")
    mock_script = build_dry_run_script()
    try:
        if force_preview or config.require_render_preview:
            logger.info("Pre-render editor preview enabled — generating scene previews before MP4 render...")
            manifest = prepare_media_job(
                script=mock_script,
                config=config,
                timestamp="dryrun_test",
                dry_run=True,
            )
            build_preview_stills(manifest, config)
            pending_path = _save_pending_preview(config, manifest, mock_script, news=None)
            logger.info(
                "=== AWAITING_RENDER_CONFIRMATION | preview=%s | clips=%d ===",
                pending_path,
                len(manifest.get("clips") or []),
            )
            return 0

        media = generate_media(
            script=mock_script,
            config=config,
            timestamp="dryrun_test",
            dry_run=True,
        )
    except Exception:
        logger.exception("[Stage: dry-run] Mock Remotion pipeline failed.")
        return 1

    logger.info(
        "=== DRY-RUN succeeded | renderer=%s | duration=%.2fs | video=%s ===",
        media.renderer_used,
        media.duration_sec,
        media.video_path,
    )
    return 0


def run_confirm_preview(config: AppConfig) -> int:
    """Render the pending preview job (with any user edits) and publish if it was a live run."""
    pending_path = _pending_preview_path(config)
    if not pending_path.exists():
        logger.error("No pending preview found at %s", pending_path)
        return 1

    try:
        payload = json.loads(pending_path.read_text(encoding="utf-8"))
        manifest = payload["manifest"]
    except Exception:
        logger.exception("Failed to read pending preview manifest.")
        return 1

    is_dry_run = bool(manifest.get("dry_run", False))
    logger.info(
        "=== Confirming & rendering preview job %s (dry_run=%s) ===",
        manifest.get("timestamp"),
        is_dry_run,
    )
    try:
        media = render_prepared_media(manifest, config, cleanup_job_dir=True)
    except Exception:
        logger.exception("[Stage: confirm-preview] Remotion render failed.")
        return 1

    pending_path.unlink(missing_ok=True)

    if is_dry_run:
        logger.info(
            "=== DRY-RUN render confirmed | renderer=%s | duration=%.2fs | video=%s ===",
            media.renderer_used,
            media.duration_sec,
            media.video_path,
        )
        return 0

    news_dict = payload.get("news")
    script_dict = payload.get("script")
    if news_dict and script_dict:
        from src.fetcher import NewsItem
        from src.publisher import publish_or_request_approval

        news = NewsItem(
            item_id=str(news_dict.get("item_id") or news_dict.get("link") or ""),
            title=str(news_dict.get("title", "")),
            link=str(news_dict.get("link", "")),
            published=str(news_dict.get("published", "")),
            summary=str(news_dict.get("summary", "")),
            content=str(news_dict.get("content", "")),
            used_full_text=bool(news_dict.get("used_full_text", False)),
            image_urls=tuple(news_dict.get("image_urls") or ()),
        )
        scenes = tuple(StoryboardScene(**s) for s in script_dict.get("scenes", []))
        outro_d = script_dict.get("outro") or {}
        script = VideoScript(
            theme=str(manifest.get("props", {}).get("theme") or script_dict.get("theme", "emerald_fintech")),
            badge=str(manifest.get("props", {}).get("badge") or script_dict.get("badge", "")),
            headline=str(manifest.get("props", {}).get("headline") or script_dict.get("headline", "")),
            date_label=str(script_dict.get("date_label", "")),
            scenes=scenes,
            outro=OutroCard(
                title=str(outro_d.get("title", "")),
                cta=str(outro_d.get("cta", "")),
            ),
            voiceover_script=str(script_dict.get("voiceover_script", "")),
            social_caption=str(script_dict.get("social_caption", "")),
            hashtags=tuple(script_dict.get("hashtags") or ()),
        )
        try:
            result = publish_or_request_approval(news, script, media, config)
            logger.info(
                "Completed confirmed pipeline for %r -> mode=%s (%s)",
                news.title,
                result.mode,
                result.detail,
            )
        except Exception:
            logger.exception("[Stage: publisher] Failed to deliver/publish confirmed video.")
            return 1

    return 0


def process_single_news(
    news: NewsItem,
    config: AppConfig,
    force_preview: bool = False,
) -> bool:
    """Execute Script -> Media -> Publish stages for one `NewsItem`."""
    from src.publisher import publish_or_request_approval

    logger.info("Starting pipeline for news item: %s (%s)", news.title, news.link)

    try:
        script = generate_script(news, config)
    except Exception:
        logger.exception(
            "[Stage: scripter] Failed to generate storyboard for %r; skipping item.",
            news.title,
        )
        return False

    if force_preview or config.require_render_preview:
        try:
            logger.info("Pre-render editor preview enabled — preparing scene previews before render...")
            manifest = prepare_media_job(
                script=script,
                config=config,
                dry_run=False,
                news_image_urls=news.image_urls,
            )
            build_preview_stills(manifest, config)
            pending_path = _save_pending_preview(config, manifest, script, news=news)
            logger.info(
                "=== AWAITING_RENDER_CONFIRMATION | title=%r | preview=%s ===",
                news.title,
                pending_path,
            )
            return True
        except Exception:
            logger.exception(
                "[Stage: preview] Failed to prepare preview for %r; skipping item.",
                news.title,
            )
            return False

    try:
        media = generate_media(script, config, news_image_urls=news.image_urls)
    except Exception:
        logger.exception(
            "[Stage: media_gen] Failed to generate media for %r; skipping item.",
            news.title,
        )
        return False

    try:
        result = publish_or_request_approval(news, script, media, config)
    except Exception:
        logger.exception(
            "[Stage: publisher] Failed to deliver/publish %r; skipping item.",
            news.title,
        )
        return False

    logger.info(
        "Completed pipeline for %r -> mode=%s (%s)",
        news.title,
        result.mode,
        result.detail,
    )
    return True


def run_pipeline_cycle(
    config: AppConfig,
    stop_event: Optional[threading.Event] = None,
) -> tuple[int, int]:
    """Run one complete ingestion-to-publish cycle."""
    from src.fetcher import fetch_unseen_news

    logger.info("=== Starting news-python-video-bot pipeline cycle ===")

    try:
        news_items = fetch_unseen_news(config)
    except Exception:
        logger.exception(
            "[Stage: fetcher] Failed to fetch RSS feed; will retry on next cycle."
        )
        return (0, 1)

    if not news_items:
        logger.info("=== Cycle finished (0 new items) ===")
        return (0, 0)

    succeeded = 0
    failed = 0
    for idx, item in enumerate(news_items, start=1):
        if stop_event and stop_event.is_set():
            logger.info("Shutdown signal received; stopping remaining items in cycle.")
            break

        logger.info("Processing item %d/%d: %s", idx, len(news_items), item.title)
        if process_single_news(item, config):
            succeeded += 1
            if config.require_render_preview and _pending_preview_path(config).exists():
                logger.info("Stopping cycle to wait for Web UI render preview confirmation.")
                break
        else:
            failed += 1

    logger.info(
        "=== Cycle finished (succeeded=%d, failed=%d) ===",
        succeeded,
        failed,
    )
    return (succeeded, failed)


def _install_signal_handlers(stop_event: threading.Event) -> None:
    def _handle_shutdown(signum: int, _frame: object) -> None:
        try:
            sig_name = signal.Signals(signum).name
        except ValueError:
            sig_name = str(signum)
        logger.info("Received signal %s; initiating graceful shutdown...", sig_name)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_shutdown)


def run_scheduler(
    config: AppConfig,
    run_once: bool = False,
    stop_event: Optional[threading.Event] = None,
) -> None:
    """Run the pipeline immediately and repeat every `config.run_interval_minutes`."""
    shutdown_event = stop_event or threading.Event()
    if stop_event is None:
        _install_signal_handlers(shutdown_event)

    interval_seconds = config.run_interval_minutes * 60
    logger.info(
        "news-python-video-bot started | interval=%dm | max_news=%d | llm=%s | tts=%s | image=%s | video=%s | approval=%s",
        config.run_interval_minutes,
        config.max_news_per_run,
        config.llm_model,
        config.tts_provider,
        config.image_provider,
        config.video_provider,
        config.require_approval,
    )

    while not shutdown_event.is_set():
        run_pipeline_cycle(config, stop_event=shutdown_event)

        if run_once or shutdown_event.is_set():
            break

        logger.info(
            "Sleeping for %d minute(s) before next cycle...",
            config.run_interval_minutes,
        )
        shutdown_event.wait(timeout=interval_seconds)

    logger.info("news-python-video-bot shut down cleanly.")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Automated News-to-Social Video Pipeline (news-python-video-bot)"
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single pipeline cycle and exit instead of looping on a schedule.",
    )
    parser.add_argument(
        "--dry-run",
        "--mock",
        dest="dry_run",
        action="store_true",
        help="Render a 6-scene mock Remotion video with zero external API calls.",
    )
    parser.add_argument(
        "--prepare-only",
        dest="prepare_only",
        action="store_true",
        help="Stop after generating scene preview stills and wait for UI confirmation.",
    )
    parser.add_argument(
        "--confirm-preview",
        dest="confirm_preview",
        action="store_true",
        help="Render and finish the pending preview job saved in output/pending_preview.json.",
    )
    args = parser.parse_args(argv)

    setup_logging("INFO")
    confirm_dry_run = args.dry_run
    if args.confirm_preview:
        # Peek pending_preview.json so dry-run confirmations don't require live API keys
        try:
            default_out = Path("/app/output") if Path("/.dockerenv").exists() else (Path(__file__).resolve().parent.parent / "output")
            p_file = default_out / PENDING_PREVIEW_FILENAME
            if p_file.exists():
                p_data = json.loads(p_file.read_text(encoding="utf-8"))
                confirm_dry_run = bool(p_data.get("manifest", {}).get("dry_run", False))
        except Exception:
            pass

    try:
        config = load_config(dry_run=confirm_dry_run)
    except ConfigError as exc:
        logger.error("Startup aborted due to invalid configuration:\n%s", exc)
        return 1

    setup_logging(config.log_level)
    if args.confirm_preview:
        return run_confirm_preview(config)

    if args.dry_run:
        return run_dry_run(config, force_preview=args.prepare_only)

    run_scheduler(config, run_once=args.once)
    return 0


if __name__ == "__main__":
    sys.exit(main())
