---
description: Project-specific workflow rules for news-python-video-bot (Token-saving file scope + Build, restart Web UI, and test in Docker every time)
---

# Project Rules — `news-python-video-bot`

กฎต่อไปนี้มีผลบังคับใช้เฉพาะในโปรเจกต์ `news-python-video-bot`:

## 1. วิธีการทำงานแบบประหยัดโทเค่น (Strict File-Scope Discipline)
- **เริ่มจากอ่าน `PROGRESS.md` ก่อน** เพื่อดูภาพรวมและคำสั่งหลัก แทนการกวาดอ่านไฟล์ทั้งโปรเจกต์
- **เปิดอ่านและแก้ไขเฉพาะไฟล์ที่อยู่ในส่วนงานที่กำลังทำเท่านั้น** ห้ามเปิดไฟล์นอกขอบเขตงานโดยไม่จำเป็น:
  - **ดึงข่าว / ภาพข่าว / กันซ้ำ**: `src/fetcher.py` (อ้างอิง `data/seen_news.json`)
  - **สคริปต์ LLM / Storyboard JSON**: `src/scripter.py`
  - **เสียง TTS / ภาพประกอบ / เรนเดอร์วิดีโอ**: `src/tts.py`, `src/image_gen.py`, `src/media_gen.py`, `src/video_provider.py`
  - **อนิเมชัน / มาสคอต / เลย์เอาต์ Remotion**: `remotion/src/` (`NewsVideo.tsx`, `types.ts`, `theme.ts`, `themes.ts`, `Root.tsx`, `components/MushroomMascot.tsx`, `components/Scenes.tsx`, `components/SubtitleBar.tsx`, `components/AmbientBackground.tsx`)
  - **ตั้งค่า / Docker / Web UI**: `src/config.py`, `.env.example`, `Dockerfile`, `docker-compose.yml`, `src/web_ui.py`
  - **โพสต์โซเชียล / OAuth / Discord**: `src/publisher.py`, `src/oauth_helper.py` *(ห้ามเปิดเมื่อทำงานด้านสื่อ/วิดีโอ/Remotion)*
  - **ทดสอบ**: `tests/test_separated_pipeline.py`, `src/main.py`
- **ห้ามเปิดอ่านโดยไม่จำเป็น**: `.env` (ห้ามเปิดเด็ดขาด), `node_modules/`, `__pycache__/`, `output/` (ยกเว้นไฟล์ทดสอบที่ต้องตรวจสอบโดยตรง)

## 2. Build, Restart Web UI, and Test in Docker ทุกครั้ง
- **ห้ามรันหรือติดตั้ง dependency บนเครื่อง Windows Host โดยตรง** — ทุกอย่างต้องรันผ่าน `docker compose`
- หลังแก้โค้ดใน `src/`, `remotion/`, หรือ `Dockerfile` ทุกครั้ง ต้องทำครบตามลำดับ:
  1. **Build ทุก service และรีสตาร์ต Web UI**:
     ```powershell
     docker compose build
     docker compose up -d web-ui
     ```
     (ห้าม build แค่ `news-python-video-bot` ตัวเดียวโดยลืมอัปเดต `web-ui` เพราะผู้ใช้ทดสอบผ่านหน้า Web UI เป็นหลัก)
  2. **ทดสอบใน Docker ทุกครั้ง**:
     - รัน Python unit tests ใน Docker (`unittest discover -s tests -v`)
     - หากมีการแก้ `remotion/` ให้รัน `npm run typecheck` (`tsc --noEmit`) และทดสอบเรนเดอร์อย่างน้อย 1 ฉากใน Docker เพื่อยืนยันว่าไม่มี error
- **อัปเดตเอกสารและ GitHub**: อัปเดต `PROGRESS.md` หากมีการเปลี่ยนแปลงสำคัญ ตรวจ `git status` (ห้ามมี `.env` หรือไฟล์ secrets) แล้ว `git commit` + `git push`
