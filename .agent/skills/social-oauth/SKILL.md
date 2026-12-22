---
name: news-bot-social-oauth
description: จัดการการเชื่อมต่อ OAuth และแก้ปัญหาการโพสต์วิดีโอขึ้น Facebook Reels, YouTube Shorts และ TikTok ในโปรเจค news-python-video-bot
---

# Social OAuth & Publishing Rules (`news-python-video-bot`)

## กฎเหล็ก (Strict Rules — ห้ามฝ่าฝืนเด็ดขาด)
1. **ต้องสรุปแผนและถามยืนยันก่อนลงมือทำเสมอ** — ห้ามแก้ไขไฟล์หรือรันคำสั่งโดยไม่ถามผู้ใช้ก่อน
2. **ห้ามอ่าน/เปิดไฟล์ `.env` เด็ดขาด** — ดู/แก้ได้เฉพาะ `.env.example` เท่านั้น
3. **ห้ามรันบนเครื่อง Host โดยตรงเด็ดขาด** — การรัน `oauth_helper` หรือทดสอบโพสต์ทั้งหมดต้องรันผ่าน `docker compose` เท่านั้น

## ขอบเขตไฟล์ที่อนุญาตให้เปิด/แก้ไข
- อ่าน `PROGRESS.md` ก่อนเสมอ
- เปิดแก้ไขเฉพาะ `src/publisher.py`, `src/oauth_helper.py`, และ `src/config.py`

## กติกาเฉพาะแพลตฟอร์ม
1. **Facebook Reels:**
   - ต้องใช้ Meta App ประเภท **Business** เท่านั้น (App Consumer เรียก `/me/accounts` ไม่ได้)
   - Required scopes: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `publish_video`, `business_management`
   - ระบบแลก User token เป็น Page token ผ่าน `_resolve_facebook_page_credentials` ใน `src/publisher.py`
2. **YouTube Shorts:**
   - ใช้ Google Cloud OAuth client แบบ **Desktop app** + เปิด YouTube Data API v3
   - รันขอ token ผ่าน `docker compose run --rm news-python-video-bot python -m src.oauth_helper youtube`
   - โปรเจกต์ที่ยังไม่ผ่าน audit อัปโหลดได้เฉพาะ `private`
3. **TikTok:**
   - ใช้ Content Posting API (Direct Post) + scope `video.publish` + redirect URI แบบ `https`
   - รันขอ token ผ่าน `docker compose run --rm news-python-video-bot python -m src.oauth_helper tiktok`
   - Refresh token ที่หมุนใหม่จะถูกบันทึกใน `data/tiktok_token.json` และระบบจะลด privacy เป็น `SELF_ONLY` อัตโนมัติหากยังไม่ผ่าน audit

## ขั้นตอนปิดงานทุกครั้ง
1. หากแก้โค้ดใน `src/` ต้องรัน `docker compose build` ใหม่
2. อัปเดตสถานะล่าสุดใน `PROGRESS.md` ทันทีที่จบงาน
