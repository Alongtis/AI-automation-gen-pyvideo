import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {FONT_FAMILY, type ThemePalette} from '../themes';

interface SubtitleBarProps {
  narration: string;
  durationInFrames: number;
  theme: ThemePalette;
}

function segmentThaiWords(text: string): string[] {
  const clean = text.replace(/\s+/g, ' ').trim();
  if (!clean) return [];

  // Use native Intl.Segmenter('th') in Chromium/Node 22 so Thai words & tone marks never split mid-word
  const IntlAny = Intl as unknown as {
    Segmenter?: new (
      locale: string,
      opts: {granularity: 'word' | 'grapheme'}
    ) => {segment: (input: string) => Iterable<{segment: string; isWordLike?: boolean}>};
  };

  if (typeof IntlAny.Segmenter === 'function') {
    const seg = new IntlAny.Segmenter('th', {granularity: 'word'});
    const words: string[] = [];
    for (const part of seg.segment(clean)) {
      const token = part.segment.trim();
      if (token) words.push(token);
    }
    if (words.length > 0) return words;
  }

  return clean.split(' ').filter(Boolean);
}

function splitCaptionChunks(text: string, maxChars = 36): string[][] {
  const words = segmentThaiWords(text);
  if (words.length === 0) return [];

  const chunks: string[][] = [];
  let current: string[] = [];
  let currentLen = 0;

  for (const word of words) {
    if (current.length > 0 && currentLen + word.length > maxChars) {
      chunks.push(current);
      current = [word];
      currentLen = word.length;
    } else {
      current.push(word);
      currentLen += word.length;
    }
  }
  if (current.length > 0) chunks.push(current);
  return chunks;
}

/**
 * Group short Thai words into 3-4 natural spoken phrases per chunk so the active
 * highlight pill feels punchy and never splits a Thai syllable or tone mark.
 */
function groupIntoPhrases(words: string[]): string[] {
  if (words.length <= 4) return words;
  const phrases: string[] = [];
  let buf = '';
  for (const w of words) {
    if (buf && (buf.length + w.length > 11 || phrases.length >= 3)) {
      if (phrases.length >= 3) {
        buf += w;
        continue;
      }
      phrases.push(buf);
      buf = w;
    } else {
      buf += w;
    }
  }
  if (buf) phrases.push(buf);
  return phrases;
}

export const SubtitleBar: React.FC<SubtitleBarProps> = ({
  narration,
  durationInFrames,
  theme,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const chunks = splitCaptionChunks(narration, 36);
  if (chunks.length === 0) return null;

  const framesPerChunk = Math.max(1, durationInFrames / chunks.length);
  const chunkIndex = Math.min(chunks.length - 1, Math.floor(frame / framesPerChunk));
  const localFrame = frame - chunkIndex * framesPerChunk;

  const enter = spring({
    frame: localFrame,
    fps,
    config: {damping: 16, stiffness: 220},
  });

  const opacity = interpolate(enter, [0, 1], [0, 1]);
  const translateY = interpolate(enter, [0, 1], [16, 0]);

  const tokens = groupIntoPhrases(chunks[chunkIndex]);
  const framesPerToken = Math.max(1, framesPerChunk / Math.max(1, tokens.length));
  const activeTokenIdx = Math.min(tokens.length - 1, Math.floor(localFrame / framesPerToken));
  const tokenLocalFrame = localFrame - activeTokenIdx * framesPerToken;
  const pillPop = spring({
    frame: tokenLocalFrame,
    fps,
    config: {damping: 14, stiffness: 260, mass: 0.6},
  });

  return (
    <div
      style={{
        position: 'absolute',
        left: 56,
        right: 100, // Safe zone for TikTok/Reels/Shorts right-side buttons
        bottom: 132, // Clears platform bottom bar and sits cleanly below MushroomMascot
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
          background: theme.subtitleBg,
          border: `2px solid ${theme.accent}66`,
          borderRadius: 24,
          padding: '16px 26px',
          maxWidth: '100%',
          boxShadow: '0 14px 36px rgba(0, 0, 0, 0.5)',
          backdropFilter: 'blur(12px)',
        }}
      >
        <div
          style={{
            fontFamily: FONT_FAMILY,
            fontSize: 33,
            fontWeight: 800,
            lineHeight: 1.48,
            color: theme.subtitleText,
            textAlign: 'center',
            display: 'flex',
            flexWrap: 'wrap',
            justifyContent: 'center',
            alignItems: 'center',
            gap: '4px 8px',
          }}
        >
          {tokens.map((tok, idx) => {
            const isActive = idx === activeTokenIdx;
            return (
              <span
                key={`${tok}-${idx}`}
                style={{
                  display: 'inline-block',
                  padding: isActive ? '2px 12px' : '2px 3px',
                  borderRadius: 12,
                  background: isActive ? theme.accent : 'transparent',
                  color: isActive ? theme.badgeText : theme.subtitleText,
                  transform: isActive
                    ? `scale(${interpolate(pillPop, [0, 1], [0.92, 1.05])})`
                    : 'scale(1)',
                  boxShadow: isActive ? `0 4px 16px ${theme.accent}66` : 'none',
                }}
              >
                {tok}
              </span>
            );
          })}
        </div>
      </div>
    </div>
  );
};
