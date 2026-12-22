import React from 'react';
import {Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {THEME_COLORS} from '../theme';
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
 * Safe layout container that:
 * - Preserves right-side safe zone (100px) for TikTok/Reels/Shorts action buttons
 * - Preserves bottom safe zone above SubtitleBar AND above MushroomMascot (when visible)
 *   so text/cards never overlap the mascot character.
 */
function getSafeContainerStyle(showMascot = true): React.CSSProperties {
  return {
    position: 'absolute',
    top: 152,
    left: 56,
    right: 100,
    bottom: showMascot ? 476 : 272,
    display: 'flex',
    flexDirection: 'column',
    justifyContent: 'center',
    fontFamily: FONT_FAMILY,
  };
}

const THAI_NUM_WORDS = [
  ['หนึ่ง', 'ข้อแรก', '1'],
  ['สอง', 'ข้อสอง', '2'],
  ['สาม', 'ข้อสาม', '3'],
  ['สี่', 'ข้อสี่', '4'],
];

/**
 * Compute per-block speaking focus windows (sub-beats) so whichever block is currently
 * being narrated smoothly pops up and glows while non-active blocks gently recede.
 */
function computeBlockWindows(
  count: number,
  durationInFrames: number,
  fps: number,
  narration = '',
  cueHints: string[] = []
): Array<[number, number]> {
  if (count <= 0) return [];
  const total = Math.max(45, durationInFrames || 90);
  const startFrame = Math.min(16, Math.round(fps * 0.4));
  const endFrame = Math.max(startFrame + count * 10, total - Math.round(fps * 0.3));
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
      const ratioStart = idx === 0 ? Math.min(0.16, offset / len) : offset / len;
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

const EmphasisPill: React.FC<{text?: string; theme: ThemePalette}> = ({text, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  if (!text || !text.trim()) return null;

  const pop = spring({
    frame: Math.max(0, frame - 6),
    fps,
    config: {damping: 13, stiffness: 190},
  });

  return (
    <div
      style={{
        alignSelf: 'flex-start',
        display: 'inline-flex',
        alignItems: 'center',
        gap: 10,
        padding: '8px 22px',
        borderRadius: 999,
        background: `linear-gradient(90deg, ${THEME_COLORS.primary}, ${theme.accent})`,
        color: '#FFFFFF',
        fontSize: 24,
        fontWeight: 800,
        letterSpacing: '0.02em',
        marginBottom: 16,
        opacity: pop,
        transform: `translateY(${interpolate(pop, [0, 1], [14, 0])}px) scale(${interpolate(pop, [0, 1], [0.88, 1])})`,
        boxShadow: `0 8px 24px ${THEME_COLORS.primary}55`,
      }}
    >
      <span>⚡</span>
      <span>{text.trim()}</span>
    </div>
  );
};

const SubBeatStrip: React.FC<{
  count: number;
  activeIndex: number;
  theme: ThemePalette;
}> = ({count, activeIndex, theme}) => {
  if (count <= 1) return null;
  return (
    <div style={{display: 'flex', gap: 10, marginBottom: 18, width: '100%'}}>
      {Array.from({length: count}, (_, idx) => {
        const isCurrent = idx === activeIndex;
        const isPast = idx < activeIndex;
        return (
          <div
            key={idx}
            style={{
              flex: isCurrent ? 2 : 1,
              height: 7,
              borderRadius: 999,
              background: isCurrent
                ? `linear-gradient(90deg, ${theme.accent}, ${THEME_COLORS.primary})`
                : isPast
                  ? `${theme.accent}77`
                  : 'rgba(255,255,255,0.14)',
              boxShadow: isCurrent ? `0 0 14px ${theme.accent}88` : 'none',
            }}
          />
        );
      })}
    </div>
  );
};

const NewsImageCard: React.FC<{
  imageSrc?: string | null;
  theme: ThemePalette;
  height?: number;
  label?: string;
}> = ({imageSrc, theme, height = 270, label = 'ภาพประกอบข่าว'}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  if (!imageSrc) return null;

  const enter = spring({frame, fps, config: {damping: 16, stiffness: 140}});
  const kenBurns = interpolate(frame, [0, 180], [1.0, 1.08], {
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        width: '100%',
        height,
        borderRadius: 24,
        overflow: 'hidden',
        position: 'relative',
        marginBottom: 20,
        border: `2px solid ${theme.accent}88`,
        boxShadow: `0 16px 38px rgba(0, 0, 0, 0.5), 0 0 24px ${theme.accent}24`,
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [20, 0])}px) scale(${interpolate(enter, [0, 1], [0.95, 1])})`,
      }}
    >
      {/* Subtle mock browser/live-feed top bar */}
      <div
        style={{
          position: 'absolute',
          top: 12,
          left: 16,
          zIndex: 3,
          display: 'flex',
          alignItems: 'center',
          gap: 7,
          padding: '6px 12px',
          borderRadius: 999,
          background: 'rgba(11, 22, 38, 0.78)',
          border: '1px solid rgba(255,255,255,0.14)',
        }}
      >
        <span style={{width: 9, height: 9, borderRadius: '50%', background: THEME_COLORS.primary}} />
        <span style={{width: 9, height: 9, borderRadius: '50%', background: '#FACC15'}} />
        <span style={{width: 9, height: 9, borderRadius: '50%', background: THEME_COLORS.accent}} />
      </div>

      <Img
        src={staticFile(imageSrc)}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          transform: `scale(${kenBurns})`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'linear-gradient(180deg, rgba(11,22,38,0.12) 0%, rgba(11,22,38,0.04) 55%, rgba(11,22,38,0.62) 100%)',
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: 16,
          bottom: 14,
          padding: '5px 15px',
          borderRadius: 999,
          background: 'rgba(11, 22, 38, 0.82)',
          border: `1.5px solid ${theme.accent}77`,
          color: theme.textPrimary,
          fontSize: 19,
          fontWeight: 700,
        }}
      >
        ● {label}
      </div>
    </div>
  );
};

const SceneHeading: React.FC<{title: string; theme: ThemePalette; compact?: boolean}> = ({
  title,
  theme,
  compact = false,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame, fps, config: {damping: 16, stiffness: 150}});

  return (
    <div
      style={{
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [20, 0])}px)`,
        marginBottom: compact ? 18 : 28,
      }}
    >
      <div
        style={{
          width: 88,
          height: 7,
          borderRadius: 999,
          background: `linear-gradient(90deg, ${theme.accent}, ${THEME_COLORS.primary})`,
          marginBottom: 12,
        }}
      />
      <div
        style={{
          fontSize: compact ? 42 : 48,
          fontWeight: 800,
          lineHeight: 1.26,
          color: theme.textPrimary,
        }}
      >
        {title}
      </div>
    </div>
  );
};

// 1) hero_chips
export const HeroChipsScene: React.FC<
  {data: HeroChipsData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration, imageSrc, emphasis, showMascot = true}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const headSpring = spring({frame, fps, config: {damping: 15, stiffness: 130}});

  const chips = Array.isArray(data.chips) ? data.chips.slice(0, 4) : [];
  const windows = computeBlockWindows(chips.length, durationInFrames, fps, narration, chips);
  const activeIdx = Math.max(
    0,
    windows.findIndex((w) => getBlockFocus(frame, w) > 0.35)
  );
  const hasImage = Boolean(imageSrc);

  return (
    <div style={{...getSafeContainerStyle(showMascot), alignItems: 'flex-start'}}>
      <NewsImageCard imageSrc={imageSrc} theme={theme} height={290} />
      <EmphasisPill text={emphasis} theme={theme} />

      {data.badge ? (
        <div
          style={{
            opacity: headSpring,
            transform: `scale(${interpolate(headSpring, [0, 1], [0.88, 1])})`,
            padding: '9px 24px',
            borderRadius: 999,
            background: theme.accent,
            color: theme.badgeText,
            fontSize: 24,
            fontWeight: 800,
            marginBottom: hasImage ? 14 : 22,
            boxShadow: `0 0 24px ${theme.accent}66`,
          }}
        >
          {data.badge}
        </div>
      ) : null}

      <div
        style={{
          opacity: headSpring,
          transform: `translateY(${interpolate(headSpring, [0, 1], [28, 0])}px)`,
          fontSize: hasImage ? 48 : 58,
          fontWeight: 800,
          lineHeight: 1.25,
          color: theme.textPrimary,
          marginBottom: hasImage ? 14 : 22,
        }}
      >
        {data.headline}
      </div>

      {data.subtitle ? (
        <div
          style={{
            opacity: headSpring,
            fontSize: hasImage ? 27 : 31,
            fontWeight: 500,
            lineHeight: 1.4,
            color: theme.textMuted,
            marginBottom: hasImage ? 20 : 30,
          }}
        >
          {data.subtitle}
        </div>
      ) : null}

      <SubBeatStrip count={chips.length} activeIndex={activeIdx} theme={theme} />

      <div style={{display: 'flex', flexWrap: 'wrap', gap: 14, width: '100%'}}>
        {chips.map((chip, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 8 - idx * 5),
            fps,
            config: {damping: 14, stiffness: 165},
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const popScale = interpolate(focus, [0, 1], [0.96, 1.07]);
          const popY = interpolate(focus, [0, 1], [0, -7]);

          return (
            <div
              key={`${chip}-${idx}`}
              style={{
                opacity: s * interpolate(focus, [0, 1], [0.72, 1]),
                transform: `translateY(${interpolate(s, [0, 1], [24, 0]) + popY}px) scale(${interpolate(s, [0, 1], [0.9, 1]) * popScale})`,
                padding: '14px 26px',
                borderRadius: 18,
                background: focus > 0.4 ? theme.accentSoft : theme.cardBg,
                border: `${focus > 0.4 ? 3 : 2}px solid ${focus > 0.4 ? theme.accent : theme.cardBorder}`,
                color: theme.textPrimary,
                fontSize: 28,
                fontWeight: 700,
                boxShadow:
                  focus > 0.4
                    ? `0 14px 32px ${theme.accent}44`
                    : '0 8px 22px rgba(0,0,0,0.28)',
              }}
            >
              <span style={{color: theme.accent, marginRight: 10}}>✦</span>
              {chip}
            </div>
          );
        })}
      </div>
    </div>
  );
};

// 2) numbered_list
export const NumberedListScene: React.FC<
  {data: NumberedListData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration, imageSrc, emphasis, showMascot = true}) => {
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
  const activeIdx = Math.max(
    0,
    windows.findIndex((w) => getBlockFocus(frame, w) > 0.35)
  );
  const showImage = Boolean(imageSrc && items.length <= 3);
  const isDense = items.length >= 4 || showImage;

  return (
    <div style={getSafeContainerStyle(showMascot)}>
      {showImage ? <NewsImageCard imageSrc={imageSrc} theme={theme} height={190} /> : null}
      <EmphasisPill text={emphasis} theme={theme} />
      <SceneHeading title={data.title || 'ประเด็นสำคัญ'} theme={theme} compact={isDense} />
      <SubBeatStrip count={items.length} activeIndex={activeIdx} theme={theme} />

      <div style={{display: 'flex', flexDirection: 'column', gap: isDense ? 14 : 18}}>
        {items.map((item, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 5 - idx * 5),
            fps,
            config: {damping: 15, stiffness: 155},
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const popScale = interpolate(focus, [0, 1], [0.97, 1.04]);
          const popX = interpolate(focus, [0, 1], [0, 12]);
          const popY = interpolate(focus, [0, 1], [0, -3]);
          const isHighlighted = focus > 0.35;

          return (
            <div
              key={`${item.number}-${idx}`}
              style={{
                opacity: s * interpolate(focus, [0, 1], [0.54, 1]),
                transform: `translateX(${interpolate(s, [0, 1], [-56, 0]) + popX}px) translateY(${popY}px) scale(${popScale})`,
                transformOrigin: 'left center',
                display: 'flex',
                alignItems: 'center',
                gap: 20,
                background: isHighlighted ? 'rgba(16, 32, 58, 0.96)' : theme.cardBg,
                border: `${isHighlighted ? 3 : 2}px solid ${isHighlighted ? theme.accent : theme.cardBorder}`,
                borderRadius: 24,
                padding: isDense ? '16px 24px' : '20px 26px',
                boxShadow: isHighlighted
                  ? `0 16px 38px ${theme.accent}3A, 0 0 0 2px ${theme.accent}44`
                  : '0 10px 26px rgba(0,0,0,0.26)',
              }}
            >
              <div
                style={{
                  minWidth: isDense ? 66 : 74,
                  height: isDense ? 66 : 74,
                  borderRadius: 20,
                  background: isHighlighted ? theme.accent : theme.accentSoft,
                  border: `2px solid ${theme.accent}`,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: isDense ? 30 : 34,
                  fontWeight: 800,
                  color: isHighlighted ? theme.badgeText : theme.accent,
                }}
              >
                {item.number || String(idx + 1).padStart(2, '0')}
              </div>
              <div style={{flex: 1}}>
                <div
                  style={{
                    fontSize: isDense ? 30 : 33,
                    fontWeight: 800,
                    color: theme.textPrimary,
                    lineHeight: 1.28,
                  }}
                >
                  {item.title}
                </div>
                {item.desc ? (
                  <div
                    style={{
                      marginTop: 4,
                      fontSize: isDense ? 23 : 25,
                      fontWeight: 400,
                      color: isHighlighted ? theme.textPrimary : theme.textMuted,
                      lineHeight: 1.35,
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
    </div>
  );
};

// 3) vs_compare (fullscreen — mascot hidden)
export const VsCompareScene: React.FC<
  {data: VsCompareData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration, emphasis, showMascot = false}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const leftSpring = spring({frame: Math.max(0, frame - 6), fps, config: {damping: 15, stiffness: 140}});
  const rightSpring = spring({frame: Math.max(0, frame - 14), fps, config: {damping: 15, stiffness: 140}});
  const windows = computeBlockWindows(2, durationInFrames, fps, narration, [
    data.left_label || 'แบบเดิม',
    data.right_label || 'แบบใหม่',
  ]);
  const leftFocus = windows[0] ? getBlockFocus(frame, windows[0]) : 0;
  const rightFocus = windows[1] ? getBlockFocus(frame, windows[1]) : 0;
  const activeIdx = rightFocus > leftFocus ? 1 : 0;

  const leftPoints = Array.isArray(data.left_points) ? data.left_points.slice(0, 3) : [];
  const rightPoints = Array.isArray(data.right_points) ? data.right_points.slice(0, 3) : [];

  return (
    <div style={getSafeContainerStyle(showMascot)}>
      <EmphasisPill text={emphasis} theme={theme} />
      <SceneHeading title={data.title || 'เปรียบเทียบความต่าง'} theme={theme} />
      <SubBeatStrip count={2} activeIndex={activeIdx} theme={theme} />

      <div style={{display: 'flex', gap: 22, alignItems: 'stretch'}}>
        {/* Left column (Old) */}
        <div
          style={{
            flex: 1,
            opacity: leftSpring * interpolate(leftFocus, [0, 1], [0.62, 1]),
            transform: `translateY(${interpolate(leftSpring, [0, 1], [36, 0]) + interpolate(leftFocus, [0, 1], [0, -10])}px) scale(${interpolate(leftFocus, [0, 1], [0.97, 1.035])})`,
            background: 'rgba(30, 18, 28, 0.86)',
            border: `${leftFocus > 0.35 ? 3 : 2}px solid ${leftFocus > 0.35 ? theme.danger : `${theme.danger}66`}`,
            borderRadius: 26,
            padding: '28px 24px',
            display: 'flex',
            flexDirection: 'column',
            gap: 18,
            boxShadow: leftFocus > 0.35 ? `0 20px 44px ${theme.danger}33` : 'none',
          }}
        >
          <div
            style={{
              alignSelf: 'flex-start',
              padding: '9px 22px',
              borderRadius: 999,
              background: `${theme.danger}26`,
              color: theme.danger,
              fontSize: 28,
              fontWeight: 800,
            }}
          >
            ✕ {data.left_label || 'แบบเดิม'}
          </div>
          {leftPoints.map((pt, idx) => (
            <div
              key={idx}
              style={{
                fontSize: 28,
                fontWeight: 600,
                lineHeight: 1.38,
                color: leftFocus > 0.35 ? theme.textPrimary : theme.textMuted,
                paddingTop: 12,
                borderTop: '1px solid rgba(255,255,255,0.08)',
              }}
            >
              • {pt}
            </div>
          ))}
        </div>

        {/* Right column (New) */}
        <div
          style={{
            flex: 1,
            opacity: rightSpring * interpolate(rightFocus, [0, 1], [0.62, 1]),
            transform: `translateY(${interpolate(rightSpring, [0, 1], [36, 0]) + interpolate(rightFocus, [0, 1], [0, -10])}px) scale(${interpolate(rightFocus, [0, 1], [0.97, 1.035])})`,
            background: theme.cardBg,
            border: `${rightFocus > 0.35 ? 3.5 : 2.5}px solid ${theme.accent}`,
            borderRadius: 26,
            padding: '28px 24px',
            display: 'flex',
            flexDirection: 'column',
            gap: 18,
            boxShadow:
              rightFocus > 0.35
                ? `0 22px 52px ${theme.accent}44`
                : `0 18px 42px ${theme.accent}24`,
          }}
        >
          <div
            style={{
              alignSelf: 'flex-start',
              padding: '9px 22px',
              borderRadius: 999,
              background: theme.accent,
              color: theme.badgeText,
              fontSize: 28,
              fontWeight: 800,
            }}
          >
            ✓ {data.right_label || 'แบบใหม่'}
          </div>
          {rightPoints.map((pt, idx) => (
            <div
              key={idx}
              style={{
                fontSize: 28,
                fontWeight: 700,
                lineHeight: 1.38,
                color: theme.textPrimary,
                paddingTop: 12,
                borderTop: '1px solid rgba(255,255,255,0.12)',
              }}
            >
              • {pt}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

// Helper to animate numeric prefix like "17x" or "90%"
function animateStatValue(rawValue: string, progress: number): string {
  const match = rawValue.trim().match(/^(\d+(?:\.\d+)?)(.*)$/);
  if (!match) return rawValue;
  const target = parseFloat(match[1]);
  const suffix = match[2] || '';
  const hasDecimal = match[1].includes('.');
  const current = target * progress;
  const formatted = hasDecimal ? current.toFixed(1) : String(Math.round(current));
  return `${formatted}${suffix}`;
}

// 4) stat_bars (fullscreen — mascot hidden)
export const StatBarsScene: React.FC<
  {data: StatBarsData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration, emphasis, showMascot = false}) => {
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
  const activeIdx = Math.max(
    0,
    windows.findIndex((w) => getBlockFocus(frame, w) > 0.35)
  );

  return (
    <div style={getSafeContainerStyle(showMascot)}>
      <EmphasisPill text={emphasis} theme={theme} />
      <SceneHeading title={data.title || 'ตัวเลขที่น่าจับตา'} theme={theme} />
      <SubBeatStrip count={stats.length} activeIndex={activeIdx} theme={theme} />

      <div style={{display: 'flex', flexDirection: 'column', gap: 24}}>
        {stats.map((stat, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 8 - idx * 9),
            fps,
            config: {damping: 16, stiffness: 125},
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const isHighlighted = focus > 0.35;
          const pct = Math.max(10, Math.min(100, Number(stat.percent) || 75));
          const barWidth = `${pct * s}%`;

          return (
            <div
              key={`${stat.label}-${idx}`}
              style={{
                opacity: s * interpolate(focus, [0, 1], [0.6, 1]),
                transform: `translateY(${interpolate(s, [0, 1], [28, 0]) + interpolate(focus, [0, 1], [0, -8])}px) scale(${interpolate(focus, [0, 1], [0.97, 1.04])})`,
                background: isHighlighted ? 'rgba(16, 32, 58, 0.96)' : theme.cardBg,
                border: `${isHighlighted ? 3 : 2}px solid ${isHighlighted ? theme.accent : theme.cardBorder}`,
                borderRadius: 26,
                padding: '24px 30px',
                boxShadow: isHighlighted ? `0 18px 42px ${theme.accent}3A` : 'none',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'baseline',
                  marginBottom: 12,
                  gap: 16,
                }}
              >
                <div style={{fontSize: 32, fontWeight: 700, color: theme.textPrimary}}>
                  {stat.label}
                </div>
                <div
                  style={{
                    fontSize: 56,
                    fontWeight: 800,
                    color: theme.accent,
                    textShadow: `0 0 24px ${theme.accent}55`,
                  }}
                >
                  {animateStatValue(String(stat.value || `${pct}%`), s)}
                </div>
              </div>

              <div
                style={{
                  width: '100%',
                  height: 20,
                  borderRadius: 999,
                  background: 'rgba(255,255,255,0.1)',
                  overflow: 'hidden',
                }}
              >
                <div
                  style={{
                    width: barWidth,
                    height: '100%',
                    borderRadius: 999,
                    background: `linear-gradient(90deg, ${theme.accent}, ${THEME_COLORS.primary})`,
                  }}
                />
              </div>

              {stat.note ? (
                <div style={{marginTop: 10, fontSize: 24, color: theme.textMuted}}>
                  {stat.note}
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
};

// 5) checklist
export const ChecklistScene: React.FC<
  {data: ChecklistData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration, imageSrc, emphasis, showMascot = true}) => {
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
  const activeIdx = Math.max(
    0,
    windows.findIndex((w) => getBlockFocus(frame, w) > 0.35)
  );
  const showImage = Boolean(imageSrc && items.length <= 3);
  const isDense = items.length >= 4 || showImage;

  return (
    <div style={getSafeContainerStyle(showMascot)}>
      {showImage ? <NewsImageCard imageSrc={imageSrc} theme={theme} height={190} /> : null}
      <EmphasisPill text={emphasis} theme={theme} />
      <SceneHeading title={data.title || 'สรุปประเด็นสำคัญ'} theme={theme} compact={isDense} />
      <SubBeatStrip count={items.length} activeIndex={activeIdx} theme={theme} />

      <div style={{display: 'flex', flexDirection: 'column', gap: isDense ? 14 : 18}}>
        {items.map((item, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 5 - idx * 5),
            fps,
            config: {damping: 15, stiffness: 155},
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const isHighlighted = focus > 0.35;
          const popScale = interpolate(focus, [0, 1], [0.97, 1.04]);
          const popX = interpolate(focus, [0, 1], [0, 12]);

          return (
            <div
              key={`${item.title}-${idx}`}
              style={{
                opacity: s * interpolate(focus, [0, 1], [0.54, 1]),
                transform: `translateX(${popX}px) scale(${interpolate(s, [0, 1], [0.92, 1]) * popScale})`,
                transformOrigin: 'left center',
                display: 'flex',
                alignItems: 'flex-start',
                gap: 20,
                background: isHighlighted ? 'rgba(16, 32, 58, 0.96)' : theme.cardBg,
                border: `${isHighlighted ? 3 : 2}px solid ${isHighlighted ? theme.accent : theme.cardBorder}`,
                borderRadius: 24,
                padding: isDense ? '18px 24px' : '22px 26px',
                boxShadow: isHighlighted
                  ? `0 16px 38px ${theme.accent}3A, 0 0 0 2px ${theme.accent}44`
                  : 'none',
              }}
            >
              <div
                style={{
                  minWidth: 52,
                  height: 52,
                  borderRadius: '50%',
                  background: isHighlighted ? theme.accent : theme.success,
                  color: '#031A11',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 28,
                  fontWeight: 800,
                  marginTop: 2,
                  boxShadow: isHighlighted ? `0 0 18px ${theme.accent}88` : 'none',
                }}
              >
                ✓
              </div>
              <div style={{flex: 1}}>
                <div style={{fontSize: isDense ? 30 : 33, fontWeight: 800, color: theme.textPrimary}}>
                  {item.title}
                </div>
                {item.desc ? (
                  <div
                    style={{
                      marginTop: 4,
                      fontSize: isDense ? 23 : 25,
                      color: isHighlighted ? theme.textPrimary : theme.textMuted,
                      lineHeight: 1.38,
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
    </div>
  );
};

// 6) quote_card
export const QuoteCardScene: React.FC<
  {data: QuoteCardData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, imageSrc, emphasis, showMascot = true}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame, fps, config: {damping: 14, stiffness: 120}});
  const pulseScale = 1 + Math.sin((frame / Math.max(1, fps)) * Math.PI * 1.4) * 0.012;
  const hasImage = Boolean(imageSrc);

  return (
    <div style={getSafeContainerStyle(showMascot)}>
      <NewsImageCard imageSrc={imageSrc} theme={theme} height={280} />
      <EmphasisPill text={emphasis} theme={theme} />

      <div
        style={{
          opacity: s,
          transform: `scale(${interpolate(s, [0, 1], [0.9, 1]) * pulseScale})`,
          background: theme.cardBg,
          border: `2.5px solid ${theme.accent}`,
          borderRadius: 34,
          padding: hasImage ? '36px 38px' : '54px 46px',
          position: 'relative',
          boxShadow: `0 22px 58px ${theme.accent}2E`,
        }}
      >
        <div
          style={{
            display: 'inline-block',
            padding: '8px 24px',
            borderRadius: 999,
            background: theme.accentSoft,
            color: theme.accent,
            fontSize: 22,
            fontWeight: 800,
            letterSpacing: '0.1em',
            marginBottom: hasImage ? 18 : 28,
          }}
        >
          {data.tag || 'KEY TAKEAWAY'}
        </div>

        <div
          style={{
            fontSize: hasImage ? 40 : 48,
            fontWeight: 800,
            lineHeight: 1.38,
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
              gap: 16,
              fontSize: 26,
              fontWeight: 700,
              color: theme.accent,
            }}
          >
            <span
              style={{
                width: 40,
                height: 4,
                borderRadius: 999,
                background: theme.accent,
              }}
            />
            {data.author}
          </div>
        ) : null}
      </div>
    </div>
  );
};
