import React from 'react';
import {AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame} from 'remotion';
import type {ThemePalette} from '../themes';

interface AmbientBackgroundProps {
  theme: ThemePalette;
  imageSrc?: string | null;
}

export const AmbientBackground: React.FC<AmbientBackgroundProps> = ({theme, imageSrc}) => {
  const frame = useCurrentFrame();

  const orb1X = Math.sin(frame * 0.014) * 90;
  const orb1Y = Math.cos(frame * 0.011) * 70;
  const orb2X = Math.cos(frame * 0.012) * 110;
  const orb2Y = Math.sin(frame * 0.015) * 80;
  const gridOffset = (frame * 0.6) % 64;
  const imgScale = interpolate(frame, [0, 240], [1.04, 1.12], {
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(165deg, ${theme.bgTop} 0%, ${theme.bgBottom} 100%)`,
        overflow: 'hidden',
      }}
    >
      {/* Optional supporting AI illustration blended softly behind motion graphics */}
      {imageSrc ? (
        <AbsoluteFill style={{opacity: 0.24}}>
          <Img
            src={staticFile(imageSrc)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              transform: `scale(${imgScale})`,
              filter: 'blur(3px) saturate(1.1)',
            }}
          />
          <AbsoluteFill
            style={{
              background: `linear-gradient(180deg, ${theme.bgTop}CC 0%, ${theme.bgTop}88 45%, ${theme.bgBottom}EE 100%)`,
            }}
          />
        </AbsoluteFill>
      ) : null}

      {/* Drifting tech grid */}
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
          width: 680,
          height: 680,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${theme.accent}33 0%, transparent 68%)`,
          top: -120 + orb1Y,
          right: -180 + orb1X,
          filter: 'blur(24px)',
        }}
      />
      <div
        style={{
          position: 'absolute',
          width: 720,
          height: 720,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${theme.accentSecondary}2E 0%, transparent 70%)`,
          bottom: -140 + orb2Y,
          left: -200 + orb2X,
          filter: 'blur(32px)',
        }}
      />
    </AbsoluteFill>
  );
};
