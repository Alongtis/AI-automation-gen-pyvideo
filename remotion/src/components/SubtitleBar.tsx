import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {FONT_FAMILY, type ThemePalette} from '../themes';

interface SubtitleBarProps {
  narration: string;
  durationInFrames: number;
  theme: ThemePalette;
}

function splitCaptionChunks(text: string, maxChars = 48): string[] {
  const clean = text.replace(/\s+/g, ' ').trim();
  if (!clean) return [];
  if (clean.length <= maxChars) return [clean];

  const words = clean.split(' ');
  const chunks: string[] = [];
  let current = '';

  for (const word of words) {
    if (!current) {
      current = word;
    } else if ((current + ' ' + word).length <= maxChars) {
      current += ' ' + word;
    } else {
      chunks.push(current);
      current = word;
    }
  }
  if (current) chunks.push(current);

  // If a single Thai block without spaces exceeded maxChars, split softly
  const finalChunks: string[] = [];
  for (const ch of chunks) {
    if (ch.length <= maxChars + 12) {
      finalChunks.push(ch);
    } else {
      const mid = Math.ceil(ch.length / 2);
      finalChunks.push(ch.slice(0, mid), ch.slice(mid));
    }
  }
  return finalChunks;
}

export const SubtitleBar: React.FC<SubtitleBarProps> = ({
  narration,
  durationInFrames,
  theme,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const chunks = splitCaptionChunks(narration, 46);
  if (chunks.length === 0) return null;

  const framesPerChunk = Math.max(1, durationInFrames / chunks.length);
  const chunkIndex = Math.min(chunks.length - 1, Math.floor(frame / framesPerChunk));
  const localFrame = frame - chunkIndex * framesPerChunk;

  const enter = spring({
    frame: localFrame,
    fps,
    config: {damping: 18, stiffness: 200},
  });

  const opacity = interpolate(enter, [0, 1], [0, 1]);
  const translateY = interpolate(enter, [0, 1], [16, 0]);

  return (
    <div
      style={{
        position: 'absolute',
        left: 56,
        right: 100, // Safe zone for TikTok/Reels/Shorts right-side buttons
        bottom: 132, // Clears platform bottom bar and sits cleanly below MushroomMascot (bottom: 248)
        display: 'flex',
        justifyContent: 'center',
        pointerEvents: 'none',
        zIndex: 30,
      }}
    >
      <div
        style={{
          opacity,
          transform: `translateY(${translateY}px)`,
          background: 'rgba(6, 12, 24, 0.86)',
          border: `2px solid ${theme.cardBorder}`,
          borderRadius: 24,
          padding: '20px 30px',
          maxWidth: '100%',
          boxShadow: '0 14px 36px rgba(0, 0, 0, 0.48)',
          backdropFilter: 'blur(12px)',
        }}
      >
        <div
          style={{
            fontFamily: FONT_FAMILY,
            fontSize: 34,
            fontWeight: 700,
            lineHeight: 1.45,
            color: theme.textPrimary,
            textAlign: 'center',
            letterSpacing: '0.01em',
          }}
        >
          {chunks[chunkIndex]}
        </div>
      </div>
    </div>
  );
};
