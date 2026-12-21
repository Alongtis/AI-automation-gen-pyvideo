import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {FONT_FAMILY, type ThemePalette} from '../themes';
import type {
  ChecklistData,
  HeroChipsData,
  NumberedListData,
  QuoteCardData,
  StatBarsData,
  VsCompareData,
} from '../types';

const SAFE_CONTAINER_STYLE: React.CSSProperties = {
  position: 'absolute',
  top: 170,
  left: 68,
  right: 68,
  bottom: 300,
  display: 'flex',
  flexDirection: 'column',
  justifyContent: 'center',
  fontFamily: FONT_FAMILY,
};

const SceneHeading: React.FC<{title: string; theme: ThemePalette}> = ({title, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame, fps, config: {damping: 16, stiffness: 150}});

  return (
    <div
      style={{
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [24, 0])}px)`,
        marginBottom: 40,
      }}
    >
      <div
        style={{
          width: 96,
          height: 8,
          borderRadius: 999,
          background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
          marginBottom: 20,
        }}
      />
      <div
        style={{
          fontSize: 52,
          fontWeight: 800,
          lineHeight: 1.3,
          color: theme.textPrimary,
        }}
      >
        {title}
      </div>
    </div>
  );
};

// 1) hero_chips
export const HeroChipsScene: React.FC<{data: HeroChipsData; theme: ThemePalette}> = ({
  data,
  theme,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const headSpring = spring({frame, fps, config: {damping: 15, stiffness: 130}});

  const chips = Array.isArray(data.chips) ? data.chips.slice(0, 4) : [];

  return (
    <div style={{...SAFE_CONTAINER_STYLE, alignItems: 'flex-start'}}>
      {data.badge ? (
        <div
          style={{
            opacity: headSpring,
            transform: `scale(${interpolate(headSpring, [0, 1], [0.88, 1])})`,
            padding: '12px 28px',
            borderRadius: 999,
            background: theme.accent,
            color: theme.badgeText,
            fontSize: 28,
            fontWeight: 800,
            marginBottom: 30,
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
          fontSize: 64,
          fontWeight: 800,
          lineHeight: 1.28,
          color: theme.textPrimary,
          marginBottom: 26,
        }}
      >
        {data.headline}
      </div>

      {data.subtitle ? (
        <div
          style={{
            opacity: headSpring,
            fontSize: 34,
            fontWeight: 500,
            lineHeight: 1.45,
            color: theme.textMuted,
            marginBottom: 44,
          }}
        >
          {data.subtitle}
        </div>
      ) : null}

      <div style={{display: 'flex', flexWrap: 'wrap', gap: 18, width: '100%'}}>
        {chips.map((chip, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 10 - idx * 6),
            fps,
            config: {damping: 14, stiffness: 160},
          });
          return (
            <div
              key={`${chip}-${idx}`}
              style={{
                opacity: s,
                transform: `translateY(${interpolate(s, [0, 1], [28, 0])}px) scale(${interpolate(s, [0, 1], [0.9, 1])})`,
                padding: '18px 32px',
                borderRadius: 20,
                background: theme.cardBg,
                border: `2px solid ${theme.cardBorder}`,
                color: theme.textPrimary,
                fontSize: 32,
                fontWeight: 700,
                boxShadow: '0 10px 26px rgba(0,0,0,0.3)',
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
export const NumberedListScene: React.FC<{data: NumberedListData; theme: ThemePalette}> = ({
  data,
  theme,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = Array.isArray(data.items) ? data.items.slice(0, 4) : [];

  return (
    <div style={SAFE_CONTAINER_STYLE}>
      <SceneHeading title={data.title || 'ประเด็นสำคัญ'} theme={theme} />
      <div style={{display: 'flex', flexDirection: 'column', gap: 22}}>
        {items.map((item, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 8 - idx * 8),
            fps,
            config: {damping: 15, stiffness: 150},
          });
          return (
            <div
              key={`${item.number}-${idx}`}
              style={{
                opacity: s,
                transform: `translateX(${interpolate(s, [0, 1], [-64, 0])}px)`,
                display: 'flex',
                alignItems: 'center',
                gap: 26,
                background: theme.cardBg,
                border: `2px solid ${theme.cardBorder}`,
                borderRadius: 26,
                padding: '24px 30px',
                boxShadow: '0 14px 32px rgba(0,0,0,0.32)',
              }}
            >
              <div
                style={{
                  minWidth: 84,
                  height: 84,
                  borderRadius: 22,
                  background: theme.accentSoft,
                  border: `2px solid ${theme.accent}`,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 38,
                  fontWeight: 800,
                  color: theme.accent,
                }}
              >
                {item.number || String(idx + 1).padStart(2, '0')}
              </div>
              <div style={{flex: 1}}>
                <div
                  style={{
                    fontSize: 36,
                    fontWeight: 700,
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
                      fontSize: 27,
                      fontWeight: 400,
                      color: theme.textMuted,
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
export const VsCompareScene: React.FC<{data: VsCompareData; theme: ThemePalette}> = ({
  data,
  theme,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const leftSpring = spring({frame: Math.max(0, frame - 6), fps, config: {damping: 15, stiffness: 140}});
  const rightSpring = spring({frame: Math.max(0, frame - 14), fps, config: {damping: 15, stiffness: 140}});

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
            opacity: leftSpring,
            transform: `translateY(${interpolate(leftSpring, [0, 1], [40, 0])}px)`,
            background: 'rgba(30, 18, 28, 0.78)',
            border: `2px solid ${theme.danger}66`,
            borderRadius: 28,
            padding: '32px 26px',
            display: 'flex',
            flexDirection: 'column',
            gap: 20,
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
                color: theme.textMuted,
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
            opacity: rightSpring,
            transform: `translateY(${interpolate(rightSpring, [0, 1], [40, 0])}px)`,
            background: theme.cardBg,
            border: `2.5px solid ${theme.accent}`,
            borderRadius: 28,
            padding: '32px 26px',
            display: 'flex',
            flexDirection: 'column',
            gap: 20,
            boxShadow: `0 18px 42px ${theme.accent}24`,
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
export const StatBarsScene: React.FC<{data: StatBarsData; theme: ThemePalette}> = ({
  data,
  theme,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const stats = Array.isArray(data.stats) ? data.stats.slice(0, 3) : [];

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
          const pct = Math.max(10, Math.min(100, Number(stat.percent) || 75));
          const barWidth = `${pct * s}%`;

          return (
            <div
              key={`${stat.label}-${idx}`}
              style={{
                opacity: s,
                transform: `translateY(${interpolate(s, [0, 1], [30, 0])}px)`,
                background: theme.cardBg,
                border: `2px solid ${theme.cardBorder}`,
                borderRadius: 28,
                padding: '28px 34px',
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
export const ChecklistScene: React.FC<{data: ChecklistData; theme: ThemePalette}> = ({
  data,
  theme,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = Array.isArray(data.items) ? data.items.slice(0, 4) : [];

  return (
    <div style={SAFE_CONTAINER_STYLE}>
      <SceneHeading title={data.title || 'สรุปประเด็นสำคัญ'} theme={theme} />
      <div style={{display: 'flex', flexDirection: 'column', gap: 22}}>
        {items.map((item, idx) => {
          const s = spring({
            frame: Math.max(0, frame - 8 - idx * 8),
            fps,
            config: {damping: 15, stiffness: 155},
          });
          return (
            <div
              key={`${item.title}-${idx}`}
              style={{
                opacity: s,
                transform: `scale(${interpolate(s, [0, 1], [0.92, 1])})`,
                display: 'flex',
                alignItems: 'flex-start',
                gap: 24,
                background: theme.cardBg,
                border: `2px solid ${theme.cardBorder}`,
                borderRadius: 26,
                padding: '26px 30px',
              }}
            >
              <div
                style={{
                  minWidth: 58,
                  height: 58,
                  borderRadius: '50%',
                  background: theme.success,
                  color: '#031A11',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 32,
                  fontWeight: 800,
                  marginTop: 4,
                }}
              >
                ✓
              </div>
              <div style={{flex: 1}}>
                <div style={{fontSize: 36, fontWeight: 700, color: theme.textPrimary}}>
                  {item.title}
                </div>
                {item.desc ? (
                  <div
                    style={{
                      marginTop: 6,
                      fontSize: 27,
                      color: theme.textMuted,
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
export const QuoteCardScene: React.FC<{data: QuoteCardData; theme: ThemePalette}> = ({
  data,
  theme,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame, fps, config: {damping: 14, stiffness: 120}});

  return (
    <div style={SAFE_CONTAINER_STYLE}>
      <div
        style={{
          opacity: s,
          transform: `scale(${interpolate(s, [0, 1], [0.9, 1])})`,
          background: theme.cardBg,
          border: `2.5px solid ${theme.accent}`,
          borderRadius: 38,
          padding: '64px 52px',
          position: 'relative',
          boxShadow: `0 22px 58px ${theme.accent}26`,
        }}
      >
        <div
          style={{
            display: 'inline-block',
            padding: '10px 26px',
            borderRadius: 999,
            background: theme.accentSoft,
            color: theme.accent,
            fontSize: 26,
            fontWeight: 800,
            letterSpacing: '0.1em',
            marginBottom: 34,
          }}
        >
          {data.tag || 'KEY TAKEAWAY'}
        </div>

        <div
          style={{
            fontSize: 52,
            fontWeight: 800,
            lineHeight: 1.42,
            color: theme.textPrimary,
            marginBottom: 40,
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
              fontSize: 30,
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
