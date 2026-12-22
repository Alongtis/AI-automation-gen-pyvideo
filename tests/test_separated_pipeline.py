"""Unit tests for the separated 4-agent pipeline, dynamic storyboard validation,
pluggable Remotion/AI video registry, and Web UI `.env` helpers (zero network calls).
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.config import ConfigError, load_config
from src.fetcher import (
    _extract_google_news_article_id,
    _extract_images_from_soup,
    _extract_rss_images,
    _make_soup,
    _parse_gnews_batchexecute_url,
)
from src.main import build_dry_run_script
from src.scripter import (
    ALLOWLISTED_MOODS,
    ALLOWLISTED_SCENE_TYPES,
    ALLOWLISTED_THEMES,
    PRIMARY_THEMES,
    lint_display_text,
    pick_non_repeating_theme,
    validate_and_build_script,
)
from src.video_provider import VIDEO_PROVIDER_REGISTRY, render_video
from src.web_ui import parse_env_file, save_env_file


def _base_env() -> dict[str, str]:
    return {
        "NEWS_RSS_URL": "https://example.com/rss",
        "RUN_INTERVAL_MINUTES": "120",
        "MAX_NEWS_PER_RUN": "1",
        "MAX_SEEN_HISTORY": "500",
        "LLM_BASE_URL": "https://api.deepseek.com/v1",
        "LLM_API_KEY": "llm-key",
        "LLM_MODEL": "deepseek-chat",
        "TTS_PROVIDER": "openai_compatible",
        "TTS_BASE_URL": "https://tts.example.com/v1",
        "TTS_API_KEY": "tts-key",
        "TTS_MODEL": "tts-model",
        "TTS_VOICE": "thai-voice",
        "IMAGE_PROVIDER": "none",
        "VIDEO_PROVIDER": "remotion",
        "VIDEO_RESOLUTION": "1080x1920",
        "VIDEO_FPS": "30",
        "REQUIRE_APPROVAL": "true",
        "DISCORD_WEBHOOK_URL": "https://discord.com/api/webhooks/123/abc",
    }


class TestSeparatedConfig(unittest.TestCase):
    def test_valid_config_loads_and_parses_dimensions(self) -> None:
        cfg = load_config(environ=_base_env(), ensure_dirs=False, dry_run=False)
        self.assertEqual(cfg.video_provider, "remotion")
        self.assertEqual(cfg.video_dimensions, (1080, 1920))
        self.assertEqual(cfg.video_fps, 30)

    def test_tts_never_falls_back_to_llm_credentials(self) -> None:
        env = _base_env()
        env["TTS_API_KEY"] = ""
        with self.assertRaises(ConfigError) as ctx:
            load_config(environ=env, ensure_dirs=False, dry_run=False)
        self.assertIn("TTS_API_KEY", str(ctx.exception))

    def test_dry_run_skips_api_keys(self) -> None:
        cfg = load_config(environ={}, ensure_dirs=False, dry_run=True)
        self.assertEqual(cfg.video_provider, "remotion")
        self.assertEqual(cfg.video_dimensions, (1080, 1920))


class TestDynamicStoryboardValidation(unittest.TestCase):
    def test_consecutive_duplicate_and_invalid_scene_types_are_fixed(self) -> None:
        payload = {
            "theme": "unknown_theme",
            "badge": "NEWS",
            "headline": "ทดสอบหัวข้อข่าว AI",
            "scenes": [
                {"type": "hero_chips", "narration": "ฉากหนึ่ง", "data": {"headline": "หัวข้อ"}},
                {"type": "hero_chips", "narration": "ฉากสองซ้ำชนิด", "data": {}},
                {"type": "invalid_widget", "narration": "ฉากสามชนิดผิด", "data": {}},
                {"type": "quote_card", "narration": "ฉากสี่สรุป", "data": {"quote": "สรุปดีมาก"}},
            ],
            "outro": {"title": "ติดตามเลย", "cta": "กดซับ"},
        }
        script = validate_and_build_script(payload)
        self.assertIn(script.theme, ALLOWLISTED_THEMES)
        self.assertEqual(len(script.scenes), 4)
        for i, scene in enumerate(script.scenes):
            self.assertIn(scene.type, ALLOWLISTED_SCENE_TYPES)
            if i > 0:
                self.assertNotEqual(scene.type, script.scenes[i - 1].type)

    def test_dry_run_script_covers_all_six_scene_types(self) -> None:
        script = build_dry_run_script()
        types = [s.type for s in script.scenes]
        self.assertEqual(set(types), set(ALLOWLISTED_SCENE_TYPES))
        for i in range(1, len(types)):
            self.assertNotEqual(types[i], types[i - 1])

    def test_mascot_mood_and_show_mascot_validation(self) -> None:
        payload = {
            "theme": "editorial_navy_red",
            "badge": "NEWS",
            "headline": "ทดสอบมาสคอตเห็ดนักข่าว",
            "scenes": [
                {
                    "type": "hero_chips",
                    "narration": "เปิดตัวข่าวใหญ่",
                    "mood": "normal",
                    "beat_mood": "excited",
                    "emphasis": "เร็วขึ้น 17 เท่า",
                    "show_mascot": True,
                    "data": {},
                },
                {
                    "type": "stat_bars",
                    "narration": "ดูกราฟสถิติเต็มจอ",
                    "mood": "surprised",
                    "beat_mood": "invalid_beat",
                    "show_mascot": True,
                    "data": {},
                },
                {"type": "vs_compare", "narration": "เปรียบเทียบตาราง", "mood": "invalid_mood", "data": {}},
                {"type": "quote_card", "narration": "สรุปทิ้งท้าย", "mood": "surprised", "data": {"quote": "สุดยอด"}},
            ],
            "outro": {"title": "ติดตามเลย", "cta": "กดซับ"},
        }
        script = validate_and_build_script(payload)
        for scene in script.scenes:
            self.assertIn(scene.mood, ALLOWLISTED_MOODS)
        self.assertEqual(script.scenes[0].mood, "normal")
        self.assertEqual(script.scenes[0].beat_mood, "excited")
        self.assertEqual(script.scenes[0].emphasis, "เร็วขึ้น 17 เท่า")
        self.assertTrue(script.scenes[0].show_mascot)
        # Fullscreen chart/comparison scenes always hide mascot
        self.assertFalse(script.scenes[1].show_mascot)
        self.assertEqual(script.scenes[1].beat_mood, "")
        self.assertFalse(script.scenes[2].show_mascot)
        self.assertEqual(script.scenes[2].mood, "normal")
        self.assertEqual(script.scenes[3].mood, "surprised")
        self.assertTrue(script.scenes[3].show_mascot)

    def test_lint_display_text_and_stat_bar_percent_sync(self) -> None:
        self.assertEqual(lint_display_text("ระบบธนาคารlevels มีประกาศ urzgent"), "ระบบธนาคาร มีประกาศ urgent")

        payload = {
            "theme_id": "editorial_light",
            "badge": "ข่าวธนาคารlevels",
            "headline": "อัปเดต urzgent ของระบบการเงิน",
            "scenes": [
                {
                    "type": "stat_bars",
                    "narration": "ตัวเลขสำคัญเก้าสิบเปอร์เซ็นต์",
                    "data": {
                        "title": "สถิติธนาคารlevels",
                        "stats": [{"label": "ความเร็ว", "value": "90%", "percent": 35}],
                    },
                },
                {"type": "quote_card", "narration": "สรุปประเด็น", "data": {"quote": "สรุป"}},
                {"type": "checklist", "narration": "เช็กลิสต์", "data": {"items": [{"title": "ข้อ 1"}]}},
                {"type": "hero_chips", "narration": "ปิดท้าย", "data": {"headline": "หัวข้อ"}},
            ],
            "outro": {"title": "ติดตามเลย", "cta": "กดซับ"},
        }
        script = validate_and_build_script(payload)
        self.assertEqual(script.theme, "editorial_light")
        self.assertEqual(script.badge, "ข่าวธนาคาร")
        self.assertNotIn("urzgent", script.headline)
        self.assertEqual(script.scenes[0].data["stats"][0]["percent"], 90)

    def test_pick_non_repeating_theme_rotates_away_from_previous_clip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "last_theme.json"
            first = pick_non_repeating_theme("emerald_fintech", last_theme_path=state_path)
            self.assertEqual(first, "emerald_fintech")
            second = pick_non_repeating_theme("emerald_fintech", last_theme_path=state_path)
            self.assertIn(second, PRIMARY_THEMES)
            self.assertNotEqual(second, first)


class TestPluggableVideoAdapter(unittest.TestCase):
    def test_future_ai_video_provider_raises_helpful_not_implemented(self) -> None:
        env = _base_env()
        env["VIDEO_PROVIDER"] = "kling"
        cfg = load_config(environ=env, ensure_dirs=False, dry_run=True)
        self.assertIn("remotion", VIDEO_PROVIDER_REGISTRY)
        self.assertIn("kling", VIDEO_PROVIDER_REGISTRY)
        with self.assertRaises(NotImplementedError) as ctx:
            render_video(
                props={},
                output_path=Path("out.mp4"),
                work_dir=Path("."),
                config=cfg,
                job_id="test",
            )
        self.assertIn("VIDEO_PROVIDER=kling", str(ctx.exception))


class TestWebUIEnvHelpers(unittest.TestCase):
    def test_save_and_parse_env_roundtrip_with_multiline_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            save_env_file(
                {
                    "LLM_MODEL": "deepseek-chat",
                    "LLM_USER_PROMPT_TEMPLATE": "Line 1\nLine 2: {news_content}",
                    "TTS_PROVIDER": "openai_compatible",
                },
                target_path=env_path,
            )
            parsed = parse_env_file(env_path)
            self.assertEqual(parsed["LLM_MODEL"], "deepseek-chat")
            self.assertEqual(parsed["LLM_USER_PROMPT_TEMPLATE"], "Line 1\nLine 2: {news_content}")
            self.assertEqual(parsed["TTS_PROVIDER"], "openai_compatible")


class TestNewsImageExtraction(unittest.TestCase):
    def test_extracts_og_and_article_images_filtering_icons(self) -> None:
        html = """
        <html>
          <head>
            <meta property="og:image" content="https://cdn.example.com/news/hero.jpg" />
          </head>
          <body>
            <article>
              <img src="/images/favicon.ico" width="16" height="16" />
              <img src="/images/photo-1.png" width="800" height="500" />
              <img data-src="https://cdn.example.com/news/photo-2.webp" />
            </article>
          </body>
        </html>
        """
        soup = _make_soup(html)
        urls = _extract_images_from_soup(soup, "https://news.example.com/post/1")
        self.assertEqual(
            urls,
            [
                "https://cdn.example.com/news/hero.jpg",
                "https://news.example.com/images/photo-1.png",
                "https://cdn.example.com/news/photo-2.webp",
            ],
        )

    def test_extracts_rss_media_and_summary_images(self) -> None:
        entry = {
            "media_content": [{"url": "https://cdn.example.com/rss/cover.jpg"}],
            "enclosures": [{"href": "https://cdn.example.com/rss/audio.mp3", "type": "audio/mpeg"}],
        }
        summary = '<p>News</p><img src="https://cdn.example.com/rss/inline.png" />'
        urls = _extract_rss_images(entry, summary)
        self.assertEqual(
            urls,
            [
                "https://cdn.example.com/rss/cover.jpg",
                "https://cdn.example.com/rss/inline.png",
            ],
        )

    def test_parses_google_news_article_id_and_batchexecute_response(self) -> None:
        gnews_url = "https://news.google.com/rss/articles/CBMiTestToken123?oc=5"
        self.assertEqual(_extract_google_news_article_id(gnews_url), "CBMiTestToken123")
        self.assertEqual(_extract_google_news_article_id("https://thairath.co.th/news/1"), "")

        sample_body = (
            ")]}'\n\n"
            '[["wrb.fr","Fbv4je","[\\"garturlres\\",\\"https://www.thairath.co.th/news/tech/12345\\"]",null,null,null,"generic"]]\n'
        )
        self.assertEqual(
            _parse_gnews_batchexecute_url(sample_body),
            "https://www.thairath.co.th/news/tech/12345",
        )


if __name__ == "__main__":
    unittest.main()
