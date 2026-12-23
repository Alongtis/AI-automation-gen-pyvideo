import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {FONT_FAMILY, type ThemePalette} from '../themes';

interface SubtitleBarProps {
  narration: string;
  durationInFrames: number;
  theme: ThemePalette;
  isSpeaking?: boolean;
  volume?: number;
}

function segmentThaiWords(text: string): string[] {
  const clean = text.replace(/\s+/g, ' ').trim();
  if (!clean) return [];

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

function splitCaptionChunks(text: string, maxChars = 28): string[][] {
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

function groupIntoPhrases(words: string[]): string[] {
  if (words.length <= 3) return words;
  const phrases: string[] = [];
  let buf = '';
  for (const w of words) {
    if (buf && (buf.length + w.length > 10 || phrases.length >= 2)) {
      if (phrases.length >= 2) {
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

const WAVE_BAR_COUNT = 35;

const AudioWaveform: React.FC<{
  theme: ThemePalette;
  isSpeaking: boolean;
  volume: number;
}> = ({theme, isSpeaking, volume}) => {
  const frame = useCurrentFrame();
  const center = (WAVE_BAR_COUNT - 1) / 2;

  return (
    <div
      style={{
        marginTop: 22,
        height: 62,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 9,
      }}
    >
      {Array.from({length: WAVE_BAR_COUNT}, (_, i) => {
        const distFromCenter = Math.abs(i - center) / center; // 0 at center, 1 at edges
        const bellEnvelope = Math.cos(distFromCenter * Math.PI * 0.48); // smooth symmetrical bell
        const wave1 = Math.sin(frame * 0.42 + i * 0.65);
        const wave2 = Math.cos(frame * 0.71 - i * 1.15);
        const wave3 = Math.sin(frame * 0.27 + i * 1.9);
        const rawEnergy = 0.5 + 0.28 * wave1 + 0.14 * wave2 + 0.08 * wave3;

        const speechGain = isSpeaking ? 0.35 + volume * 0.65 : 0.14;
        const barHeight = Math.max(
          7,
          Math.round(8 + 52 * bellEnvelope * rawEnergy * speechGain)
        );
        const opacity = 0.45 + 0.55 * bellEnvelope;

        return (
          <div
            key={i}
            style={{
              width: 6,
              height: barHeight,
              borderRadius: 999,
              background: `linear-gradient(180deg, ${theme.accent}, ${theme.accentSecondary})`,
              opacity,
              boxShadow:
                bellEnvelope > 0.65 && isSpeaking
                  ? `0 0 12px ${theme.accent}99`
                  : 'none',
            }}
          />
        );
      })}
    </div>
  );
};

export const SubtitleBar: React.FC<SubtitleBarProps> = ({
  narration,
  durationInFrames,
  theme,
  isSpeaking = true,
  volume = 0.7,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const chunks = splitCaptionChunks(narration, 28);
  if (chunks.length === 0) return null;

  const framesPerChunk = Math.max(1, durationInFrames / chunks.length);
  const chunkIndex = Math.min(chunks.length - 1, Math.floor(frame / framesPerChunk));
  const localFrame = frame - chunkIndex * framesPerChunk;

  const enter = spring({
    frame: localFrame,
    fps,
    config: {damping: 16, stiffness: 230},
  });

  const opacity = interpolate(enter, [0, 1], [0, 1]);
  const translateY = interpolate(enter, [0, 1], [14, 0]);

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
        left: 52,
        right: 52,
        bottom: 245, // Leaves clean 245px safe zone at bottom for Facebook Reels / TikTok / Shorts captions
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        pointerEvents: 'none',
        zIndex: 30,
      }}
    >
      <div
        style={{
          opacity,
          transform: `translateY(${translateY}px)`,
          background: theme.isLight ? 'rgba(15, 23, 42, 0.94)' : 'rgba(15, 23, 42, 0.88)',
          border: `2px solid ${theme.isLight ? 'rgba(255,255,255,0.2)' : 'rgba(255,255,255,0.16)'}`,
          borderRadius: 999,
          padding: '16px 36px',
          maxWidth: '94%',
          boxShadow: '0 16px 40px rgba(0, 0, 0, 0.5)',
        }}
      >
        <div
          style={{
            fontFamily: FONT_FAMILY,
            fontSize: 38,
            fontWeight: 800,
            lineHeight: 1.38,
            color: theme.subtitleText,
            textAlign: 'center',
            display: 'flex',
            flexWrap: 'wrap',
            justifyContent: 'center',
            alignItems: 'center',
            gap: '4px 10px',
          }}
        >
          {tokens.map((tok, idx) => {
            const isActive = idx === activeTokenIdx;
            return (
              <span
                key={`${tok}-${idx}`}
                style={{
                  display: 'inline-block',
                  padding: isActive ? '2px 14px' : '2px 3px',
                  borderRadius: 14,
                  background: isActive ? theme.accent : 'transparent',
                  color: isActive ? theme.badgeText : theme.subtitleText,
                  transform: isActive
                    ? `scale(${interpolate(pillPop, [0, 1], [0.94, 1.04])})`
                    : 'scale(1)',
                  boxShadow: isActive ? `0 4px 18px ${theme.accent}66` : 'none',
                }}
              >
                {tok}
              </span>
            );
          })}
        </div>
      </div>

      {/* Live animated symmetrical audio waveform directly beneath subtitle */}
      <AudioWaveform theme={theme} isSpeaking={isSpeaking} volume={volume} />
    </div>
  );
};
