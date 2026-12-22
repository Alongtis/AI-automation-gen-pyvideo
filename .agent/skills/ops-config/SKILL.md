---
name: news-bot-ops-config
description: จัดการไฟล์ตั้งค่า config.py ความปลอดภัย API key Docker Compose และการเขียน unit tests ในโปรเจค news-python-video-bot
---

# Config, Security & DevOps Rules (`news-python-video-bot`)

## กฎเหล็ก (Strict Rules — ห้ามฝ่าฝืนเด็ดขาด)
1. **ต้องสรุปแผนและถามยืนยันก่อนลงมือทำเสมอ:** ก่อนแก้ไขไฟล์ ลบไฟล์ ติดตั้งแพ็กเกจ หรือรันคำสั่งใดๆ ที่มีผลเปลี่ยนแปลงระบบ ต้องแจ้งสรุปและรอผู้ใช้ยืนยันก่อนทุกครั้ง
2. **ห้ามอ่าน/เปิดไฟล์ `.env` เด็ดขาด:**
   - ห้ามใช้ `read_file`, `cat`, `Get-Content`, `python`, หรือเครื่องมือ/คำสั่งใดๆ เพื่อเปิด อ่าน หรือพิมพ์ค่าจากไฟล์ `.env` (หรือไฟล์สำรองที่มี API key) ลงในแชทหรือ `PROGRESS.md` เด็ดขาด
   - อนุญาตให้อ่าน/แก้ไขได้เฉพาะไฟล์ `.env.example` เท่านั้น
3. **ห้ามรันบนเครื่อง Host (Windows) เด็ดขาด — ต้องรันผ่าน Docker เท่านั้น:**
   - ห้ามรัน `python -m src.main`, `--dry-run`, `--once`, `npm install`, `npx remotion`, หรือรัน Web UI บนเครื่อง Host โดยตรง
   - การติดตั้ง dependency, build, ทดสอบ (`--dry-run`, unit tests), รันจริง (`--once`), และเปิด Web UI ทั้งหมดต้องรันผ่าน `docker compose` เท่านั้น

## ขอบเขตไฟล์ที่อนุญาตให้เปิด/แก้ไข
- `src/config.py`, `.env.example`, `docker-compose.yml`, `Dockerfile`, `src/main.py`, `src/web_ui.py`, และโฟลเดอร์ `tests/`

## กติกาเฉพาะส่วน
1. **`src/config.py` (`AppConfig`):**
   - เป็น `frozen dataclass` แบบ fail-fast: **ถ้าเพิ่ม field ใหม่ ต้องไม่ใส่ค่า default** (เพื่อให้ขาดค่าแล้วหยุดทันที)
   - แยก 4 agent groups (`LLM_*`, `TTS_*`, `IMAGE_*`, `VIDEO_*`) อย่างเด็ดขาด ห้าม fallback API key หรือ Base URL ข้ามกลุ่ม
2. **การทดสอบใน Docker:**
   - รัน unit tests: `docker compose run --rm news-python-video-bot python -m unittest discover -s tests -v`
   - รัน dry-run: `docker compose run --rm news-python-video-bot python -m src.main --dry-run`
   - เปิด Web UI: `docker compose up -d web-ui` (เข้าผ่าน `http://127.0.0.1:8765`)

## ขั้นตอนปิดงานทุกครั้ง
1. รัน `docker compose build` และ `docker compose up -d web-ui` ทุกครั้งหากมีการแก้ `src/`, `remotion/`, หรือ `Dockerfile`
2. ทดสอบใน Docker (`unittest`, `typecheck`/render ถ้าแก้ `remotion/`, และ/หรือ `--dry-run`)
3. อัปเดต `PROGRESS.md` ตามงานที่ทำ (ห้ามใส่ค่าจริงจาก `.env`)
4. **Git Workflow (ถ้ามี repo):** ตรวจ `git status` ว่าไม่มี `.env`, `data/`, `output/`, `node_modules/` ติดมา แล้ว `git commit` และ `git push`
