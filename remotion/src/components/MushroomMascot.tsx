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
  const safeFps = Math.max(1, fps);
  const t = frame / safeFps;

  const enter = spring({
    frame,
    fps: safeFps,
    config: {damping: 16, stiffness: 130},
  });

  // Smooth idle breathing cycle
  const breathPhase = t * Math.PI * 1.2;
  const breathY = Math.sin(breathPhase) * 4;
  const breathScaleY = 1 + Math.sin(breathPhase) * 0.018;
  const breathScaleX = 1 - Math.sin(breathPhase) * 0.01;

  // Natural syllable-paced mouth open/close signal with brief phrase pauses
  const syllableWave = Math.sin(t * Math.PI * 6.4) * 0.65 + Math.sin(t * Math.PI * 10.6) * 0.35;
  const phrasePauseGate = Math.sin(t * Math.PI * 1.15) > -0.65 ? 1 : 0;
  const rawMouthSignal = isSpeaking && clampedVolume > 0.08 ? syllableWave * phrasePauseGate : -1;

  // Smooth crossfade (0 = mouth closed / idle, 1 = mouth open / speaking)
  const mouthOpen = interpolate(rawMouthSignal, [-0.15, 0.25], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Gentle speech bounce & squash-and-stretch synced with mouth open
  const activeEnergy = isSpeaking ? clampedVolume * (0.45 + 0.55 * mouthOpen) : 0;
  const bounceY = -activeEnergy * 11;
  const squashY = 1 + activeEnergy * 0.045;
  const squashX = 1 - activeEnergy * 0.022;
  const tiltDeg = isSpeaking
    ? Math.sin(t * Math.PI * 2.1) * (1.8 * Math.max(0.35, clampedVolume))
    : Math.sin(breathPhase * 0.5) * 0.9;

  const openMouthSprite =
    mood === 'excited'
      ? SPRITES.excited
      : mood === 'surprised'
        ? SPRITES.surprised
        : SPRITES.speaking;

  const activeOpacity = isSpeaking ? mouthOpen : mood === 'normal' ? 0 : 0.9;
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
          src={openMouthSprite}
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
