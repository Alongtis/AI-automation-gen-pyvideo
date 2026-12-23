import React from 'react';
import {AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame} from 'remotion';
import type {ThemePalette} from '../themes';

interface AmbientBackgroundProps {
  theme: ThemePalette;
  imageSrc?: string | null;
}

export const AmbientBackground: React.FC<AmbientBackgroundProps> = ({theme, imageSrc}) => {
  const frame = useCurrentFrame();

  const orb1X = Math.sin(frame * 0.018) * 90;
  const orb1Y = Math.cos(frame * 0.014) * 65;
  const orb2X = Math.cos(frame * 0.015) * 100;
  const orb2Y = Math.sin(frame * 0.019) * 75;
  const centerPulse = 0.92 + Math.sin(frame * 0.04) * 0.08;
  const imgScale = interpolate(frame, [0, 240], [1.04, 1.12], {
    extrapolateRight: 'clamp',
  });
  const imgPanX = interpolate(frame, [0, 240], [-10, 10], {
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(175deg, ${theme.bgTop} 0%, ${theme.bgBottom} 55%, ${theme.bgTop} 100%)`,
        overflow: 'hidden',
      }}
    >
      {/* Optional supporting photo blended softly behind motion graphics */}
      {imageSrc ? (
        <AbsoluteFill style={{opacity: theme.isLight ? 0.1 : 0.14}}>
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
              background: `linear-gradient(180deg, ${theme.bgTop}E6 0%, ${theme.bgTop}B8 45%, ${theme.bgTop}F2 100%)`,
            }}
          />
        </AbsoluteFill>
      ) : null}

      {/* Soft central radial spotlight behind cards (clean dark-mode depth, zero clutter) */}
      <div
        style={{
          position: 'absolute',
          width: 1020,
          height: 1020,
          left: '50%',
          top: '44%',
          transform: `translate(-50%, -50%) scale(${centerPulse})`,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${theme.accent}${theme.isLight ? '16' : '24'} 0%, transparent 68%)`,
          pointerEvents: 'none',
        }}
      />

      {/* Drifting ambient orbs */}
      <div
        style={{
          position: 'absolute',
          width: 720,
          height: 720,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${theme.accent}${theme.isLight ? '1A' : '26'} 0%, transparent 66%)`,
          top: -180 + orb1Y,
          right: -200 + orb1X,
          pointerEvents: 'none',
        }}
      />
      <div
        style={{
          position: 'absolute',
          width: 780,
          height: 780,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${theme.accentSecondary}${theme.isLight ? '14' : '20'} 0%, transparent 68%)`,
          bottom: -160 + orb2Y,
          left: -220 + orb2X,
          pointerEvents: 'none',
        }}
      />

      {/* Subtle vignette to make foreground cards and big typography pop */}
      <AbsoluteFill
        style={{
          background: theme.isLight
            ? 'radial-gradient(circle at 50% 45%, transparent 58%, rgba(15,23,42,0.08) 100%)'
            : 'radial-gradient(circle at 50% 42%, transparent 46%, rgba(0,0,0,0.46) 100%)',
          pointerEvents: 'none',
        }}
      />
    </AbsoluteFill>
  );
};
