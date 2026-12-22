import React from 'react';
import {Composition} from 'remotion';
import {NewsVideo} from './NewsVideo';
import type {NewsVideoProps} from './types';

export const DEFAULT_NEWS_VIDEO_PROPS: NewsVideoProps = {
  theme: 'emerald_fintech',
  theme_id: 'emerald_fintech',
  badge: 'ข่าวใหญ่แห่งวงการ AI',
  headline: 'เปิดตัวโมเดล AI รุ่นใหม่ เร็วขึ้น 17 เท่า',
  date_label: '21 ธันวาคม 2569',
  channel_name: 'ALONG TECH NEWS',
  fps: 30,
  introDurationInFrames: 60,
  outroDurationInFrames: 90,
  scenes: [
    {
      type: 'hero_chips',
      narration: 'วงการเอไอสั่นสะเทือนอีกครั้ง เมื่อโมเดลรุ่นใหม่เปิดตัวพร้อมความเร็วที่เหนือกว่าเดิม',
      mood: 'normal',
      beat_mood: 'excited',
      emphasis: 'เร็วขึ้น 17 เท่า',
      show_mascot: true,
      mascot_side: 'left',
      durationInFrames: 90,
      data: {
        badge: 'ข่าวใหญ่แห่งวงการ AI',
        headline: 'เปิดตัวโมเดล AI รุ่นใหม่ เร็วขึ้น 17 เท่า',
        subtitle: 'สรุปครบในคลิปเดียว ทั้งจุดเด่นและสิ่งที่ต้องรู้',
        chips: ['คืออะไร', 'ทำงานยังไง', 'ใครใช้ได้', 'ต้องระวังอะไร'],
      },
    },
    {
      type: 'stat_bars',
      narration: 'ดูตัวเลขทดสอบจริง ความเร็วพุ่งสิบเจ็ดเท่า และประหยัดเวลาเก้าสิบเปอร์เซ็นต์ครับ',
      mood: 'surprised',
      emphasis: 'เร็วขึ้น 17x / ลดเวลา 90%',
      accent_override: '#34D399',
      show_mascot: false,
      durationInFrames: 90,
      data: {
        title: 'ตัวเลขทดสอบประสิทธิภาพจริง',
        stats: [
          {label: 'ความเร็วประมวลผล', value: '17x', percent: 92, note: 'เทียบกับระบบรุ่นก่อนหน้า'},
          {label: 'ลดเวลาผลิตคอนเทนต์', value: '90%', percent: 90, note: 'จากหลายชั่วโมงเหลือไม่กี่นาที'},
        ],
      },
    },
    {
      type: 'numbered_list',
      narration: 'มาดูสามจุดเด่นสำคัญ หนึ่ง เข้าใจภาษาไทยเป็นธรรมชาติ สอง รองรับงานโค้ดและวิดีโอ และสาม ต้นทุนลดลงชัดเจนครับ',
      mood: 'normal',
      beat_mood: 'surprised',
      emphasis: '3 จุดเด่นเปลี่ยนเกม',
      show_mascot: true,
      mascot_side: 'right',
      durationInFrames: 90,
      data: {
        title: '3 จุดเด่นที่ต้องรู้',
        items: [
          {number: '01', title: 'เข้าใจภาษาไทยเป็นธรรมชาติ', desc: 'สรุปเอกสารและตอบคำถามแม่นยำกว่าเดิม'},
          {number: '02', title: 'รองรับงานโค้ดและวิดีโอ', desc: 'วางโครงสร้างอัตโนมัติในไม่กี่วินาที'},
          {number: '03', title: 'ต้นทุนลดลงชัดเจน', desc: 'เหมาะกับทีมเล็กและครีเอเตอร์'},
        ],
      },
    },
  ],
  outro: {
    title: 'อัปเดตข่าว AI และเทคโนโลยีทุกวัน',
    cta: 'กดติดตามไว้ไม่พลาดทุกเทรนด์สำคัญ',
  },
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="NewsVideo"
      component={NewsVideo as unknown as React.FC<Record<string, unknown>>}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={330}
      defaultProps={DEFAULT_NEWS_VIDEO_PROPS as unknown as Record<string, unknown>}
      calculateMetadata={({props}) => {
        const typed = props as unknown as NewsVideoProps;
        const fps = Number(typed.fps) > 0 ? Number(typed.fps) : 30;
        const intro = Math.max(30, Number(typed.introDurationInFrames) || 60);
        const outro = Math.max(45, Number(typed.outroDurationInFrames) || 90);
        const scenesTotal = Array.isArray(typed.scenes)
          ? typed.scenes.reduce((acc, s) => acc + Math.max(45, Number(s.durationInFrames) || 90), 0)
          : 90;
        return {
          fps,
          durationInFrames: intro + scenesTotal + outro,
        };
      }}
    />
  );
};
