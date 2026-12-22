---
name: news-bot-pipeline-media
description: ปรับปรุงและดีบักขั้นตอนดึงข่าว เขียนสคริปต์ LLM สร้างเสียง TTS และเรนเดอร์วิดีโอ Remotion ในโปรเจค news-python-video-bot
---

# Content & Media Pipeline Rules (`news-python-video-bot`)

## กฎเหล็ก (Strict Rules — ห้ามฝ่าฝืนเด็ดขาด)
1. **ต้องสรุปแผนและถามยืนยันก่อนลงมือทำเสมอ** — ห้ามแก้ไขไฟล์ ลบไฟล์ หรือรันคำสั่งโดยไม่ถามผู้ใช้ก่อน
2. **ห้ามอ่าน/เปิดไฟล์ `.env` เด็ดขาด** — ดู/แก้ได้เฉพาะ `.env.example` เท่านั้น
3. **ห้ามรันบนเครื่อง Host โดยตรงเด็ดขาด** — ห้ามรัน `python`, `npm install`, `npx remotion`, หรือ `--dry-run` บนเครื่อง Windows โดยตรง ต้องรันทุกอย่างผ่าน `docker compose` เท่านั้น

## ขอบเขตไฟล์ที่อนุญาตให้เปิด/แก้ไข
- อ่าน `PROGRESS.md` ก่อนเสมอ
- เปิดเฉพาะไฟล์ที่เกี่ยวข้องกับขั้นนั้น:
  - ดึงข่าว/กันซ้ำ: `src/fetcher.py` (`data/seen_news.json`)
  - สคริปต์/Storyboard LLM: `src/scripter.py` (บังคับ output เป็น Dynamic Storyboard JSON และ sanitize ข้อความก่อนส่ง TTS)
  - เสียง/ภาพ/วิดีโอ: `src/tts.py`, `src/image_gen.py`, `src/media_gen.py`, `src/video_provider.py`, และ `remotion/`
- หลีกเลี่ยงการเปิดไฟล์ `publisher.py` หรือ `oauth_helper.py` เพื่อประหยัดบริบท

## ข้อกำหนดสำคัญ
- **ห้าม hardcode** API key, prompt ยาวๆ หรือค่าตั้งค่าในโค้ด ให้ดึงผ่าน `AppConfig` ใน `src/config.py`
- รักษาโครงสร้าง JSON Storyboard ของ `scripter.py` ให้เข้ากับ `media_gen.py` และ `remotion/` เสมอ (ห้ามชนิดฉากซ้ำติดกัน)

## ขั้นตอนปิดงานทุกครั้ง
1. รัน `docker compose build` และ `docker compose up -d web-ui` ทุกครั้งเมื่อแก้โค้ดใน `src/`, `remotion/`, หรือ `Dockerfile` เพื่อให้ทั้งบอทและ Web UI ใช้ image ล่าสุดเสมอ
2. ทดสอบใน Docker (`unittest` + หากแก้ `remotion/` ให้รัน `npm run typecheck` และทดสอบเรนเดอร์ 1 ฉาก หรือ `--dry-run`)
3. อัปเดต `PROGRESS.md` หากมีการเปลี่ยน provider หรือเพิ่มฟีเจอร์ใหม่ แล้ว `git commit` & `git push` (ตรวจว่าไม่มี `.env` ติดไปด้วย)
