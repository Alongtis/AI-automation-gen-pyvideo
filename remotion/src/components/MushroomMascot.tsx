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
  size = 260,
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
    config: {damping: 14, stiffness: 150},
  });

  // Gentle idle breathing cycle
  const breathPhase = (frame / Math.max(1, fps)) * Math.PI * 1.4;
  const breathY = Math.sin(breathPhase) * 5;
  const breathScaleY = 1 + Math.sin(breathPhase) * 0.022;
  const breathScaleX = 1 - Math.sin(breathPhase) * 0.012;

  // Audio-reactive bounce and subtle head tilt
  const activeVolume = isSpeaking ? Math.max(0.18, clampedVolume) : clampedVolume * 0.25;
  const bounceY = -activeVolume * 16;
  const bounceScale = 1 + activeVolume * 0.07;
  const tiltDeg = isSpeaking
    ? Math.sin(frame * 0.45) * (2.8 * activeVolume)
    : Math.sin(breathPhase * 0.5) * 1.2;

  // Mouth / expression sprite switching
  const mouthToggle = Math.floor(frame / 4) % 2 === 0;
  let spriteSrc: string = SPRITES.idle;

  if (mood === 'excited') {
    spriteSrc =
      isSpeaking && clampedVolume > 0.35 && Math.floor(frame / 4) % 3 === 1
        ? SPRITES.speaking
        : SPRITES.excited;
  } else if (mood === 'surprised') {
    spriteSrc =
      isSpeaking && clampedVolume > 0.35 && Math.floor(frame / 4) % 3 === 1
        ? SPRITES.speaking
        : SPRITES.surprised;
  } else if (isSpeaking && clampedVolume > 0.08) {
    spriteSrc = mouthToggle ? SPRITES.speaking : SPRITES.idle;
  }

  const enterY = interpolate(enter, [0, 1], [64, 0]);
  const enterScale = interpolate(enter, [0, 1], [0.78, 1]);
  const glowColor =
    mood === 'excited'
      ? THEME_COLORS.primary
      : mood === 'surprised'
        ? THEME_COLORS.accent
        : THEME_COLORS.accent;

  return (
    <div
      style={{
        position: 'absolute',
        right: 36,
        bottom: 268,
        width: size,
        height: size,
        display: 'flex',
        alignItems: 'flex-end',
        justifyContent: 'center',
        pointerEvents: 'none',
        zIndex: 20,
        opacity: enter,
        transform: `translateY(${enterY + breathY + bounceY}px) scale(${enterScale * bounceScale * breathScaleX}, ${enterScale * bounceScale * breathScaleY}) rotate(${tiltDeg}deg)`,
        transformOrigin: 'center bottom',
      }}
    >
      <Img
        src={spriteSrc}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'contain',
          filter: `drop-shadow(0 12px 24px rgba(11, 22, 38, 0.72)) drop-shadow(0 0 ${isSpeaking ? 16 : 8}px ${glowColor}55)`,
        }}
      />
    </div>
  );
};
