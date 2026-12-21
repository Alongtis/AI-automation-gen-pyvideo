---
description: Project-specific workflow rules for news-python-video-bot (Build, restart Web UI, and test in Docker every time)
---

# Project Rules — `news-python-video-bot`

กฎต่อไปนี้มีผลบังคับใช้เฉพาะในโปรเจกต์ `news-python-video-bot` ทุกครั้งที่มีการแก้ไขโค้ดหรือไฟล์ใน `src/`, `remotion/`, หรือ `Dockerfile`:

## 1. Build, Restart Web UI, and Test in Docker ทุกครั้ง
- **ห้ามรันหรือติดตั้ง dependency บนเครื่อง Windows Host โดยตรง** — ทุกอย่างต้องรันผ่าน `docker compose`
- หลังแก้โค้ดทุกครั้ง ต้องทำครบตามลำดับ:
  1. **Build ทุก service และรีสตาร์ต Web UI**:
     ```powershell
     docker compose build
     docker compose up -d web-ui
     ```
     (ห้าม build แค่ `news-video-bot` ตัวเดียวโดยลืมอัปเดต `web-ui` เพราะผู้ใช้ทดสอบผ่านหน้า Web UI เป็นหลัก)
  2. **ทดสอบใน Docker ทุกครั้ง**:
     - รัน Python unit tests ใน Docker (`unittest discover -s tests -v`)
     - หากมีการแก้ `remotion/` ให้รัน `npm run typecheck` (`tsc --noEmit`) และทดสอบเรนเดอร์อย่างน้อย 1 ฉากใน Docker เพื่อยืนยันว่าไม่มี error
- **อัปเดตเอกสารและ GitHub**: อัปเดต `PROGRESS.md` หากมีการเปลี่ยนแปลงสำคัญ ตรวจ `git status` (ห้ามมี `.env` หรือไฟล์ secrets) แล้ว `git commit` + `git push`
