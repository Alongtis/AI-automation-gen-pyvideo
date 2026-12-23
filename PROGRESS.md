# PROGRESS — news-python-video-bot

> สรุปสถานะสำหรับเริ่มงานรอบถัดไป อ่านไฟล์นี้ก่อน แล้วเปิดไฟล์ต้นฉบับเฉพาะส่วนที่ต้องแก้
> กฎเหล็ก: ห้ามอ่าน/เปิดไฟล์ `.env` และห้ามรันโค้ดหรือติดตั้ง dependency บนเครื่อง Host โดยตรง — ต้องรันผ่าน Docker เท่านั้น
> อัปเดตล่าสุด: 2026-12-24

## 1. สถานะรวม
| ส่วน | สถานะ |
|---|---|
| ล้างไฟล์เก่า (ลบ `ดเก.txt`, ลบโค้ด Creatomate / FFmpeg Pillow slideshow เก่า) | ✅ เสร็จแล้ว |
| แยก Config 4 Agents (`LLM_*`, `TTS_*`, `IMAGE_*`, `VIDEO_*`) + `.env.example` | ✅ เสร็จแล้ว |
| Dynamic Storyboard JSON Schema (4 ธีม + 6 ชนิดฉากไม่ซ้ำติดกัน + validation/fallback) | ✅ เสร็จแล้ว |
| โปรเจกต์ Remotion (`remotion/`) รองรับ 1080x1920 30fps + Noto Sans Thai + Audio Sync | ✅ เสร็จแล้ว |
| มาสคอตเห็ดนักข่าว (`remotion/src/theme.ts`, `MushroomMascot.tsx`, สไปรต์ 4 ท่า + `mood`/`show_mascot` ใน LLM Schema) | ✅ เสร็จแล้ว |
| ดึงภาพจริงจากข่าว (`fetcher.py` `og:image`/`<img>`/RSS → `NewsImageCard`) + บล็อกเด้งไฮไลต์ตามเสียงพูด + มาสคอต crossfade นุ่มนวล | ✅ เสร็จแล้ว |
| อัปเกรดมาสคอตมุมซ้ายล่าง (`side`, `beat_mood`, `emphasis`, micro-motion + pop crossfade) + sub-beats + safe zone + กฎประหยัดโทเค่นใน `GEMINI.md` | ✅ เสร็จแล้ว |
| ระบบ 4 ธีมไดนามิกไม่ซ้ำคลิปก่อนหน้า (`editorial_light`, `emerald_fintech`, `amber_broadcast`, `cobalt_minimal`) + กริด 3D + ซับไตเติล pill ไฮไลต์คำ + กราฟ count-up monotonic + text/chart lint | ✅ เสร็จแล้ว |
| Web UI ตั้งค่า `.env` + สั่งรัน `--dry-run`/`--once` + ดู Log & พรีวิว MP4 ใน Docker (`web-ui` service, `start-ui.bat`) | ✅ เสร็จแล้ว |
| อัปเดตกฎเหล็กใน `.agent/skills/` (ห้ามอ่าน `.env` + ห้ามรันบนเครื่อง Host ต้องผ่าน Docker เท่านั้น) | ✅ เสร็จแล้ว |
| DeepSeek LLM/TTS & Audio Polish (`LLM_SYSTEM_PROMPT` + validator `spoken_text`/`chart_values`/`show_mascot` + DeepSeek TTS 4 ฟิลด์/stream retry + แยกฉากแทรก silence 0.25s + FFmpeg `equalizer`/`acompressor`/`alimiter` + วัด `duration_sec` จริง) | ✅ เสร็จแล้ว |
| อัปเกรด Remotion Layout & Motion แบบ Bold Full-Width (`SplitHeroHeading` 2 บรรทัด 2 สี + การ์ดซ้อนเต็มจอ + ป้าย 1-2-3/ตัวเชื่อมเด้งตามจังหวะ + Segmented Progress Bar + การ์ดเฉลยพลิก `?` + คลื่นเสียง Audio Waveform 35 แท่งใต้ซับไตเติล) | ✅ เสร็จแล้ว |
| ระบบพรีวิวตัดต่อก่อนเรนเดอร์บน Web UI (`REQUIRE_RENDER_PREVIEW` สวิตช์เปิด-ปิด + จอพรีวิว 9:16 จาก Remotion จริง + แถบ Timeline + เล่นเสียงพากย์จริง + Inspector แก้ธีม/ข้อความฉาก + ปุ่มยืนยันเรนเดอร์/ยกเลิก) | ✅ เสร็จแล้ว |
| โพสต์ Facebook Reels / YouTube Shorts / TikTok / Discord Webhook (`src/publisher.py`) | ✅ คงไว้ครบถ้วน |

## 2. Pipeline และไฟล์หลัก
`fetcher.py` → `scripter.py` → `media_gen.py` (`tts.py` + optional `image_gen.py` + `video_provider.py` → `remotion/`) → `publisher.py`, ควบคุมด้วย `main.py` และหน้าจอจัดการ `web_ui.py`

## 3. คำสั่งที่ใช้บ่อย (Docker Only)
```powershell
# Build image ใหม่ทุกครั้งที่แก้ src/, remotion/, หรือ Dockerfile
docker compose build

# เปิด Web UI ใน Docker (เข้า http://127.0.0.1:8765) หรือดับเบิลคลิก start-ui.bat
docker compose up -d web-ui

# ทดสอบ Unit Tests ใน Docker
docker compose run --rm news-python-video-bot python -m unittest discover -s tests -v

# ทดสอบ --dry-run ใน Docker (สร้างวิดีโอ Remotion 6 ฉากโดยไม่ยิง API)
docker compose run --rm news-python-video-bot python -m src.main --dry-run

# รันจริง 1 รอบใน Docker
docker compose run --rm news-python-video-bot python -m src.main --once
```
