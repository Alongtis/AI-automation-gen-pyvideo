import React from 'react';
import {Easing, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {FONT_FAMILY, type ThemePalette} from '../themes';
import type {
  ChecklistData,
  HeroChipsData,
  NumberedListData,
  QuoteCardData,
  StatBarsData,
  VsCompareData,
} from '../types';

export interface SceneTimingProps {
  durationInFrames: number;
  narration?: string;
  imageSrc?: string | null;
  emphasis?: string;
  showMascot?: boolean;
}

/**
 * Clean centered full-width stage with smooth entrance/exit and subtle living camera float.
 * Bottom margin leaves full room for SubtitleBar + live AudioWaveform + Reels safe zone.
 */
const AnimatedSceneStage: React.FC<{
  showMascot?: boolean;
  durationInFrames: number;
  alignItems?: React.CSSProperties['alignItems'];
  children: React.ReactNode;
}> = ({showMascot = false, durationInFrames, alignItems = 'stretch', children}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const total = Math.max(45, durationInFrames || 90);

  const enterProgress = spring({
    frame,
    fps,
    config: {damping: 18, stiffness: 190, mass: 0.72},
  });
  const exitOpacity = interpolate(frame, [total - 7, total], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const exitShiftY = interpolate(frame, [total - 7, total], [0, -18], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const camScale = interpolate(frame, [0, total], [1.0, 1.018], {
    extrapolateRight: 'clamp',
  });
  const camFloatY = Math.sin((frame / Math.max(1, fps)) * Math.PI * 0.7) * 3.5;
  const enterShiftY = interpolate(enterProgress, [0, 1], [28, 0]);

  return (
    <div
      style={{
        position: 'absolute',
        top: 158,
        left: 60,
        right: 60,
        bottom: showMascot ? 580 : 445,
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        alignItems,
        fontFamily: FONT_FAMILY,
        opacity: enterProgress * exitOpacity,
        transform: `translateY(${enterShiftY + exitShiftY + camFloatY}px) scale(${camScale})`,
        transformOrigin: 'center center',
      }}
    >
      {children}
    </div>
  );
};

const THAI_NUM_WORDS = [
  ['หนึ่ง', 'ข้อแรก', '1'],
  ['สอง', 'ข้อสอง', '2'],
  ['สาม', 'ข้อสาม', '3'],
  ['สี่', 'ข้อสี่', '4'],
];

function computeBlockWindows(
  count: number,
  durationInFrames: number,
  fps: number,
  narration = '',
  cueHints: string[] = []
): Array<[number, number]> {
  if (count <= 0) return [];
  const total = Math.max(45, durationInFrames || 90);
  const startFrame = Math.min(14, Math.round(fps * 0.35));
  const endFrame = Math.max(startFrame + count * 10, total - Math.round(fps * 0.25));
  const span = Math.max(1, endFrame - startFrame);

  const cleanNarration = (narration || '').toLowerCase();
  const matchedOffsets: number[] = [];

  if (cleanNarration.length >= 12 && count >= 2) {
    let lastPos = -1;
    for (let i = 0; i < count; i++) {
      let foundAt = -1;
      const numTokens = THAI_NUM_WORDS[i] || [];
      for (const tok of numTokens) {
        const idx = cleanNarration.indexOf(tok, Math.max(0, lastPos + 1));
        if (idx !== -1) {
          foundAt = idx;
          break;
        }
      }
      if (foundAt === -1 && cueHints[i]) {
        const snippet = cueHints[i].trim().toLowerCase().slice(0, 8);
        if (snippet.length >= 4) {
          const idx = cleanNarration.indexOf(snippet, Math.max(0, lastPos + 1));
          if (idx !== -1) foundAt = idx;
        }
      }
      if (foundAt > lastPos) {
        matchedOffsets.push(foundAt);
        lastPos = foundAt;
      }
    }
  }

  if (matchedOffsets.length === count) {
    const len = Math.max(1, cleanNarration.length);
    return matchedOffsets.map((offset, idx) => {
      const ratioStart = idx === 0 ? Math.min(0.15, offset / len) : offset / len;
      const ratioEnd = idx === count - 1 ? 1.0 : matchedOffsets[idx + 1] / len;
      const fStart = startFrame + Math.round(ratioStart * span);
      const fEnd = Math.max(fStart + 10, startFrame + Math.round(ratioEnd * span));
      return [fStart, fEnd];
    });
  }

  const slot = span / count;
  return Array.from({length: count}, (_, idx) => [
    startFrame + idx * slot,
    startFrame + (idx + 1) * slot,
  ]);
}

function getBlockFocus(frame: number, windowRange: [number, number]): number {
  const [start, end] = windowRange;
  const fade = Math.min(7, Math.max(3, (end - start) * 0.2));
  if (frame < start - fade || frame > end + fade) return 0;
  if (frame < start) {
    return interpolate(frame, [start - fade, start], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
  }
  if (frame > end) {
    return interpolate(frame, [end, end + fade], [1, 0], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
  }
  return 1;
}

/**
 * Splits a Thai/English title cleanly into 2 balanced lines for the bold 2-color hero heading.
 */
function splitTitleIntoTwoLines(raw: string): [string, string] {
  const clean = (raw || '').replace(/\s+/g, ' ').trim();
  if (!clean) return ['', ''];

  // Prefer splitting right after "vs" / "VS" if present
  const vsMatch = clean.match(/^(.+?\bvs\.?)\s+(.+)$/i);
  if (vsMatch) {
    return [vsMatch[1].trim(), vsMatch[2].trim()];
  }

  // Prefer splitting on spaces near the middle if available
  const spaceTokens = clean.split(' ').filter(Boolean);
  if (spaceTokens.length >= 2) {
    const halfLen = clean.length / 2;
    let bestIdx = 1;
    let bestDiff = Infinity;
    let acc = 0;
    for (let i = 0; i < spaceTokens.length - 1; i++) {
      acc += spaceTokens[i].length + (i > 0 ? 1 : 0);
      const diff = Math.abs(acc - halfLen);
      if (diff < bestDiff) {
        bestDiff = diff;
        bestIdx = i + 1;
      }
    }
    return [spaceTokens.slice(0, bestIdx).join(' '), spaceTokens.slice(bestIdx).join(' ')];
  }

  // Fallback for continuous Thai without spaces: use Intl.Segmenter('th')
  if (clean.length >= 10) {
    const IntlAny = Intl as unknown as {
      Segmenter?: new (
        locale: string,
        opts: {granularity: 'word' | 'grapheme'}
      ) => {segment: (input: string) => Iterable<{segment: string}>};
    };
    if (typeof IntlAny.Segmenter === 'function') {
      const seg = new IntlAny.Segmenter('th', {granularity: 'word'});
      const words = Array.from(seg.segment(clean), (p) => p.segment);
      if (words.length >= 2) {
        const half = clean.length / 2;
        let line1 = '';
        let idx = 0;
        while (idx < words.length - 1 && line1.length + words[idx].length <= half + 3) {
          line1 += words[idx];
          idx++;
        }
        const line2 = words.slice(idx).join('').trim();
        if (line1.trim() && line2) return [line1.trim(), line2];
      }
    }
  }

  return [clean, ''];
}

/**
 * HUGE centered 2-line, 2-color headline inspired by the reference clip & approved mockups.
 * Line 1: Crisp white bold; Line 2: Bigger bright headlineAccent (amber-gold / accent) with glow.
 */
const SplitHeroHeading: React.FC<{
  title: string;
  theme: ThemePalette;
  compact?: boolean;
  subtitle?: string;
}> = ({title, theme, compact = false, subtitle}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const [line1, line2] = splitTitleIntoTwoLines(title);

  const l1Enter = spring({frame, fps, config: {damping: 15, stiffness: 185}});
  const l2Enter = spring({frame: Math.max(0, frame - 5), fps, config: {damping: 14, stiffness: 175}});

  const line1Size = compact ? 48 : 54;
  const line2Size = compact ? 58 : 68;

  return (
    <div
      style={{
        textAlign: 'center',
        marginBottom: compact ? 24 : 34,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
      }}
    >
      <div
        style={{
          opacity: l1Enter,
          transform: `translateY(${interpolate(l1Enter, [0, 1], [24, 0])}px)`,
          fontSize: line2 ? line1Size : line2Size - 4,
          fontWeight: 800,
          lineHeight: 1.22,
          color: theme.textPrimary,
          letterSpacing: '-0.01em',
        }}
      >
        {line1}
      </div>
      {line2 ? (
        <div
          style={{
            opacity: l2Enter,
            transform: `translateY(${interpolate(l2Enter, [0, 1], [26, 0])}px) scale(${interpolate(l2Enter, [0, 1], [0.92, 1])})`,
            fontSize: line2Size,
            fontWeight: 800,
            lineHeight: 1.18,
            color: theme.headlineAccent,
            textShadow: theme.isLight ? 'none' : `0 0 32px ${theme.headlineAccent}44`,
            marginTop: 4,
          }}
        >
          {line2}
        </div>
      ) : null}
      {subtitle ? (
        <div
          style={{
            opacity: l2Enter,
            marginTop: 12,
            fontSize: 28,
            fontWeight: 500,
            color: theme.textMuted,
            lineHeight: 1.38,
            maxWidth: '92%',
          }}
        >
          {subtitle}
        </div>
      ) : null}
    </div>
  );
};

const NewsImageCard: React.FC<{
  imageSrc?: string | null;
  theme: ThemePalette;
  height?: number;
  label?: string;
}> = ({imageSrc, theme, height = 380, label = 'ภาพประกอบข่าว'}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  if (!imageSrc) return null;

  const enter = spring({frame, fps, config: {damping: 16, stiffness: 150}});
  const kenBurnsScale = interpolate(frame, [0, 180], [1.02, 1.11], {
    extrapolateRight: 'clamp',
  });
  const kenBurnsPanX = interpolate(frame, [0, 180], [-12, 12], {
    extrapolateRight: 'clamp',
  });
  const sweepLeft = interpolate(frame % 95, [0, 95], [-260, 1100]);

  return (
    <div
      style={{
        width: '100%',
        height,
        borderRadius: 28,
        overflow: 'hidden',
        position: 'relative',
        marginBottom: 24,
        border: `2.5px solid ${theme.accent}99`,
        boxShadow: `0 18px 42px rgba(0, 0, 0, 0.42), 0 0 28px ${theme.accent}28`,
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [22, 0])}px) scale(${interpolate(enter, [0, 1], [0.95, 1])})`,
      }}
    >
      <Img
        src={staticFile(imageSrc)}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          objectPosition: 'center 20%',
          transform: `scale(${kenBurnsScale}) translateX(${kenBurnsPanX}px)`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          top: -40,
          left: sweepLeft,
          width: 160,
          height: height + 80,
          background: 'linear-gradient(90deg, transparent, rgba(255,255,255,0.22), transparent)',
          transform: 'rotate(16deg)',
          pointerEvents: 'none',
          zIndex: 2,
        }}
      />
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'linear-gradient(180deg, rgba(11,22,38,0.08) 0%, rgba(11,22,38,0.04) 55%, rgba(11,22,38,0.65) 100%)',
          zIndex: 2,
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: 18,
          bottom: 16,
          zIndex: 3,
          padding: '6px 18px',
          borderRadius: 999,
          background: 'rgba(11, 22, 38, 0.86)',
          border: `1.5px solid ${theme.accent}88`,
          color: '#FFFFFF',
          fontSize: 21,
          fontWeight: 700,
        }}
      >
        ● {label}
      </div>
    </div>
  );
};

// 1) hero_chips — Huge centered 2-line headline + glowing full-width/grid chips pulsing in sequence
export const HeroChipsScene: React.FC<
  {data: HeroChipsData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration, imageSrc, emphasis, showMascot = false}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const chips = Array.isArray(data.chips) ? data.chips.slice(0, 4) : [];
  const windows = computeBlockWindows(chips.length, durationInFrames, fps, narration, chips);
  const hasImage = Boolean(imageSrc);

  const badgeEnter = spring({frame: Math.max(0, frame - 2), fps, config: {damping: 14, stiffness: 180}});

  return (
    <AnimatedSceneStage showMascot={showMascot} durationInFrames={durationInFrames}>
      {data.badge || emphasis ? (
        <div
          style={{
            alignSelf: 'center',
            opacity: badgeEnter,
            transform: `scale(${interpolate(badgeEnter, [0, 1], [0.82, 1])})`,
            padding: '10px 28px',
            borderRadius: 999,
            background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
            color: theme.badgeText,
            fontSize: 26,
            fontWeight: 800,
            marginBottom: 18,
            boxShadow: `0 0 28px ${theme.accent}55`,
          }}
        >
          ⚡ {emphasis || data.badge}
        </div>
      ) : null}

      <SplitHeroHeading
        title={data.headline}
        theme={theme}
        compact={hasImage}
        subtitle={data.subtitle}
      />

      {hasImage ? <NewsImageCard imageSrc={imageSrc} theme={theme} height={370} /> : null}

      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          gap: 16,
          width: '100%',
        }}
      >
        {chips.map((chip, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 10 - idx * 5),
            fps,
            config: {damping: 13, stiffness: 185},
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const isActive = focus > 0.35;
          const popScale = interpolate(focus, [0, 1], [0.97, 1.06]);
          const popY = interpolate(focus, [0, 1], [0, -8]);

          return (
            <div
              key={`${chip}-${idx}`}
              style={{
                opacity: s * interpolate(focus, [0, 1], [0.68, 1]),
                transform: `translateY(${interpolate(s, [0, 1], [24, 0]) + popY}px) scale(${interpolate(s, [0, 1], [0.9, 1]) * popScale})`,
                padding: '18px 30px',
                borderRadius: 22,
                background: isActive ? theme.cardActiveBg : theme.cardBg,
                border: `${isActive ? 3 : 2}px solid ${isActive ? theme.accent : theme.cardBorder}`,
                color: theme.textPrimary,
                fontSize: 32,
                fontWeight: 800,
                boxShadow: isActive
                  ? `0 16px 36px ${theme.accent}44, 0 0 24px ${theme.accent}33`
                  : '0 8px 22px rgba(0,0,0,0.22)',
              }}
            >
              <span style={{color: theme.headlineAccent, marginRight: 12}}>✦</span>
              {chip}
            </div>
          );
        })}
      </div>
    </AnimatedSceneStage>
  );
};

// 2) numbered_list — Huge centered 2-line headline + full-width stacked glowing step cards
export const NumberedListScene: React.FC<
  {data: NumberedListData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration, imageSrc, showMascot = false}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = Array.isArray(data.items) ? data.items.slice(0, 4) : [];
  const windows = computeBlockWindows(
    items.length,
    durationInFrames,
    fps,
    narration,
    items.map((it) => it.title)
  );
  const showImage = Boolean(imageSrc && items.length <= 2);
  const isDense = items.length >= 4 || showImage;

  return (
    <AnimatedSceneStage showMascot={showMascot} durationInFrames={durationInFrames}>
      <SplitHeroHeading title={data.title || 'ประเด็นสำคัญ'} theme={theme} compact={isDense} />
      {showImage ? <NewsImageCard imageSrc={imageSrc} theme={theme} height={280} /> : null}

      <div style={{display: 'flex', flexDirection: 'column', gap: isDense ? 16 : 22}}>
        {items.map((item, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 8 - idx * 6),
            fps,
            config: {damping: 14, stiffness: 175},
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const isHighlighted = focus > 0.35;
          const popScale = interpolate(focus, [0, 1], [0.97, 1.035]);
          const popY = interpolate(focus, [0, 1], [0, -5]);
          const accentColor = idx % 2 === 0 ? theme.accent : theme.headlineAccent;

          return (
            <div
              key={`${item.number}-${idx}`}
              style={{
                opacity: s * interpolate(focus, [0, 1], [0.55, 1]),
                transform: `translateY(${interpolate(s, [0, 1], [28, 0]) + popY}px) scale(${popScale})`,
                display: 'flex',
                alignItems: 'center',
                gap: 24,
                background: isHighlighted ? theme.cardActiveBg : theme.cardBg,
                border: `${isHighlighted ? 3 : 2}px solid ${isHighlighted ? accentColor : theme.cardBorder}`,
                borderRadius: 28,
                padding: isDense ? '20px 28px' : '26px 32px',
                boxShadow: isHighlighted
                  ? `0 18px 42px ${accentColor}38, 0 0 26px ${accentColor}26`
                  : '0 10px 26px rgba(0,0,0,0.24)',
              }}
            >
              <div
                style={{
                  minWidth: isDense ? 76 : 86,
                  height: isDense ? 76 : 86,
                  borderRadius: 22,
                  background: isHighlighted ? accentColor : theme.accentSoft,
                  border: `2px solid ${accentColor}`,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: isDense ? 36 : 42,
                  fontWeight: 800,
                  color: isHighlighted ? theme.badgeText : accentColor,
                  boxShadow: isHighlighted ? `0 0 24px ${accentColor}66` : 'none',
                }}
              >
                {item.number || String(idx + 1)}
              </div>
              <div style={{flex: 1}}>
                <div
                  style={{
                    fontSize: isDense ? 34 : 40,
                    fontWeight: 800,
                    color: isHighlighted ? accentColor : theme.textPrimary,
                    lineHeight: 1.24,
                  }}
                >
                  {item.title}
                </div>
                {item.desc ? (
                  <div
                    style={{
                      marginTop: 6,
                      fontSize: isDense ? 25 : 29,
                      fontWeight: 500,
                      color: isHighlighted ? theme.textPrimary : theme.textMuted,
                      lineHeight: 1.34,
                    }}
                  >
                    {item.desc}
                  </div>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
    </AnimatedSceneStage>
  );
};

// 3) vs_compare — Exact Mockup 1: Full-width stacked Amber (Old) + animated 1-2-3 pills + connector + Mint (New)
export const VsCompareScene: React.FC<
  {data: VsCompareData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration, emphasis, showMascot = false}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const total = Math.max(45, durationInFrames || 90);
  const windows = computeBlockWindows(2, total, fps, narration, [
    data.left_label || 'แบบเดิม',
    data.right_label || 'แบบใหม่',
  ]);
  const leftFocus = windows[0] ? getBlockFocus(frame, windows[0]) : 0;
  const rightFocus = windows[1] ? getBlockFocus(frame, windows[1]) : 0;
  const splitFrame = windows[1] ? windows[1][0] : Math.round(total * 0.48);

  const topEnter = spring({frame: Math.max(0, frame - 4), fps, config: {damping: 15, stiffness: 170}});
  const bottomEnter = spring({
    frame: Math.max(0, frame - 12),
    fps,
    config: {damping: 15, stiffness: 170},
  });
  const connectorEnter = spring({
    frame: Math.max(0, frame - Math.max(16, splitFrame - 10)),
    fps,
    config: {damping: 12, stiffness: 210},
  });

  const leftPoints = Array.isArray(data.left_points) ? data.left_points.slice(0, 3) : [];
  const rightPoints = Array.isArray(data.right_points) ? data.right_points.slice(0, 3) : [];

  const oldAccent = '#F59E0B';
  const newAccent = theme.accent;
  const arrowBounce = Math.sin(frame * 0.25) * 4;

  // Compact pill timing inside first half of scene
  const pillSpan = Math.max(12, splitFrame - 14);
  const pillStep = pillSpan / Math.max(1, leftPoints.length);

  return (
    <AnimatedSceneStage showMascot={showMascot} durationInFrames={durationInFrames}>
      <SplitHeroHeading title={data.title || 'เปรียบเทียบความต่าง'} theme={theme} />

      <div style={{display: 'flex', flexDirection: 'column', gap: 22, width: '100%'}}>
        {/* TOP FULL-WIDTH CARD (Old / Traditional) */}
        <div
          style={{
            opacity: topEnter * interpolate(leftFocus, [0, 1], [0.76, 1]),
            transform: `translateY(${interpolate(topEnter, [0, 1], [28, 0])}px) scale(${interpolate(leftFocus, [0, 1], [0.98, 1.025])})`,
            background: theme.isLight ? 'rgba(255, 251, 235, 0.96)' : 'rgba(17, 27, 46, 0.92)',
            border: `${leftFocus > 0.35 ? 3.5 : 2.5}px solid ${oldAccent}`,
            borderRadius: 30,
            padding: '28px 34px',
            display: 'flex',
            alignItems: 'center',
            gap: 28,
            boxShadow:
              leftFocus > 0.35
                ? `0 18px 46px ${oldAccent}42, 0 0 28px ${oldAccent}30`
                : `0 10px 28px ${oldAccent}22`,
          }}
        >
          <div
            style={{
              minWidth: 92,
              height: 92,
              borderRadius: 24,
              background: oldAccent,
              color: '#FFFFFF',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: 48,
              fontWeight: 800,
              boxShadow: `0 0 24px ${oldAccent}77`,
            }}
          >
            ✕
          </div>
          <div style={{flex: 1}}>
            <div style={{fontSize: 44, fontWeight: 800, color: oldAccent, lineHeight: 1.18}}>
              {data.left_label || 'แบบเดิม'}
            </div>
            <div
              style={{
                marginTop: 8,
                fontSize: 30,
                fontWeight: 600,
                color: theme.textPrimary,
                lineHeight: 1.32,
              }}
            >
              {leftPoints.slice(0, 2).join(' • ') || 'มีข้อจำกัดและต้นทุนสูง'}
            </div>
          </div>
        </div>

        {/* MIDDLE BEAT-SYNCED PAIN-POINT PILLS (1, 2, 3 popping in one by one!) */}
        {leftPoints.length > 0 ? (
          <div
            style={{
              display: 'flex',
              justifyContent: 'center',
              gap: 14,
              width: '100%',
              flexWrap: 'nowrap',
            }}
          >
            {leftPoints.map((pt, idx) => {
              const pillStart = Math.round(8 + idx * pillStep);
              const pop = spring({
                frame: Math.max(0, frame - pillStart),
                fps,
                config: {damping: 12, stiffness: 220},
              });
              const shortLabel = pt.length > 14 ? `${pt.slice(0, 13)}…` : pt;
              return (
                <div
                  key={`${pt}-${idx}`}
                  style={{
                    flex: 1,
                    opacity: pop,
                    transform: `translateY(${interpolate(pop, [0, 1], [18, 0])}px) scale(${interpolate(pop, [0, 1], [0.8, 1])})`,
                    background: theme.isLight ? 'rgba(255,255,255,0.92)' : 'rgba(20, 30, 48, 0.92)',
                    border: `2px solid ${oldAccent}66`,
                    borderRadius: 20,
                    padding: '14px 16px',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    gap: 10,
                    boxShadow: '0 8px 20px rgba(0,0,0,0.22)',
                  }}
                >
                  <span
                    style={{
                      minWidth: 34,
                      height: 34,
                      borderRadius: 10,
                      background: oldAccent,
                      color: '#111827',
                      fontSize: 22,
                      fontWeight: 800,
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                  >
                    {idx + 1}
                  </span>
                  <span
                    style={{
                      fontSize: 25,
                      fontWeight: 700,
                      color: theme.textPrimary,
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                    }}
                  >
                    {shortLabel}
                  </span>
                </div>
              );
            })}
          </div>
        ) : null}

        {/* ANIMATED CONNECTOR PILL + ARROW */}
        <div
          style={{
            alignSelf: 'center',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            opacity: connectorEnter,
            transform: `scale(${interpolate(connectorEnter, [0, 1], [0.75, 1])})`,
          }}
        >
          <div
            style={{
              padding: '10px 30px',
              borderRadius: 999,
              background: theme.isLight ? 'rgba(15, 23, 42, 0.9)' : 'rgba(15, 36, 44, 0.96)',
              border: `2.5px solid ${newAccent}`,
              color: newAccent,
              fontSize: 26,
              fontWeight: 800,
              boxShadow: `0 0 24px ${newAccent}55`,
            }}
          >
            ⚡ {emphasis || `อัปเกรดสู่ ${data.right_label || 'แบบใหม่'}`}
          </div>
          <div
            style={{
              marginTop: 2,
              fontSize: 28,
              fontWeight: 800,
              color: newAccent,
              transform: `translateY(${arrowBounce}px)`,
              lineHeight: 1,
            }}
          >
            ↓
          </div>
        </div>

        {/* BOTTOM FULL-WIDTH CARD (New / AI Solution) */}
        <div
          style={{
            opacity: bottomEnter * interpolate(rightFocus, [0, 1], [0.76, 1]),
            transform: `translateY(${interpolate(bottomEnter, [0, 1], [28, 0])}px) scale(${interpolate(rightFocus, [0, 1], [0.98, 1.03])})`,
            background: theme.cardActiveBg,
            border: `${rightFocus > 0.35 ? 3.5 : 2.5}px solid ${newAccent}`,
            borderRadius: 30,
            padding: '30px 34px',
            display: 'flex',
            alignItems: 'center',
            gap: 28,
            boxShadow:
              rightFocus > 0.35
                ? `0 22px 54px ${newAccent}4A, 0 0 36px ${newAccent}36`
                : `0 14px 36px ${newAccent}24`,
          }}
        >
          <div
            style={{
              minWidth: 92,
              height: 92,
              borderRadius: 24,
              background: newAccent,
              color: theme.badgeText,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: 50,
              fontWeight: 800,
              boxShadow: `0 0 26px ${newAccent}88`,
            }}
          >
            ✓
          </div>
          <div style={{flex: 1}}>
            <div style={{fontSize: 44, fontWeight: 800, color: newAccent, lineHeight: 1.18}}>
              {data.right_label || 'แบบใหม่ (AI)'}
            </div>
            <div
              style={{
                marginTop: 8,
                fontSize: 31,
                fontWeight: 700,
                color: theme.textPrimary,
                lineHeight: 1.34,
              }}
            >
              {rightPoints.join(' • ') || 'ทำงานเร็วขึ้นและลดต้นทุน'}
            </div>
          </div>
        </div>
      </div>
    </AnimatedSceneStage>
  );
};

// Monotonic count-up helper (handles integers, decimals, commas, and prefixes like $)
function animateStatValue(rawValue: string, progress: number): string {
  const clamped = Math.max(0, Math.min(1, progress));
  const match = rawValue.trim().match(/^([^\d]*)(\d[\d,]*(?:\.\d+)?)(.*)$/);
  if (!match) return rawValue;
  const prefix = match[1] || '';
  const numStr = match[2];
  const suffix = match[3] || '';
  const hasComma = numStr.includes(',');
  const hasDecimal = numStr.includes('.');
  const target = parseFloat(numStr.replace(/,/g, ''));
  if (Number.isNaN(target)) return rawValue;
  const current = clamped >= 0.999 ? target : target * clamped;
  let formatted = hasDecimal ? current.toFixed(1) : String(Math.round(current));
  if (hasComma) {
    formatted = Number(formatted).toLocaleString('en-US');
  }
  return `${prefix}${formatted}${suffix}`;
}

const STAT_ICONS = ['⚡', '⏱', '📈'];
const SEGMENT_COUNT = 22;

// 4) stat_bars — Exact Mockup 2: Big metric cards with huge numbers + 22-block Segmented Progress Bar
export const StatBarsScene: React.FC<
  {data: StatBarsData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration, showMascot = false}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const stats = Array.isArray(data.stats) ? data.stats.slice(0, 3) : [];
  const windows = computeBlockWindows(
    stats.length,
    durationInFrames,
    fps,
    narration,
    stats.map((st) => st.label)
  );

  // Average or primary percent for the bottom segmented progress bar
  const primaryPercent =
    stats.length > 0
      ? Math.max(
          20,
          Math.min(
            100,
            Math.round(
              stats.reduce((sum, s) => sum + (Number(s.percent) || 78), 0) / stats.length
            )
          )
        )
      : 80;

  const segProgress = interpolate(frame, [14, 48], [0, primaryPercent / 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const filledSegments = Math.round(segProgress * SEGMENT_COUNT);
  const segLabel = stats[stats.length - 1]?.note || 'ประสิทธิภาพที่เพิ่มขึ้น';

  return (
    <AnimatedSceneStage showMascot={showMascot} durationInFrames={durationInFrames}>
      <SplitHeroHeading
        title={data.title || 'ตัวเลขที่น่าจับตา'}
        theme={theme}
        compact={stats.length >= 3}
      />

      <div style={{display: 'flex', flexDirection: 'column', gap: 22, width: '100%'}}>
        {stats.map((stat, idx) => {
          const cardStart = 5 + idx * 8;
          const cardEnter = spring({
            frame: Math.max(0, frame - cardStart),
            fps,
            config: {damping: 16, stiffness: 165},
          });
          const growthProgress = interpolate(frame, [cardStart, cardStart + 28], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.out(Easing.cubic),
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const isHighlighted = focus > 0.35;
          const cardAccent = idx % 2 === 0 ? theme.accent : theme.headlineAccent;
          const pct = Math.max(5, Math.min(100, Number(stat.percent) || 78));

          return (
            <div
              key={`${stat.label}-${idx}`}
              style={{
                opacity: cardEnter * interpolate(focus, [0, 1], [0.72, 1]),
                transform: `translateY(${interpolate(cardEnter, [0, 1], [28, 0]) + interpolate(focus, [0, 1], [0, -6])}px) scale(${interpolate(focus, [0, 1], [0.98, 1.03])})`,
                background: isHighlighted ? theme.cardActiveBg : theme.cardBg,
                border: `${isHighlighted ? 3.5 : 2.5}px solid ${cardAccent}`,
                borderRadius: 28,
                padding: stats.length >= 3 ? '22px 28px' : '28px 32px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 20,
                boxShadow: isHighlighted
                  ? `0 18px 44px ${cardAccent}3E, 0 0 28px ${cardAccent}2A`
                  : `0 10px 26px ${cardAccent}18`,
              }}
            >
              <div style={{display: 'flex', alignItems: 'center', gap: 22, flex: 1, minWidth: 0}}>
                <div
                  style={{
                    minWidth: stats.length >= 3 ? 74 : 84,
                    height: stats.length >= 3 ? 74 : 84,
                    borderRadius: 22,
                    background: cardAccent,
                    color: theme.badgeText,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: stats.length >= 3 ? 38 : 42,
                    boxShadow: `0 0 22px ${cardAccent}66`,
                  }}
                >
                  {STAT_ICONS[idx % STAT_ICONS.length]}
                </div>
                <div style={{minWidth: 0}}>
                  <div
                    style={{
                      fontSize: stats.length >= 3 ? 34 : 38,
                      fontWeight: 800,
                      color: idx % 2 === 0 ? theme.textPrimary : cardAccent,
                      lineHeight: 1.2,
                    }}
                  >
                    {stat.label}
                  </div>
                  {stat.note ? (
                    <div
                      style={{
                        marginTop: 4,
                        fontSize: 24,
                        fontWeight: 500,
                        color: theme.textMuted,
                        lineHeight: 1.3,
                      }}
                    >
                      {stat.note}
                    </div>
                  ) : null}
                </div>
              </div>

              <div
                style={{
                  fontSize: stats.length >= 3 ? 56 : 66,
                  fontWeight: 800,
                  color: cardAccent,
                  whiteSpace: 'nowrap',
                  textShadow: theme.isLight ? 'none' : `0 0 28px ${cardAccent}55`,
                }}
              >
                {animateStatValue(String(stat.value || `${pct}%`), growthProgress)}
              </div>
            </div>
          );
        })}

        {/* SEGMENTED ANIMATED PROGRESS BAR (Inspired by Mockup 2 & Reference Limit Bar) */}
        <div style={{marginTop: 8, width: '100%'}}>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: 14,
            }}
          >
            <span style={{fontSize: 30, fontWeight: 700, color: theme.textPrimary}}>
              {segLabel}
            </span>
            <span style={{fontSize: 28, fontWeight: 800, color: theme.headlineAccent}}>
              {Math.round(segProgress * 100)}%
            </span>
          </div>
          <div
            style={{
              display: 'flex',
              gap: 8,
              padding: '12px 14px',
              borderRadius: 20,
              background: theme.isLight ? 'rgba(15,23,42,0.08)' : 'rgba(15, 23, 42, 0.85)',
              border: `2px solid ${theme.cardBorder}`,
            }}
          >
            {Array.from({length: SEGMENT_COUNT}, (_, segIdx) => {
              const isFilled = segIdx < filledSegments;
              const ratio = segIdx / (SEGMENT_COUNT - 1);
              const blockColor =
                ratio < 0.55 ? theme.accent : ratio < 0.78 ? '#A3E635' : theme.headlineAccent;
              return (
                <div
                  key={segIdx}
                  style={{
                    flex: 1,
                    height: 44,
                    borderRadius: 8,
                    background: isFilled
                      ? blockColor
                      : theme.isLight
                        ? 'rgba(15,23,42,0.12)'
                        : 'rgba(255,255,255,0.10)',
                    boxShadow: isFilled ? `0 0 12px ${blockColor}66` : 'none',
                  }}
                />
              );
            })}
          </div>
        </div>
      </div>
    </AnimatedSceneStage>
  );
};

// 5) checklist — Exact Mockup 3: Interactive Verdict Reveal Cards (? flips to glowing answer pill!)
export const ChecklistScene: React.FC<
  {data: ChecklistData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration, showMascot = false}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = Array.isArray(data.items) ? data.items.slice(0, 3) : [];
  const windows = computeBlockWindows(
    items.length,
    durationInFrames,
    fps,
    narration,
    items.map((it) => it.title)
  );
  const isDense = items.length >= 3;

  return (
    <AnimatedSceneStage showMascot={showMascot} durationInFrames={durationInFrames}>
      <SplitHeroHeading
        title={data.title || 'สรุปประเด็นสำคัญ'}
        theme={theme}
        compact={isDense}
      />

      <div style={{display: 'flex', flexDirection: 'column', gap: isDense ? 20 : 28, width: '100%'}}>
        {items.map((item, idx) => {
          const cardEnter = spring({
            frame: Math.max(0, frame - 6 - idx * 6),
            fps,
            config: {damping: 15, stiffness: 170},
          });

          const revealFrame = windows[idx] ? Math.round(windows[idx][0]) : 12 + idx * 24;
          const isRevealed = frame >= revealFrame;
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const isHighlighted = focus > 0.35;

          const revealPop = spring({
            frame: Math.max(0, frame - revealFrame),
            fps,
            config: {damping: 12, stiffness: 230},
          });

          const pillColor = idx % 2 === 0 ? theme.accent : theme.headlineAccent;
          const badgeLabel = item.desc ? item.desc : '✓ ยืนยันแล้ว';

          return (
            <div
              key={`${item.title}-${idx}`}
              style={{
                opacity: cardEnter * (isRevealed ? (isHighlighted ? 1 : 0.85) : 0.52),
                transform: `translateY(${interpolate(cardEnter, [0, 1], [26, 0]) + (isHighlighted ? -6 : 0)}px) scale(${isHighlighted ? 1.03 : 0.985})`,
                background: isRevealed ? theme.cardActiveBg : theme.cardBg,
                border: `${isHighlighted ? 3.5 : 2}px solid ${isHighlighted ? pillColor : isRevealed ? `${pillColor}88` : theme.cardBorder}`,
                borderRadius: 30,
                padding: isDense ? '26px 32px' : '36px 38px',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                textAlign: 'center',
                gap: 18,
                boxShadow: isHighlighted
                  ? `0 20px 48px ${pillColor}38, 0 0 32px ${pillColor}24`
                  : '0 10px 26px rgba(0,0,0,0.22)',
              }}
            >
              <div
                style={{
                  fontSize: isDense ? 38 : 44,
                  fontWeight: 800,
                  color: isRevealed ? theme.textPrimary : theme.textMuted,
                  lineHeight: 1.24,
                }}
              >
                {item.title}
              </div>

              {/* Verdict pill: starts as "?" then snaps/flips into glowing solid answer badge */}
              {isRevealed ? (
                <div
                  style={{
                    padding: '12px 34px',
                    borderRadius: 999,
                    background: pillColor,
                    color: theme.badgeText,
                    fontSize: isDense ? 28 : 32,
                    fontWeight: 800,
                    transform: `scale(${interpolate(revealPop, [0, 1], [0.65, 1])})`,
                    boxShadow: `0 8px 28px ${pillColor}77`,
                  }}
                >
                  {badgeLabel}
                </div>
              ) : (
                <div
                  style={{
                    minWidth: 120,
                    padding: '10px 32px',
                    borderRadius: 999,
                    background: theme.isLight ? 'rgba(15,23,42,0.1)' : 'rgba(255,255,255,0.08)',
                    border: `2px solid ${theme.cardBorder}`,
                    color: theme.textMuted,
                    fontSize: 32,
                    fontWeight: 800,
                  }}
                >
                  ?
                </div>
              )}
            </div>
          );
        })}
      </div>
    </AnimatedSceneStage>
  );
};

// 6) quote_card — Bold centered glowing key takeaway card
export const QuoteCardScene: React.FC<
  {data: QuoteCardData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, imageSrc, emphasis, showMascot = false}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame: Math.max(0, frame - 4), fps, config: {damping: 14, stiffness: 150}});
  const pulseScale = 1 + Math.sin((frame / Math.max(1, fps)) * Math.PI * 1.4) * 0.01;
  const hasImage = Boolean(imageSrc);

  return (
    <AnimatedSceneStage showMascot={showMascot} durationInFrames={durationInFrames}>
      {hasImage ? <NewsImageCard imageSrc={imageSrc} theme={theme} height={360} /> : null}

      <div
        style={{
          opacity: s,
          transform: `scale(${interpolate(s, [0, 1], [0.9, 1]) * pulseScale})`,
          background: theme.cardActiveBg,
          border: `3px solid ${theme.accent}`,
          borderRadius: 34,
          padding: hasImage ? '36px 40px' : '56px 46px',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          textAlign: 'center',
          boxShadow: `0 24px 60px ${theme.accent}36, 0 0 36px ${theme.accent}24`,
        }}
      >
        <div
          style={{
            display: 'inline-block',
            padding: '10px 28px',
            borderRadius: 999,
            background: theme.accent,
            color: theme.badgeText,
            fontSize: 25,
            fontWeight: 800,
            letterSpacing: '0.06em',
            marginBottom: hasImage ? 20 : 30,
            boxShadow: `0 0 24px ${theme.accent}66`,
          }}
        >
          {emphasis || data.tag || 'KEY TAKEAWAY'}
        </div>

        <div
          style={{
            fontSize: hasImage ? 44 : 52,
            fontWeight: 800,
            lineHeight: 1.34,
            color: theme.textPrimary,
            marginBottom: hasImage ? 22 : 34,
          }}
        >
          “{data.quote}”
        </div>

        {data.author ? (
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 16,
              fontSize: 28,
              fontWeight: 700,
              color: theme.headlineAccent,
            }}
          >
            <span
              style={{
                width: 44,
                height: 4,
                borderRadius: 999,
                background: theme.headlineAccent,
              }}
            />
            {data.author}
          </div>
        ) : null}
      </div>
    </AnimatedSceneStage>
  );
};
