import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {FONT_FAMILY, type ThemePalette} from '../themes';
import {AmbientBackground} from './AmbientBackground';

interface IntroCardProps {
  channelName: string;
  badge: string;
  headline: string;
  dateLabel: string;
  theme: ThemePalette;
}

export const IntroCard: React.FC<IntroCardProps> = ({
  channelName,
  badge,
  headline,
  dateLabel,
  theme,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const logoScale = spring({frame, fps, config: {damping: 14, stiffness: 140}});
  const titleProgress = spring({
    frame: Math.max(0, frame - 8),
    fps,
    config: {damping: 16, stiffness: 120},
  });
  const lineWidth = interpolate(frame, [6, 28], [0, 220], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill>
      <AmbientBackground theme={theme} />
      <AbsoluteFill
        style={{
          padding: '120px 72px',
          justifyContent: 'center',
          alignItems: 'center',
          textAlign: 'center',
          fontFamily: FONT_FAMILY,
        }}
      >
        <div
          style={{
            transform: `scale(${interpolate(logoScale, [0, 1], [0.85, 1])})`,
            opacity: logoScale,
            display: 'inline-flex',
            alignItems: 'center',
            gap: 14,
            padding: '14px 30px',
            borderRadius: 999,
            background: theme.accentSoft,
            border: `2px solid ${theme.accent}`,
            marginBottom: 34,
          }}
        >
          <span
            style={{
              width: 14,
              height: 14,
              borderRadius: '50%',
              background: theme.accent,
              boxShadow: `0 0 18px ${theme.accent}`,
            }}
          />
          <span
            style={{
              fontSize: 30,
              fontWeight: 700,
              color: theme.accent,
              letterSpacing: '0.06em',
            }}
          >
            {badge}
          </span>
        </div>

        <div
          style={{
            fontSize: 34,
            fontWeight: 800,
            letterSpacing: '0.16em',
            color: theme.textMuted,
            marginBottom: 24,
            opacity: logoScale,
          }}
        >
          {channelName}
        </div>

        <div
          style={{
            width: lineWidth,
            height: 6,
            borderRadius: 999,
            background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
            marginBottom: 42,
          }}
        />

        <div
          style={{
            opacity: titleProgress,
            transform: `translateY(${interpolate(titleProgress, [0, 1], [36, 0])}px)`,
            fontSize: 64,
            fontWeight: 800,
            lineHeight: 1.32,
            color: theme.textPrimary,
            maxWidth: 920,
            textShadow: '0 8px 32px rgba(0,0,0,0.45)',
          }}
        >
          {headline}
        </div>

        {dateLabel ? (
          <div
            style={{
              marginTop: 48,
              opacity: titleProgress,
              padding: '12px 28px',
              borderRadius: 999,
              background: theme.cardBg,
              border: `1.5px solid ${theme.cardBorder}`,
              fontSize: 28,
              fontWeight: 600,
              color: theme.textMuted,
            }}
          >
            {dateLabel}
          </div>
        ) : null}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

interface OutroCardProps {
  channelName: string;
  title: string;
  cta: string;
  theme: ThemePalette;
}

export const OutroCard: React.FC<OutroCardProps> = ({
  channelName,
  title,
  cta,
  theme,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const cardSpring = spring({frame, fps, config: {damping: 15, stiffness: 130}});
  const ctaSpring = spring({
    frame: Math.max(0, frame - 12),
    fps,
    config: {damping: 14, stiffness: 150},
  });
  const pulse = 1 + Math.sin(frame * 0.14) * 0.025;

  return (
    <AbsoluteFill>
      <AmbientBackground theme={theme} />
      <AbsoluteFill
        style={{
          padding: '120px 72px',
          justifyContent: 'center',
          alignItems: 'center',
          textAlign: 'center',
          fontFamily: FONT_FAMILY,
        }}
      >
        <div
          style={{
            opacity: cardSpring,
            transform: `scale(${interpolate(cardSpring, [0, 1], [0.9, 1])})`,
            background: theme.cardBg,
            border: `2px solid ${theme.cardBorder}`,
            borderRadius: 40,
            padding: '68px 56px',
            width: '100%',
            maxWidth: 900,
            boxShadow: '0 24px 64px rgba(0, 0, 0, 0.45)',
          }}
        >
          <div
            style={{
              fontSize: 32,
              fontWeight: 800,
              letterSpacing: '0.16em',
              color: theme.accent,
              marginBottom: 28,
            }}
          >
            {channelName}
          </div>

          <div
            style={{
              fontSize: 56,
              fontWeight: 800,
              lineHeight: 1.35,
              color: theme.textPrimary,
              marginBottom: 44,
            }}
          >
            {title}
          </div>

          <div
            style={{
              display: 'inline-block',
              opacity: ctaSpring,
              transform: `scale(${pulse})`,
              background: `linear-gradient(135deg, ${theme.accent}, ${theme.accentSecondary})`,
              color: theme.badgeText,
              fontSize: 34,
              fontWeight: 800,
              padding: '22px 48px',
              borderRadius: 999,
              boxShadow: `0 12px 36px ${theme.accent}55`,
            }}
          >
            {cta}
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
