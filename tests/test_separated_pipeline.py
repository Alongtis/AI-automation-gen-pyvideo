"""Unit tests for the separated 4-agent pipeline, dynamic storyboard validation,
pluggable Remotion/AI video registry, and Web UI `.env` helpers (zero network calls).
"""

from __future__ import annotations

import io
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

from src.config import ConfigError, load_config
from src.fetcher import (
    NewsItem,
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
    ScriptGenerationError,
    _build_prompts,
    has_markdown_or_emoji,
    lint_display_text,
    pick_non_repeating_theme,
    validate_and_build_script,
    validate_storyboard_rules,
)
from src.tts import (
    AUDIO_POLISH_FILTER,
    DEEPSEEK_TTS_ALLOWED_FIELDS,
    _build_deepseek_payload,
    _post_stream_bytes_with_retry,
    concat_and_polish_scene_audios,
    polish_audio_file,
    probe_audio_duration,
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


def _make_test_wav_bytes(duration_sec: float = 0.4, sample_rate: int = 22050) -> bytes:
    buf = io.BytesIO()
    num_samples = int(sample_rate * duration_sec)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * num_samples, *([800] * num_samples)))
    return buf.getvalue()


class TestTTSInstructionsAndValidators(unittest.TestCase):
    def test_build_prompts_uses_llm_system_prompt_without_mixing_tts_instructions(self) -> None:
        env = _base_env()
        env["LLM_SYSTEM_PROMPT"] = "คุณคือผู้ประกาศข่าวเทคโนโลยีมืออาชีพ สร้าง JSON บทข่าวสั้น"
        env["TTS_INSTRUCTIONS"] = "TTS_ONLY_INSTRUCTION_DO_NOT_INJECT_INTO_LLM"
        cfg = load_config(environ=env, ensure_dirs=False, dry_run=False)
        news = NewsItem(
            item_id="news-1",
            title="AI รุ่นใหม่เปิดตัว",
            link="https://example.com/news/1",
            published="2026-12-22",
            summary="สรุปข่าว",
            content="เนื้อหาข่าวแบบเต็ม",
            used_full_text=True,
        )
        system_prompt, _ = _build_prompts(news, cfg)
        self.assertIn("คุณคือผู้ประกาศข่าวเทคโนโลยีมืออาชีพ สร้าง JSON บทข่าวสั้น", system_prompt)
        self.assertNotIn("TTS_ONLY_INSTRUCTION_DO_NOT_INJECT_INTO_LLM", system_prompt)

    def test_validator_catches_markdown_emoji_chart_mismatch_and_mascot(self) -> None:
        bad_payload = {
            "theme_id": "emerald_fintech",
            "badge": "AI",
            "headline": "ทดสอบตัวตรวจบทข่าว",
            "scenes": [
                {
                    "type": "hero_chips",
                    "spoken_text": "ข่าวด่วน **แรงมาก** 🚀",
                    "data": {"headline": "ข่าวด่วน"},
                },
                {
                    "type": "stat_bars",
                    "spoken_text": "ความเร็วเพิ่มขึ้น 85 เปอร์เซ็นต์",
                    "show_mascot": True,
                    "chart_values": [99],
                    "data": {
                        "title": "กราฟความเร็ว 85%",
                        "stats": [{"label": "ความเร็ว", "value": "85%", "percent": 40}],
                    },
                },
            ],
            "outro": {"title": "จบข่าว", "cta": "กดติดตาม"},
        }
        violations = validate_storyboard_rules(bad_payload)
        self.assertGreaterEqual(len(violations), 4)
        self.assertTrue(any("markdown" in v.lower() or "emoji" in v.lower() for v in violations))
        self.assertTrue(any("chart_values" in v for v in violations))
        self.assertTrue(any("percent" in v for v in violations))
        self.assertTrue(any("show_mascot" in v for v in violations))

        with self.assertRaises(ScriptGenerationError):
            validate_and_build_script(bad_payload, strict=True)

        # Non-strict mode auto-fixes all issues cleanly
        fixed = validate_and_build_script(bad_payload, strict=False)
        self.assertFalse(has_markdown_or_emoji(fixed.scenes[0].spoken_text))
        self.assertFalse(fixed.scenes[1].show_mascot)
        self.assertEqual(fixed.scenes[1].data["stats"][0]["percent"], 85)

    def test_validator_passes_clean_payload_with_matching_chart_values(self) -> None:
        good_payload = {
            "theme_id": "cobalt_minimal",
            "badge": "TECH",
            "headline": "สถิติการใช้งานเอไอปีนี้",
            "scenes": [
                {
                    "type": "hero_chips",
                    "spoken_text": "วันนี้พามาดูตัวเลขการใช้งานเอไอที่โตขึ้นอย่างรวดเร็ว",
                    "show_mascot": True,
                    "data": {"headline": "สถิติเอไอ"},
                },
                {
                    "type": "stat_bars",
                    "spoken_text": "องค์กรกว่า 75 เปอร์เซ็นต์เริ่มใช้งานจริงแล้ว",
                    "show_mascot": False,
                    "chart_values": [75],
                    "data": {
                        "title": "อัตราการใช้งาน 75%",
                        "stats": [{"label": "องค์กรที่ใช้จริง", "value": "75%", "percent": 75}],
                    },
                },
                {
                    "type": "vs_compare",
                    "spoken_text": "เทียบแบบเก่ากับแบบใหม่ชัดเจน",
                    "show_mascot": False,
                    "data": {},
                },
                {
                    "type": "quote_card",
                    "spoken_text": "สรุปคือต้องปรับตัวให้ทันเทคโนโลยีครับ",
                    "show_mascot": True,
                    "data": {"quote": "ปรับตัวให้ทัน"},
                },
            ],
            "outro": {"title": "ติดตามเลย", "cta": "กดซับ"},
        }
        self.assertEqual(validate_storyboard_rules(good_payload), [])
        script = validate_and_build_script(good_payload, strict=True)
        self.assertFalse(script.scenes[1].show_mascot)
        self.assertFalse(script.scenes[2].show_mascot)


class TestDeepSeekTTSAndAudioPolish(unittest.TestCase):
    def test_deepseek_payload_contains_only_supported_fields(self) -> None:
        env = _base_env()
        env["TTS_PROVIDER"] = "deepseek"
        env["TTS_BASE_URL"] = "https://tts.deepseek.example"
        env["TTS_VOICE"] = "stella"
        env["TTS_INSTRUCTIONS"] = "do not send this to deepseek tts"
        env["TTS_SPEED"] = "1.25"
        cfg = load_config(environ=env, ensure_dirs=False, dry_run=False)

        payload = _build_deepseek_payload("สวัสดีครับ", cfg)
        self.assertEqual(set(payload.keys()), set(DEEPSEEK_TTS_ALLOWED_FIELDS))
        self.assertEqual(payload["text"], "สวัสดีครับ")
        self.assertEqual(payload["voice_id"], "stella")
        self.assertEqual(payload["format"], "wav")
        self.assertTrue(payload["filter_markdown"])

    def test_deepseek_stream_retries_on_mid_stream_cut_and_truncated_wav(self) -> None:
        valid_wav = _make_test_wav_bytes(duration_sec=0.35)
        truncated_wav = valid_wav[:80]  # Valid RIFF header, but truncated mid-stream

        resp_cut = MagicMock()
        resp_cut.status_code = 200
        resp_cut.headers = {}

        def _raise_cut(*_a: object, **_k: object):
            yield valid_wav[:32]
            raise requests.exceptions.ChunkedEncodingError("stream broken mid-way")

        resp_cut.iter_content.side_effect = _raise_cut

        resp_trunc = MagicMock()
        resp_trunc.status_code = 200
        resp_trunc.headers = {"Content-Length": str(len(valid_wav))}
        resp_trunc.iter_content.return_value = [truncated_wav]

        resp_ok = MagicMock()
        resp_ok.status_code = 200
        resp_ok.headers = {"Content-Length": str(len(valid_wav))}
        resp_ok.iter_content.return_value = [valid_wav[:1024], valid_wav[1024:]]

        with patch("src.tts.requests.post", side_effect=[resp_cut, resp_trunc, resp_ok]) as mock_post, patch(
            "src.tts.time.sleep"
        ):
            data = _post_stream_bytes_with_retry(
                "https://tts.deepseek.example/tools/tts",
                headers={"Authorization": "Bearer test"},
                json_payload={"text": "test", "voice_id": "stella", "format": "wav", "filter_markdown": True},
                timeout=15,
                provider_label="deepseek",
                expect_wav=True,
            )

        self.assertEqual(mock_post.call_count, 3)
        self.assertEqual(data, valid_wav)

    def test_deepseek_streaming_wav_with_ffffffff_sentinel_is_accepted_and_patched(self) -> None:
        valid_wav = _make_test_wav_bytes(duration_sec=0.4)
        streaming_buf = bytearray(valid_wav)
        # Simulate DeepSeek streaming WAV header (0xFFFFFFFF in RIFF & data chunk sizes)
        struct.pack_into("<I", streaming_buf, 4, 0xFFFFFFFF)
        data_idx = streaming_buf.index(b"data")
        struct.pack_into("<I", streaming_buf, data_idx + 4, 0xFFFFFFFF)
        streaming_wav = bytes(streaming_buf)

        resp_stream = MagicMock()
        resp_stream.status_code = 200
        resp_stream.headers = {}
        resp_stream.iter_content.return_value = [streaming_wav[:2048], streaming_wav[2048:]]

        with patch("src.tts.requests.post", return_value=resp_stream):
            normalized = _post_stream_bytes_with_retry(
                "https://tts.deepseek.example/tools/tts",
                headers={"Authorization": "Bearer test"},
                json_payload={"text": "test", "voice_id": "stella", "format": "wav", "filter_markdown": True},
                timeout=15,
                provider_label="deepseek",
                expect_wav=True,
            )

        self.assertEqual(len(normalized), len(valid_wav))
        with wave.open(io.BytesIO(normalized), "rb") as wf:
            self.assertGreater(wf.getnframes(), 0)
            self.assertEqual(wf.getframerate(), 22050)

    def test_concat_silence_gap_polish_and_real_duration_measurement(self) -> None:
        self.assertIn("acompressor=", AUDIO_POLISH_FILTER)
        self.assertIn("equalizer=", AUDIO_POLISH_FILTER)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            s1 = tmp_dir / "scene_1.wav"
            s2 = tmp_dir / "scene_2.wav"
            s1.write_bytes(_make_test_wav_bytes(duration_sec=0.5))
            s2.write_bytes(_make_test_wav_bytes(duration_sec=0.5))

            polished_s1 = polish_audio_file(s1, tmp_dir / "scene_1_polished.mp3", audio_format="mp3")
            self.assertTrue(polished_s1.exists())
            self.assertGreater(polished_s1.stat().st_size, 0)

            combined_out = tmp_dir / "combined.mp3"
            out_path, duration_sec = concat_and_polish_scene_audios(
                [s1, s2],
                combined_out,
                silence_gap_sec=0.25,
                audio_format="mp3",
            )
            self.assertEqual(out_path, combined_out)
            self.assertTrue(combined_out.exists())
            # 0.5s + 0.25s silence + 0.5s = ~1.25s (allow MP3 framing tolerance)
            self.assertGreaterEqual(duration_sec, 1.15)
            self.assertLessEqual(duration_sec, 1.50)
            self.assertAlmostEqual(duration_sec, probe_audio_duration(combined_out), delta=0.05)


class TestPreRenderEditorPreview(unittest.TestCase):
    def test_require_render_preview_config_toggle(self) -> None:
        cfg_default = load_config(environ={}, ensure_dirs=False, dry_run=True)
        self.assertFalse(cfg_default.require_render_preview)

        cfg_on = load_config(
            environ={"REQUIRE_RENDER_PREVIEW": "true"},
            ensure_dirs=False,
            dry_run=True,
        )
        self.assertTrue(cfg_on.require_render_preview)

        cfg_off = load_config(
            environ={"REQUIRE_RENDER_PREVIEW": "false"},
            ensure_dirs=False,
            dry_run=True,
        )
        self.assertFalse(cfg_off.require_render_preview)

    def test_prepare_media_job_creates_manifest_without_rendering_mp4(self) -> None:
        from src.main import build_dry_run_script
        from src.media_gen import prepare_media_job

        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_config(
                environ={"OUTPUT_DIR": tmp, "REQUIRE_RENDER_PREVIEW": "true"},
                ensure_dirs=True,
                dry_run=True,
            )
            script = build_dry_run_script()
            manifest = prepare_media_job(
                script=script,
                config=cfg,
                timestamp="preview_unit",
                dry_run=True,
            )
            self.assertEqual(manifest["timestamp"], "preview_unit")
            self.assertEqual(len(manifest["props"]["scenes"]), 6)
            self.assertFalse(Path(manifest["video_path"]).exists())
            self.assertTrue(Path(manifest["job_dir"]).exists())

    def test_save_pending_preview_serializes_news_item_fields(self) -> None:
        import json
        from src.fetcher import NewsItem
        from src.main import _save_pending_preview, build_dry_run_script

        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_config(
                environ={"OUTPUT_DIR": tmp, "REQUIRE_RENDER_PREVIEW": "true"},
                ensure_dirs=True,
                dry_run=True,
            )
            news = NewsItem(
                item_id="news-123",
                title="AI News",
                link="https://example.com/ai",
                published="2026-12-24",
                summary="Summary",
                content="Full content",
                used_full_text=True,
                image_urls=("https://example.com/1.jpg",),
            )
            saved = _save_pending_preview(
                cfg,
                manifest={"timestamp": "t1", "dry_run": False, "props": {}},
                script=build_dry_run_script(),
                news=news,
            )
            data = json.loads(saved.read_text(encoding="utf-8"))
            self.assertEqual(data["news"]["item_id"], "news-123")
            self.assertEqual(data["news"]["content"], "Full content")
            self.assertTrue(data["news"]["used_full_text"])
            self.assertEqual(data["news"]["image_urls"], ["https://example.com/1.jpg"])


if __name__ == "__main__":
    unittest.main()
