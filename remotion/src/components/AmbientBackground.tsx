import React from 'react';
import {AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame} from 'remotion';
import type {ThemePalette} from '../themes';

interface AmbientBackgroundProps {
  theme: ThemePalette;
  imageSrc?: string | null;
}

export const AmbientBackground: React.FC<AmbientBackgroundProps> = ({theme, imageSrc}) => {
  const frame = useCurrentFrame();

  const orb1X = Math.sin(frame * 0.018) * 110;
  const orb1Y = Math.cos(frame * 0.014) * 80;
  const orb2X = Math.cos(frame * 0.015) * 120;
  const orb2Y = Math.sin(frame * 0.019) * 90;
  const gridOffset = (frame * 0.8) % 64;
  const floorScroll = (frame * 2.2) % 72;
  const sweepX = interpolate(frame % 150, [0, 150], [-420, 1480]);
  const imgScale = interpolate(frame, [0, 240], [1.04, 1.14], {
    extrapolateRight: 'clamp',
  });
  const imgPanX = interpolate(frame, [0, 240], [-14, 14], {
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(165deg, ${theme.bgTop} 0%, ${theme.bgBottom} 100%)`,
        overflow: 'hidden',
      }}
    >
      {/* Optional supporting photo blended softly behind motion graphics with Ken Burns pan */}
      {imageSrc ? (
        <AbsoluteFill style={{opacity: theme.isLight ? 0.14 : 0.22}}>
          <Img
            src={staticFile(imageSrc)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              transform: `scale(${imgScale}) translateX(${imgPanX}px)`,
              filter: 'blur(3px) saturate(1.15)',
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

      {/* Glowing ambient orbs */}
      <div
        style={{
          position: 'absolute',
          width: 700,
          height: 700,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${theme.accent}${theme.isLight ? '22' : '38'} 0%, transparent 66%)`,
          top: -140 + orb1Y,
          right: -180 + orb1X,
          filter: 'blur(28px)',
        }}
      />
      <div
        style={{
          position: 'absolute',
          width: 760,
          height: 760,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${theme.accentSecondary}${theme.isLight ? '1D' : '2E'} 0%, transparent 68%)`,
          bottom: -160 + orb2Y,
          left: -200 + orb2X,
          filter: 'blur(36px)',
        }}
      />

      {/* Diagonal soft light sweep */}
      <div
        style={{
          position: 'absolute',
          top: -200,
          left: sweepX,
          width: 260,
          height: 2400,
          background: `linear-gradient(90deg, transparent, ${theme.accent}${theme.isLight ? '14' : '18'}, transparent)`,
          transform: 'rotate(18deg)',
          pointerEvents: 'none',
        }}
      />

      {/* 3D perspective studio floor grid (reference-style kinetic depth) */}
      <div
        style={{
          position: 'absolute',
          left: -260,
          right: -260,
          bottom: -90,
          height: 540,
          perspective: '420px',
          pointerEvents: 'none',
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            width: '100%',
            height: '160%',
            transform: 'rotateX(68deg)',
            transformOrigin: 'center top',
            backgroundImage: `linear-gradient(${theme.floorGridColor} 1.5px, transparent 1.5px), linear-gradient(90deg, ${theme.floorGridColor} 1.5px, transparent 1.5px)`,
            backgroundSize: '72px 72px',
            backgroundPosition: `0px ${floorScroll}px`,
            maskImage: 'linear-gradient(180deg, transparent 0%, rgba(0,0,0,0.85) 36%, rgba(0,0,0,1) 100%)',
            WebkitMaskImage:
              'linear-gradient(180deg, transparent 0%, rgba(0,0,0,0.85) 36%, rgba(0,0,0,1) 100%)',
          }}
        />
      </div>

      {/* Subtle vignette for contrast */}
      <AbsoluteFill
        style={{
          background: theme.isLight
            ? 'radial-gradient(circle at 50% 45%, transparent 55%, rgba(15,23,42,0.08) 100%)'
            : 'radial-gradient(circle at 50% 42%, transparent 48%, rgba(0,0,0,0.42) 100%)',
          pointerEvents: 'none',
        }}
      />
    </AbsoluteFill>
  );
};
