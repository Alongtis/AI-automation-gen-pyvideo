import React from 'react';
import {Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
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
}

const SAFE_CONTAINER_STYLE: React.CSSProperties = {
  position: 'absolute',
  top: 164,
  left: 64,
  right: 64,
  bottom: 296,
  display: 'flex',
  flexDirection: 'column',
  justifyContent: 'center',
  fontFamily: FONT_FAMILY,
};

const THAI_NUM_WORDS = [
  ['หนึ่ง', 'ข้อแรก', '1'],
  ['สอง', 'ข้อสอง', '2'],
  ['สาม', 'ข้อสาม', '3'],
  ['สี่', 'ข้อสี่', '4'],
];

/**
 * Compute per-block speaking focus (0..1) so whichever block is currently being
 * narrated smoothly pops up and glows while non-active blocks gently recede.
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
  const startFrame = Math.min(18, Math.round(fps * 0.45));
  const endFrame = Math.max(startFrame + count * 10, total - Math.round(fps * 0.3));
  const span = Math.max(1, endFrame - startFrame);

  // Try to locate natural cue offsets in narration (numbers or item keywords)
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

  // Use cue-aligned windows if we matched every item cleanly
  if (matchedOffsets.length === count) {
    const len = Math.max(1, cleanNarration.length);
    return matchedOffsets.map((offset, idx) => {
      const ratioStart = idx === 0 ? Math.min(0.18, offset / len) : offset / len;
      const ratioEnd = idx === count - 1 ? 1.0 : matchedOffsets[idx + 1] / len;
      const fStart = startFrame + Math.round(ratioStart * span);
      const fEnd = Math.max(fStart + 10, startFrame + Math.round(ratioEnd * span));
      return [fStart, fEnd];
    });
  }

  // Fallback: evenly paced across the speaking window
  const slot = span / count;
  return Array.from({length: count}, (_, idx) => [
    startFrame + idx * slot,
    startFrame + (idx + 1) * slot,
  ]);
}

function getBlockFocus(frame: number, windowRange: [number, number]): number {
  const [start, end] = windowRange;
  const fade = Math.min(8, Math.max(3, (end - start) * 0.2));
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

const NewsImageCard: React.FC<{
  imageSrc?: string | null;
  theme: ThemePalette;
  height?: number;
  label?: string;
}> = ({imageSrc, theme, height = 310, label = 'ภาพประกอบข่าว'}) => {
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
        borderRadius: 28,
        overflow: 'hidden',
        position: 'relative',
        marginBottom: 28,
        border: `2.5px solid ${theme.accent}88`,
        boxShadow: `0 18px 44px rgba(0, 0, 0, 0.48), 0 0 28px ${theme.accent}26`,
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [24, 0])}px) scale(${interpolate(enter, [0, 1], [0.95, 1])})`,
      }}
    >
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
            'linear-gradient(180deg, rgba(6,12,24,0.08) 0%, rgba(6,12,24,0.02) 55%, rgba(6,12,24,0.58) 100%)',
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: 18,
          bottom: 16,
          padding: '6px 16px',
          borderRadius: 999,
          background: 'rgba(6, 12, 24, 0.78)',
          border: `1.5px solid ${theme.accent}77`,
          color: theme.textPrimary,
          fontSize: 20,
          fontWeight: 700,
          letterSpacing: '0.02em',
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
        transform: `translateY(${interpolate(enter, [0, 1], [24, 0])}px)`,
        marginBottom: compact ? 24 : 36,
      }}
    >
      <div
        style={{
          width: 96,
          height: 8,
          borderRadius: 999,
          background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
          marginBottom: 16,
        }}
      />
      <div
        style={{
          fontSize: compact ? 46 : 52,
          fontWeight: 800,
          lineHeight: 1.28,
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
> = ({data, theme, durationInFrames, narration, imageSrc}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const headSpring = spring({frame, fps, config: {damping: 15, stiffness: 130}});

  const chips = Array.isArray(data.chips) ? data.chips.slice(0, 4) : [];
  const windows = computeBlockWindows(chips.length, durationInFrames, fps, narration, chips);
  const hasImage = Boolean(imageSrc);

  return (
    <div style={{...SAFE_CONTAINER_STYLE, alignItems: 'flex-start'}}>
      <NewsImageCard imageSrc={imageSrc} theme={theme} height={340} />

      {data.badge ? (
        <div
          style={{
            opacity: headSpring,
            transform: `scale(${interpolate(headSpring, [0, 1], [0.88, 1])})`,
            padding: '10px 26px',
            borderRadius: 999,
            background: theme.accent,
            color: theme.badgeText,
            fontSize: 26,
            fontWeight: 800,
            marginBottom: hasImage ? 18 : 28,
            boxShadow: `0 0 28px ${theme.accent}66`,
          }}
        >
          {data.badge}
        </div>
      ) : null}

      <div
        style={{
          opacity: headSpring,
          transform: `translateY(${interpolate(headSpring, [0, 1], [32, 0])}px)`,
          fontSize: hasImage ? 54 : 64,
          fontWeight: 800,
          lineHeight: 1.26,
          color: theme.textPrimary,
          marginBottom: hasImage ? 18 : 26,
        }}
      >
        {data.headline}
      </div>

      {data.subtitle ? (
        <div
          style={{
            opacity: headSpring,
            fontSize: hasImage ? 30 : 34,
            fontWeight: 500,
            lineHeight: 1.42,
            color: theme.textMuted,
            marginBottom: hasImage ? 26 : 42,
          }}
        >
          {data.subtitle}
        </div>
      ) : null}

      <div style={{display: 'flex', flexWrap: 'wrap', gap: 16, width: '100%'}}>
        {chips.map((chip, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 10 - idx * 6),
            fps,
            config: {damping: 14, stiffness: 160},
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const popScale = interpolate(focus, [0, 1], [0.97, 1.07]);
          const popY = interpolate(focus, [0, 1], [0, -8]);

          return (
            <div
              key={`${chip}-${idx}`}
              style={{
                opacity: s * interpolate(focus, [0, 1], [0.76, 1]),
                transform: `translateY(${interpolate(s, [0, 1], [28, 0]) + popY}px) scale(${interpolate(s, [0, 1], [0.9, 1]) * popScale})`,
                padding: '16px 30px',
                borderRadius: 20,
                background: focus > 0.4 ? theme.accentSoft : theme.cardBg,
                border: `${focus > 0.4 ? 3 : 2}px solid ${focus > 0.4 ? theme.accent : theme.cardBorder}`,
                color: theme.textPrimary,
                fontSize: 30,
                fontWeight: 700,
                boxShadow:
                  focus > 0.4
                    ? `0 14px 34px ${theme.accent}44`
                    : '0 10px 26px rgba(0,0,0,0.3)',
              }}
            >
              <span style={{color: theme.accent, marginRight: 12}}>✦</span>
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
> = ({data, theme, durationInFrames, narration, imageSrc}) => {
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
  const showImage = Boolean(imageSrc && items.length <= 3);

  return (
    <div style={SAFE_CONTAINER_STYLE}>
      {showImage ? <NewsImageCard imageSrc={imageSrc} theme={theme} height={220} /> : null}
      <SceneHeading title={data.title || 'ประเด็นสำคัญ'} theme={theme} compact={showImage} />
      <div style={{display: 'flex', flexDirection: 'column', gap: 20}}>
        {items.map((item, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 6 - idx * 6),
            fps,
            config: {damping: 15, stiffness: 150},
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const popScale = interpolate(focus, [0, 1], [0.975, 1.045]);
          const popX = interpolate(focus, [0, 1], [0, 14]);
          const popY = interpolate(focus, [0, 1], [0, -4]);
          const isHighlighted = focus > 0.35;

          return (
            <div
              key={`${item.number}-${idx}`}
              style={{
                opacity: s * interpolate(focus, [0, 1], [0.58, 1]),
                transform: `translateX(${interpolate(s, [0, 1], [-64, 0]) + popX}px) translateY(${popY}px) scale(${popScale})`,
                transformOrigin: 'left center',
                display: 'flex',
                alignItems: 'center',
                gap: 24,
                background: isHighlighted ? 'rgba(16, 32, 58, 0.94)' : theme.cardBg,
                border: `${isHighlighted ? 3 : 2}px solid ${isHighlighted ? theme.accent : theme.cardBorder}`,
                borderRadius: 26,
                padding: '22px 28px',
                boxShadow: isHighlighted
                  ? `0 18px 42px ${theme.accent}3A, 0 0 0 2px ${theme.accent}44`
                  : '0 14px 32px rgba(0,0,0,0.28)',
              }}
            >
              <div
                style={{
                  minWidth: 80,
                  height: 80,
                  borderRadius: 22,
                  background: isHighlighted ? theme.accent : theme.accentSoft,
                  border: `2px solid ${theme.accent}`,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 36,
                  fontWeight: 800,
                  color: isHighlighted ? theme.badgeText : theme.accent,
                }}
              >
                {item.number || String(idx + 1).padStart(2, '0')}
              </div>
              <div style={{flex: 1}}>
                <div
                  style={{
                    fontSize: 35,
                    fontWeight: 800,
                    color: theme.textPrimary,
                    lineHeight: 1.3,
                  }}
                >
                  {item.title}
                </div>
                {item.desc ? (
                  <div
                    style={{
                      marginTop: 6,
                      fontSize: 26,
                      fontWeight: 400,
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

// 3) vs_compare
export const VsCompareScene: React.FC<
  {data: VsCompareData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration}) => {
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

  const leftPoints = Array.isArray(data.left_points) ? data.left_points.slice(0, 3) : [];
  const rightPoints = Array.isArray(data.right_points) ? data.right_points.slice(0, 3) : [];

  return (
    <div style={SAFE_CONTAINER_STYLE}>
      <SceneHeading title={data.title || 'เปรียบเทียบความต่าง'} theme={theme} />
      <div style={{display: 'flex', gap: 24, alignItems: 'stretch'}}>
        {/* Left column (Old) */}
        <div
          style={{
            flex: 1,
            opacity: leftSpring * interpolate(leftFocus, [0, 1], [0.64, 1]),
            transform: `translateY(${interpolate(leftSpring, [0, 1], [40, 0]) + interpolate(leftFocus, [0, 1], [0, -10])}px) scale(${interpolate(leftFocus, [0, 1], [0.97, 1.035])})`,
            background: 'rgba(30, 18, 28, 0.84)',
            border: `${leftFocus > 0.35 ? 3 : 2}px solid ${leftFocus > 0.35 ? theme.danger : `${theme.danger}66`}`,
            borderRadius: 28,
            padding: '32px 26px',
            display: 'flex',
            flexDirection: 'column',
            gap: 20,
            boxShadow: leftFocus > 0.35 ? `0 20px 44px ${theme.danger}33` : 'none',
          }}
        >
          <div
            style={{
              alignSelf: 'flex-start',
              padding: '10px 24px',
              borderRadius: 999,
              background: `${theme.danger}26`,
              color: theme.danger,
              fontSize: 30,
              fontWeight: 800,
            }}
          >
            ✕ {data.left_label || 'แบบเดิม'}
          </div>
          {leftPoints.map((pt, idx) => (
            <div
              key={idx}
              style={{
                fontSize: 30,
                fontWeight: 600,
                lineHeight: 1.4,
                color: leftFocus > 0.35 ? theme.textPrimary : theme.textMuted,
                paddingTop: 14,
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
            opacity: rightSpring * interpolate(rightFocus, [0, 1], [0.64, 1]),
            transform: `translateY(${interpolate(rightSpring, [0, 1], [40, 0]) + interpolate(rightFocus, [0, 1], [0, -10])}px) scale(${interpolate(rightFocus, [0, 1], [0.97, 1.035])})`,
            background: theme.cardBg,
            border: `${rightFocus > 0.35 ? 3.5 : 2.5}px solid ${theme.accent}`,
            borderRadius: 28,
            padding: '32px 26px',
            display: 'flex',
            flexDirection: 'column',
            gap: 20,
            boxShadow:
              rightFocus > 0.35
                ? `0 22px 52px ${theme.accent}44`
                : `0 18px 42px ${theme.accent}24`,
          }}
        >
          <div
            style={{
              alignSelf: 'flex-start',
              padding: '10px 24px',
              borderRadius: 999,
              background: theme.accent,
              color: theme.badgeText,
              fontSize: 30,
              fontWeight: 800,
            }}
          >
            ✓ {data.right_label || 'แบบใหม่'}
          </div>
          {rightPoints.map((pt, idx) => (
            <div
              key={idx}
              style={{
                fontSize: 30,
                fontWeight: 700,
                lineHeight: 1.4,
                color: theme.textPrimary,
                paddingTop: 14,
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

// 4) stat_bars
export const StatBarsScene: React.FC<
  {data: StatBarsData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration}) => {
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

  return (
    <div style={SAFE_CONTAINER_STYLE}>
      <SceneHeading title={data.title || 'ตัวเลขที่น่าจับตา'} theme={theme} />
      <div style={{display: 'flex', flexDirection: 'column', gap: 28}}>
        {stats.map((stat, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 8 - idx * 10),
            fps,
            config: {damping: 16, stiffness: 120},
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const isHighlighted = focus > 0.35;
          const pct = Math.max(10, Math.min(100, Number(stat.percent) || 75));
          const barWidth = `${pct * s}%`;

          return (
            <div
              key={`${stat.label}-${idx}`}
              style={{
                opacity: s * interpolate(focus, [0, 1], [0.62, 1]),
                transform: `translateY(${interpolate(s, [0, 1], [30, 0]) + interpolate(focus, [0, 1], [0, -8])}px) scale(${interpolate(focus, [0, 1], [0.975, 1.04])})`,
                background: isHighlighted ? 'rgba(16, 32, 58, 0.94)' : theme.cardBg,
                border: `${isHighlighted ? 3 : 2}px solid ${isHighlighted ? theme.accent : theme.cardBorder}`,
                borderRadius: 28,
                padding: '28px 34px',
                boxShadow: isHighlighted ? `0 18px 42px ${theme.accent}3A` : 'none',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'baseline',
                  marginBottom: 14,
                  gap: 16,
                }}
              >
                <div style={{fontSize: 34, fontWeight: 700, color: theme.textPrimary}}>
                  {stat.label}
                </div>
                <div
                  style={{
                    fontSize: 60,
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
                  height: 22,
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
                    background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
                  }}
                />
              </div>

              {stat.note ? (
                <div style={{marginTop: 12, fontSize: 26, color: theme.textMuted}}>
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
> = ({data, theme, durationInFrames, narration, imageSrc}) => {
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
  const showImage = Boolean(imageSrc && items.length <= 3);

  return (
    <div style={SAFE_CONTAINER_STYLE}>
      {showImage ? <NewsImageCard imageSrc={imageSrc} theme={theme} height={220} /> : null}
      <SceneHeading title={data.title || 'สรุปประเด็นสำคัญ'} theme={theme} compact={showImage} />
      <div style={{display: 'flex', flexDirection: 'column', gap: 20}}>
        {items.map((item, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 6 - idx * 6),
            fps,
            config: {damping: 15, stiffness: 155},
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const isHighlighted = focus > 0.35;
          const popScale = interpolate(focus, [0, 1], [0.975, 1.045]);
          const popX = interpolate(focus, [0, 1], [0, 14]);

          return (
            <div
              key={`${item.title}-${idx}`}
              style={{
                opacity: s * interpolate(focus, [0, 1], [0.58, 1]),
                transform: `translateX(${popX}px) scale(${interpolate(s, [0, 1], [0.92, 1]) * popScale})`,
                transformOrigin: 'left center',
                display: 'flex',
                alignItems: 'flex-start',
                gap: 24,
                background: isHighlighted ? 'rgba(16, 32, 58, 0.94)' : theme.cardBg,
                border: `${isHighlighted ? 3 : 2}px solid ${isHighlighted ? theme.accent : theme.cardBorder}`,
                borderRadius: 26,
                padding: '24px 28px',
                boxShadow: isHighlighted
                  ? `0 18px 42px ${theme.accent}3A, 0 0 0 2px ${theme.accent}44`
                  : 'none',
              }}
            >
              <div
                style={{
                  minWidth: 58,
                  height: 58,
                  borderRadius: '50%',
                  background: isHighlighted ? theme.accent : theme.success,
                  color: '#031A11',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 32,
                  fontWeight: 800,
                  marginTop: 4,
                  boxShadow: isHighlighted ? `0 0 20px ${theme.accent}88` : 'none',
                }}
              >
                ✓
              </div>
              <div style={{flex: 1}}>
                <div style={{fontSize: 35, fontWeight: 800, color: theme.textPrimary}}>
                  {item.title}
                </div>
                {item.desc ? (
                  <div
                    style={{
                      marginTop: 6,
                      fontSize: 26,
                      color: isHighlighted ? theme.textPrimary : theme.textMuted,
                      lineHeight: 1.4,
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
> = ({data, theme, imageSrc}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame, fps, config: {damping: 14, stiffness: 120}});
  const pulseScale = 1 + Math.sin((frame / Math.max(1, fps)) * Math.PI * 1.4) * 0.012;
  const hasImage = Boolean(imageSrc);

  return (
    <div style={SAFE_CONTAINER_STYLE}>
      <NewsImageCard imageSrc={imageSrc} theme={theme} height={320} />

      <div
        style={{
          opacity: s,
          transform: `scale(${interpolate(s, [0, 1], [0.9, 1]) * pulseScale})`,
          background: theme.cardBg,
          border: `2.5px solid ${theme.accent}`,
          borderRadius: 38,
          padding: hasImage ? '44px 44px' : '64px 52px',
          position: 'relative',
          boxShadow: `0 22px 58px ${theme.accent}2E`,
        }}
      >
        <div
          style={{
            display: 'inline-block',
            padding: '10px 26px',
            borderRadius: 999,
            background: theme.accentSoft,
            color: theme.accent,
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: '0.1em',
            marginBottom: hasImage ? 22 : 34,
          }}
        >
          {data.tag || 'KEY TAKEAWAY'}
        </div>

        <div
          style={{
            fontSize: hasImage ? 44 : 52,
            fontWeight: 800,
            lineHeight: 1.4,
            color: theme.textPrimary,
            marginBottom: hasImage ? 28 : 40,
          }}
        >
          “{data.quote}”
        </div>

        {data.author ? (
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 18,
              fontSize: 28,
              fontWeight: 700,
              color: theme.accent,
            }}
          >
            <span
              style={{
                width: 44,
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
