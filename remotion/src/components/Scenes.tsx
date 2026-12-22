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
 * Safe layout container with micro-camera motion + smooth slide/fade scene transition.
 * Guarantees zero overlap with right-side platform buttons, SubtitleBar, and MushroomMascot.
 */
const AnimatedSceneStage: React.FC<{
  showMascot?: boolean;
  durationInFrames: number;
  alignItems?: React.CSSProperties['alignItems'];
  children: React.ReactNode;
}> = ({showMascot = true, durationInFrames, alignItems = 'stretch', children}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const total = Math.max(45, durationInFrames || 90);

  // Crisp 8-frame entrance slide + 6-frame exit wipe
  const enterProgress = spring({
    frame,
    fps,
    config: {damping: 18, stiffness: 180, mass: 0.75},
  });
  const exitOpacity = interpolate(frame, [total - 7, total], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const exitShiftX = interpolate(frame, [total - 7, total], [0, -34], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Living micro-camera motion so scenes never feel frozen
  const camScale = interpolate(frame, [0, total], [1.0, 1.022], {
    extrapolateRight: 'clamp',
  });
  const camFloatY = Math.sin((frame / Math.max(1, fps)) * Math.PI * 0.75) * 4;
  const enterShiftX = interpolate(enterProgress, [0, 1], [36, 0]);

  return (
    <div
      style={{
        position: 'absolute',
        top: 138,
        left: 56,
        right: 100,
        bottom: showMascot ? 625 : 425,
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        alignItems,
        fontFamily: FONT_FAMILY,
        opacity: enterProgress * exitOpacity,
        transform: `translate(${enterShiftX + exitShiftX}px, ${camFloatY}px) scale(${camScale})`,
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
    frame: Math.max(0, frame - 4),
    fps,
    config: {damping: 13, stiffness: 200},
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
        background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
        color: theme.badgeText,
        fontSize: 24,
        fontWeight: 800,
        letterSpacing: '0.02em',
        marginBottom: 16,
        opacity: pop,
        transform: `translateY(${interpolate(pop, [0, 1], [16, 0])}px) scale(${interpolate(pop, [0, 1], [0.85, 1])})`,
        boxShadow: `0 8px 24px ${theme.accent}55`,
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
              flex: isCurrent ? 2.2 : 1,
              height: 7,
              borderRadius: 999,
              background: isCurrent
                ? `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`
                : isPast
                  ? `${theme.accent}77`
                  : theme.isLight
                    ? 'rgba(15,23,42,0.14)'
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
}> = ({imageSrc, theme, height = 440, label = 'ภาพประกอบข่าว'}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  if (!imageSrc) return null;

  const enter = spring({frame, fps, config: {damping: 16, stiffness: 145}});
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
        borderRadius: 24,
        overflow: 'hidden',
        position: 'relative',
        marginBottom: 20,
        border: `2.5px solid ${theme.accent}88`,
        boxShadow: `0 16px 38px rgba(0, 0, 0, 0.36), 0 0 24px ${theme.accent}24`,
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [22, 0])}px) scale(${interpolate(enter, [0, 1], [0.94, 1])})`,
      }}
    >
      {/* Mock editorial window dots */}
      <div
        style={{
          position: 'absolute',
          top: 12,
          left: 16,
          zIndex: 4,
          display: 'flex',
          alignItems: 'center',
          gap: 7,
          padding: '6px 12px',
          borderRadius: 999,
          background: 'rgba(11, 22, 38, 0.78)',
          border: '1px solid rgba(255,255,255,0.16)',
        }}
      >
        <span style={{width: 9, height: 9, borderRadius: '50%', background: '#EF4444'}} />
        <span style={{width: 9, height: 9, borderRadius: '50%', background: '#FACC15'}} />
        <span style={{width: 9, height: 9, borderRadius: '50%', background: theme.accent}} />
      </div>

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

      {/* Animated light sweep across photo */}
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

      {/* Dynamic vignette */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'linear-gradient(180deg, rgba(11,22,38,0.10) 0%, rgba(11,22,38,0.04) 55%, rgba(11,22,38,0.62) 100%)',
          zIndex: 2,
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: 16,
          bottom: 14,
          zIndex: 3,
          padding: '5px 15px',
          borderRadius: 999,
          background: 'rgba(11, 22, 38, 0.84)',
          border: `1.5px solid ${theme.accent}77`,
          color: '#FFFFFF',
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
  const barEnter = spring({frame, fps, config: {damping: 15, stiffness: 170}});
  const textEnter = spring({
    frame: Math.max(0, frame - 4),
    fps,
    config: {damping: 16, stiffness: 155},
  });

  return (
    <div style={{marginBottom: compact ? 18 : 26}}>
      <div
        style={{
          width: interpolate(barEnter, [0, 1], [0, 96]),
          height: 7,
          borderRadius: 999,
          background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
          marginBottom: 12,
        }}
      />
      <div
        style={{
          opacity: textEnter,
          transform: `translateY(${interpolate(textEnter, [0, 1], [22, 0])}px)`,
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
  const badgeSpring = spring({frame: Math.max(0, frame - 2), fps, config: {damping: 14, stiffness: 170}});
  const headSpring = spring({frame: Math.max(0, frame - 6), fps, config: {damping: 15, stiffness: 145}});
  const subSpring = spring({frame: Math.max(0, frame - 10), fps, config: {damping: 16, stiffness: 140}});

  const chips = Array.isArray(data.chips) ? data.chips.slice(0, 4) : [];
  const windows = computeBlockWindows(chips.length, durationInFrames, fps, narration, chips);
  const activeIdx = Math.max(
    0,
    windows.findIndex((w) => getBlockFocus(frame, w) > 0.35)
  );
  const hasImage = Boolean(imageSrc);

  return (
    <AnimatedSceneStage
      showMascot={showMascot}
      durationInFrames={durationInFrames}
      alignItems="flex-start"
    >
      <NewsImageCard imageSrc={imageSrc} theme={theme} height={440} />
      <EmphasisPill text={emphasis} theme={theme} />

      {data.badge ? (
        <div
          style={{
            opacity: badgeSpring,
            transform: `scale(${interpolate(badgeSpring, [0, 1], [0.84, 1])})`,
            padding: '9px 24px',
            borderRadius: 999,
            background: theme.accent,
            color: theme.badgeText,
            fontSize: 24,
            fontWeight: 800,
            marginBottom: hasImage ? 14 : 22,
            boxShadow: `0 0 24px ${theme.accent}55`,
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
            opacity: subSpring,
            transform: `translateY(${interpolate(subSpring, [0, 1], [18, 0])}px)`,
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
            frame: Math.max(0, frame - 12 - idx * 5),
            fps,
            config: {damping: 14, stiffness: 175},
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
                    : '0 8px 22px rgba(0,0,0,0.18)',
              }}
            >
              <span style={{color: theme.accent, marginRight: 10}}>✦</span>
              {chip}
            </div>
          );
        })}
      </div>
    </AnimatedSceneStage>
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
    <AnimatedSceneStage showMascot={showMascot} durationInFrames={durationInFrames}>
      {showImage ? <NewsImageCard imageSrc={imageSrc} theme={theme} height={300} /> : null}
      <EmphasisPill text={emphasis} theme={theme} />
      <SceneHeading title={data.title || 'ประเด็นสำคัญ'} theme={theme} compact={isDense} />
      <SubBeatStrip count={items.length} activeIndex={activeIdx} theme={theme} />

      <div style={{display: 'flex', flexDirection: 'column', gap: isDense ? 14 : 18}}>
        {items.map((item, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 8 - idx * 6),
            fps,
            config: {damping: 15, stiffness: 165},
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
                opacity: s * interpolate(focus, [0, 1], [0.56, 1]),
                transform: `translateX(${interpolate(s, [0, 1], [-56, 0]) + popX}px) translateY(${popY}px) scale(${popScale})`,
                transformOrigin: 'left center',
                display: 'flex',
                alignItems: 'center',
                gap: 20,
                background: isHighlighted ? theme.cardActiveBg : theme.cardBg,
                border: `${isHighlighted ? 3 : 2}px solid ${isHighlighted ? theme.accent : theme.cardBorder}`,
                borderRadius: 24,
                padding: isDense ? '16px 24px' : '20px 26px',
                boxShadow: isHighlighted
                  ? `0 16px 38px ${theme.accent}3A, 0 0 0 2px ${theme.accent}44`
                  : '0 10px 24px rgba(0,0,0,0.16)',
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
    </AnimatedSceneStage>
  );
};

// 3) vs_compare (fullscreen — mascot hidden)
export const VsCompareScene: React.FC<
  {data: VsCompareData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, narration, emphasis, showMascot = false}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const leftSpring = spring({frame: Math.max(0, frame - 6), fps, config: {damping: 15, stiffness: 150}});
  const rightSpring = spring({frame: Math.max(0, frame - 14), fps, config: {damping: 15, stiffness: 150}});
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
    <AnimatedSceneStage showMascot={showMascot} durationInFrames={durationInFrames}>
      <EmphasisPill text={emphasis} theme={theme} />
      <SceneHeading title={data.title || 'เปรียบเทียบความต่าง'} theme={theme} />
      <SubBeatStrip count={2} activeIndex={activeIdx} theme={theme} />

      <div style={{display: 'flex', gap: 22, alignItems: 'stretch'}}>
        {/* Left column (Old) */}
        <div
          style={{
            flex: 1,
            opacity: leftSpring * interpolate(leftFocus, [0, 1], [0.64, 1]),
            transform: `translateY(${interpolate(leftSpring, [0, 1], [36, 0]) + interpolate(leftFocus, [0, 1], [0, -10])}px) scale(${interpolate(leftFocus, [0, 1], [0.97, 1.035])})`,
            background: theme.isLight ? 'rgba(254, 242, 242, 0.94)' : 'rgba(30, 18, 28, 0.86)',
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
              background: `${theme.danger}24`,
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
                borderTop: `1px solid ${theme.isLight ? 'rgba(15,23,42,0.1)' : 'rgba(255,255,255,0.08)'}`,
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
            transform: `translateY(${interpolate(rightSpring, [0, 1], [36, 0]) + interpolate(rightFocus, [0, 1], [0, -10])}px) scale(${interpolate(rightFocus, [0, 1], [0.97, 1.035])})`,
            background: theme.cardActiveBg,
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
                borderTop: `1px solid ${theme.isLight ? 'rgba(15,23,42,0.1)' : 'rgba(255,255,255,0.12)'}`,
              }}
            >
              • {pt}
            </div>
          ))}
        </div>
      </div>
    </AnimatedSceneStage>
  );
};

// Monotonic count-up helper (progress strictly clamped 0..1 so value never overshoots or flickers)
function animateStatValue(rawValue: string, progress: number): string {
  const clamped = Math.max(0, Math.min(1, progress));
  const match = rawValue.trim().match(/^(\d+(?:\.\d+)?)(.*)$/);
  if (!match) return rawValue;
  const target = parseFloat(match[1]);
  const suffix = match[2] || '';
  const hasDecimal = match[1].includes('.');
  const current = clamped >= 0.999 ? target : target * clamped;
  const formatted = hasDecimal ? current.toFixed(1) : String(Math.round(current));
  return `${formatted}${suffix}`;
}

// 4) stat_bars (fullscreen — mascot hidden; monotonic count-up + bar growth from 0 once)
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
    <AnimatedSceneStage showMascot={showMascot} durationInFrames={durationInFrames}>
      <EmphasisPill text={emphasis} theme={theme} />
      <SceneHeading title={data.title || 'ตัวเลขที่น่าจับตา'} theme={theme} />
      <SubBeatStrip count={stats.length} activeIndex={activeIdx} theme={theme} />

      <div style={{display: 'flex', flexDirection: 'column', gap: 24}}>
        {stats.map((stat, idx) => {
          const cardStart = 6 + idx * 8;
          const cardEnter = spring({
            frame: Math.max(0, frame - cardStart),
            fps,
            config: {damping: 18, stiffness: 150},
          });
          // Strictly monotonic 0 -> 1 ease-out curve (no overshoot, finishes cleanly once)
          const growthProgress = interpolate(frame, [cardStart, cardStart + 26], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.out(Easing.cubic),
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const isHighlighted = focus > 0.35;
          const pct = Math.max(5, Math.min(100, Number(stat.percent) || 75));
          const barWidth = `${pct * growthProgress}%`;

          return (
            <div
              key={`${stat.label}-${idx}`}
              style={{
                opacity: cardEnter * interpolate(focus, [0, 1], [0.64, 1]),
                transform: `translateY(${interpolate(cardEnter, [0, 1], [28, 0]) + interpolate(focus, [0, 1], [0, -8])}px) scale(${interpolate(focus, [0, 1], [0.97, 1.04])})`,
                background: isHighlighted ? theme.cardActiveBg : theme.cardBg,
                border: `${isHighlighted ? 3 : 2}px solid ${isHighlighted ? theme.accent : theme.cardBorder}`,
                borderRadius: 26,
                padding: '24px 30px',
                boxShadow: isHighlighted ? `0 18px 42px ${theme.accent}3A` : '0 8px 22px rgba(0,0,0,0.14)',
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
                    textShadow: theme.isLight ? 'none' : `0 0 24px ${theme.accent}55`,
                  }}
                >
                  {animateStatValue(String(stat.value || `${pct}%`), growthProgress)}
                </div>
              </div>

              <div
                style={{
                  width: '100%',
                  height: 20,
                  borderRadius: 999,
                  background: theme.isLight ? 'rgba(15,23,42,0.1)' : 'rgba(255,255,255,0.1)',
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
                <div style={{marginTop: 10, fontSize: 24, color: theme.textMuted}}>
                  {stat.note}
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
    </AnimatedSceneStage>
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
    <AnimatedSceneStage showMascot={showMascot} durationInFrames={durationInFrames}>
      {showImage ? <NewsImageCard imageSrc={imageSrc} theme={theme} height={300} /> : null}
      <EmphasisPill text={emphasis} theme={theme} />
      <SceneHeading title={data.title || 'สรุปประเด็นสำคัญ'} theme={theme} compact={isDense} />
      <SubBeatStrip count={items.length} activeIndex={activeIdx} theme={theme} />

      <div style={{display: 'flex', flexDirection: 'column', gap: isDense ? 14 : 18}}>
        {items.map((item, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 8 - idx * 6),
            fps,
            config: {damping: 15, stiffness: 165},
          });
          const focus = windows[idx] ? getBlockFocus(frame, windows[idx]) : 0;
          const isHighlighted = focus > 0.35;
          const popScale = interpolate(focus, [0, 1], [0.97, 1.04]);
          const popX = interpolate(focus, [0, 1], [0, 12]);

          return (
            <div
              key={`${item.title}-${idx}`}
              style={{
                opacity: s * interpolate(focus, [0, 1], [0.56, 1]),
                transform: `translateX(${popX}px) scale(${interpolate(s, [0, 1], [0.92, 1]) * popScale})`,
                transformOrigin: 'left center',
                display: 'flex',
                alignItems: 'flex-start',
                gap: 20,
                background: isHighlighted ? theme.cardActiveBg : theme.cardBg,
                border: `${isHighlighted ? 3 : 2}px solid ${isHighlighted ? theme.accent : theme.cardBorder}`,
                borderRadius: 24,
                padding: isDense ? '18px 24px' : '22px 26px',
                boxShadow: isHighlighted
                  ? `0 16px 38px ${theme.accent}3A, 0 0 0 2px ${theme.accent}44`
                  : '0 8px 20px rgba(0,0,0,0.14)',
              }}
            >
              <div
                style={{
                  minWidth: 52,
                  height: 52,
                  borderRadius: '50%',
                  background: isHighlighted ? theme.accent : theme.success,
                  color: theme.badgeText,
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
    </AnimatedSceneStage>
  );
};

// 6) quote_card
export const QuoteCardScene: React.FC<
  {data: QuoteCardData; theme: ThemePalette} & SceneTimingProps
> = ({data, theme, durationInFrames, imageSrc, emphasis, showMascot = true}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame: Math.max(0, frame - 4), fps, config: {damping: 14, stiffness: 135}});
  const pulseScale = 1 + Math.sin((frame / Math.max(1, fps)) * Math.PI * 1.4) * 0.012;
  const hasImage = Boolean(imageSrc);

  return (
    <AnimatedSceneStage showMascot={showMascot} durationInFrames={durationInFrames}>
      <NewsImageCard imageSrc={imageSrc} theme={theme} height={440} />
      <EmphasisPill text={emphasis} theme={theme} />

      <div
        style={{
          opacity: s,
          transform: `scale(${interpolate(s, [0, 1], [0.9, 1]) * pulseScale})`,
          background: theme.cardActiveBg,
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
    </AnimatedSceneStage>
  );
};
