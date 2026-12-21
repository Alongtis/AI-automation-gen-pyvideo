import React from 'react';
import {Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {THEME_COLORS} from '../theme';

export type MascotMood = 'normal' | 'excited' | 'surprised';

export interface MushroomMascotProps {
  mood?: MascotMood;
  isSpeaking?: boolean;
  volume?: number;
  visible?: boolean;
  size?: number;
}

const SPRITES = {
  idle: staticFile('mascot/idle.png'),
  speaking: staticFile('mascot/speaking.png'),
  excited: staticFile('mascot/excited.png'),
  surprised: staticFile('mascot/surprised.png'),
} as const;

export const MushroomMascot: React.FC<MushroomMascotProps> = ({
  mood = 'normal',
  isSpeaking = false,
  volume = 0,
  visible = true,
  size = 256,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  if (!visible) {
    return null;
  }

  const clampedVolume = Math.max(0, Math.min(1, Number.isFinite(volume) ? volume : 0));

  const enter = spring({
    frame,
    fps,
    config: {damping: 16, stiffness: 130},
  });

  // Smooth idle breathing cycle
  const breathPhase = (frame / Math.max(1, fps)) * Math.PI * 1.2;
  const breathY = Math.sin(breathPhase) * 4;
  const breathScaleY = 1 + Math.sin(breathPhase) * 0.018;
  const breathScaleX = 1 - Math.sin(breathPhase) * 0.01;

  // Smooth, natural VTuber-style speech bounce & squash-and-stretch (no jarring pose flicker)
  const speechWave = isSpeaking
    ? 0.5 + 0.5 * Math.sin((frame / Math.max(1, fps)) * Math.PI * 5.2)
    : 0;
  const activeEnergy = isSpeaking ? clampedVolume * (0.65 + 0.35 * speechWave) : 0;

  const bounceY = -activeEnergy * 11;
  const squashY = 1 + activeEnergy * 0.045;
  const squashX = 1 - activeEnergy * 0.022;
  const tiltDeg = isSpeaking
    ? Math.sin((frame / Math.max(1, fps)) * Math.PI * 2.1) * (1.8 * Math.max(0.35, clampedVolume))
    : Math.sin(breathPhase * 0.5) * 0.9;

  // Hold the active mood/speaking sprite smoothly during speech and crossfade gently with idle
  const activeSprite =
    mood === 'excited'
      ? SPRITES.excited
      : mood === 'surprised'
        ? SPRITES.surprised
        : SPRITES.speaking;

  const showActivePose = mood !== 'normal' || isSpeaking;
  const activeOpacity = showActivePose
    ? interpolate(enter, [0, 1], [0.6, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})
    : 0;
  const idleOpacity = 1 - activeOpacity;

  const enterY = interpolate(enter, [0, 1], [54, 0]);
  const enterScale = interpolate(enter, [0, 1], [0.84, 1]);
  const glowColor = mood === 'excited' ? THEME_COLORS.primary : THEME_COLORS.accent;
  const filterShadow = `drop-shadow(0 12px 24px rgba(11, 22, 38, 0.72)) drop-shadow(0 0 ${isSpeaking ? 14 : 7}px ${glowColor}4D)`;

  return (
    <div
      style={{
        position: 'absolute',
        right: 32,
        bottom: 264,
        width: size,
        height: size,
        pointerEvents: 'none',
        zIndex: 20,
        opacity: enter,
        transform: `translateY(${enterY + breathY + bounceY}px) scale(${enterScale * breathScaleX * squashX}, ${enterScale * breathScaleY * squashY}) rotate(${tiltDeg}deg)`,
        transformOrigin: 'center bottom',
      }}
    >
      {idleOpacity > 0.01 ? (
        <Img
          src={SPRITES.idle}
          style={{
            position: 'absolute',
            inset: 0,
            width: '100%',
            height: '100%',
            objectFit: 'contain',
            opacity: idleOpacity,
            filter: filterShadow,
          }}
        />
      ) : null}
      {activeOpacity > 0.01 ? (
        <Img
          src={activeSprite}
          style={{
            position: 'absolute',
            inset: 0,
            width: '100%',
            height: '100%',
            objectFit: 'contain',
            opacity: activeOpacity,
            filter: filterShadow,
          }}
        />
      ) : null}
    </div>
  );
};
