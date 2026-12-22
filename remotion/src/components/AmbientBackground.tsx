import React from 'react';
import {AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame} from 'remotion';
import type {ThemePalette} from '../themes';

interface AmbientBackgroundProps {
  theme: ThemePalette;
  imageSrc?: string | null;
}

const FLOOR_VERTICAL_LINES = [-6, -5, -4, -3, -2, -1, 0, 1, 2, 3, 4, 5, 6];
const FLOOR_HORIZONTAL_COUNT = 8;

export const AmbientBackground: React.FC<AmbientBackgroundProps> = ({theme, imageSrc}) => {
  const frame = useCurrentFrame();

  const orb1X = Math.sin(frame * 0.018) * 100;
  const orb1Y = Math.cos(frame * 0.014) * 70;
  const orb2X = Math.cos(frame * 0.015) * 110;
  const orb2Y = Math.sin(frame * 0.019) * 80;
  const gridOffset = (frame * 0.8) % 64;
  const floorPhase = (frame * 0.028) % 1;
  const sweepX = interpolate(frame % 150, [0, 150], [-420, 1480]);
  const imgScale = interpolate(frame, [0, 240], [1.04, 1.13], {
    extrapolateRight: 'clamp',
  });
  const imgPanX = interpolate(frame, [0, 240], [-12, 12], {
    extrapolateRight: 'clamp',
  });

  // Vanishing point for fast 2D SVG perspective floor grid (zero CSS 3D/mask CPU overhead)
  const vanishX = 540;
  const horizonY = 1440;
  const floorBottomY = 1920;
  const floorHeight = floorBottomY - horizonY;

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(165deg, ${theme.bgTop} 0%, ${theme.bgBottom} 100%)`,
        overflow: 'hidden',
      }}
    >
      {/* Optional supporting photo blended softly behind motion graphics with Ken Burns pan */}
      {imageSrc ? (
        <AbsoluteFill style={{opacity: theme.isLight ? 0.14 : 0.2}}>
          <Img
            src={staticFile(imageSrc)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              transform: `scale(${imgScale}) translateX(${imgPanX}px)`,
            }}
          />
          <AbsoluteFill
            style={{
              background: `linear-gradient(180deg, ${theme.bgTop}CC 0%, ${theme.bgTop}88 45%, ${theme.bgBottom}EE 100%)`,
            }}
          />
        </AbsoluteFill>
      ) : null}

      {/* Drifting subtle backdrop grid */}
      <AbsoluteFill
        style={{
          backgroundImage: `linear-gradient(${theme.gridColor} 1px, transparent 1px), linear-gradient(90deg, ${theme.gridColor} 1px, transparent 1px)`,
          backgroundSize: '64px 64px',
          backgroundPosition: `0px ${gridOffset}px`,
          opacity: 0.9,
        }}
      />

      {/* Glowing ambient orbs (pure radial-gradient, no heavy CSS filter: blur) */}
      <div
        style={{
          position: 'absolute',
          width: 760,
          height: 760,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${theme.accent}${theme.isLight ? '20' : '32'} 0%, transparent 66%)`,
          top: -160 + orb1Y,
          right: -200 + orb1X,
        }}
      />
      <div
        style={{
          position: 'absolute',
          width: 820,
          height: 820,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${theme.accentSecondary}${theme.isLight ? '1A' : '2A'} 0%, transparent 68%)`,
          bottom: -180 + orb2Y,
          left: -220 + orb2X,
        }}
      />

      {/* Diagonal soft light sweep */}
      <div
        style={{
          position: 'absolute',
          top: -200,
          left: sweepX,
          width: 240,
          height: 2400,
          background: `linear-gradient(90deg, transparent, ${theme.accent}${theme.isLight ? '12' : '16'}, transparent)`,
          transform: 'rotate(18deg)',
          pointerEvents: 'none',
        }}
      />

      {/* Fast 2D SVG perspective studio floor grid */}
      <svg
        width="1080"
        height="1920"
        viewBox="0 0 1080 1920"
        style={{position: 'absolute', inset: 0, pointerEvents: 'none'}}
      >
        <defs>
          <linearGradient id="floorFade" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={theme.accent} stopOpacity="0" />
            <stop offset="35%" stopColor={theme.accent} stopOpacity={theme.isLight ? '0.22' : '0.32'} />
            <stop offset="100%" stopColor={theme.accent} stopOpacity={theme.isLight ? '0.32' : '0.45'} />
          </linearGradient>
        </defs>
        {FLOOR_VERTICAL_LINES.map((n) => (
          <line
            key={`v-${n}`}
            x1={vanishX + n * 48}
            y1={horizonY}
            x2={vanishX + n * 240}
            y2={floorBottomY}
            stroke="url(#floorFade)"
            strokeWidth="1.5"
          />
        ))}
        {Array.from({length: FLOOR_HORIZONTAL_COUNT}, (_, idx) => {
          const t = (idx + floorPhase) / FLOOR_HORIZONTAL_COUNT;
          const eased = t * t;
          const y = horizonY + eased * floorHeight;
          const opacity = Math.min(1, t * 1.15) * (theme.isLight ? 0.25 : 0.38);
          return (
            <line
              key={`h-${idx}`}
              x1={0}
              y1={y}
              x2={1080}
              y2={y}
              stroke={theme.accent}
              strokeOpacity={opacity}
              strokeWidth="1.5"
            />
          );
        })}
      </svg>

      {/* Subtle vignette for contrast */}
      <AbsoluteFill
        style={{
          background: theme.isLight
            ? 'radial-gradient(circle at 50% 45%, transparent 55%, rgba(15,23,42,0.08) 100%)'
            : 'radial-gradient(circle at 50% 42%, transparent 48%, rgba(0,0,0,0.40) 100%)',
          pointerEvents: 'none',
        }}
      />
    </AbsoluteFill>
  );
};
