import React from 'react';
import {Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {THEME_COLORS} from '../theme';
import type {MascotMood, MascotSide} from '../types';

export type {MascotMood, MascotSide};

export interface MushroomMascotProps {
  mood?: MascotMood;
  beatMood?: MascotMood;
  moodChangeFrame?: number;
  isSpeaking?: boolean;
  volume?: number;
  narration?: string;
  durationInFrames?: number;
  visible?: boolean;
  side?: MascotSide;
  size?: number;
}

const SPRITES = {
  idle: staticFile('mascot/idle.png'),
  speaking: staticFile('mascot/speaking.png'),
  excited: staticFile('mascot/excited.png'),
  surprised: staticFile('mascot/surprised.png'),
} as const;

function spriteForMood(mood: MascotMood, speaking: boolean): string {
  if (mood === 'excited') return SPRITES.excited;
  if (mood === 'surprised') return SPRITES.surprised;
  return speaking ? SPRITES.speaking : SPRITES.idle;
}

/**
 * Derive a deterministic syllable/pause gate from `narration` so the mascot closes its mouth
 * during natural word spaces/pauses and moves briskly during spoken Thai syllables.
 */
function getNarrationPauseGate(
  narration: string | undefined,
  frame: number,
  durationInFrames: number,
  fps: number
): number {
  const text = (narration || '').trim();
  if (!text) {
    const t = frame / Math.max(1, fps);
    return Math.sin(t * Math.PI * 1.35) > -0.62 ? 1 : 0;
  }
  const speakingSpan = Math.max(15, durationInFrames - Math.round(fps * 0.35));
  const progress = Math.max(0, Math.min(0.999, frame / speakingSpan));
  const charIdx = Math.floor(progress * text.length);
  const ch = text[charIdx] || '';
  if (/[\s,.;:!?()\-–—]/.test(ch)) {
    return 0;
  }
  return 1;
}

export const MushroomMascot: React.FC<MushroomMascotProps> = ({
  mood = 'normal',
  beatMood,
  moodChangeFrame = -1,
  isSpeaking = false,
  volume = 0,
  narration,
  durationInFrames = 90,
  visible = true,
  side = 'left',
  size = 216,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  if (!visible) {
    return null;
  }

  const safeFps = Math.max(1, fps);
  const t = frame / safeFps;
  const clampedVolume = Math.max(0, Math.min(1, Number.isFinite(volume) ? volume : 0));

  // Smooth spring entrance
  const enter = spring({
    frame,
    fps: safeFps,
    config: {damping: 15, stiffness: 140},
  });

  // Independent micro-motions: gentle idle breathing + slow tilt/sway
  const breathPhase = t * Math.PI * 1.15;
  const breathY = Math.sin(breathPhase) * 3.8;
  const breathScaleY = 1 + Math.sin(breathPhase) * 0.016;
  const breathScaleX = 1 - Math.sin(breathPhase) * 0.009;
  const swayDeg = Math.sin(t * Math.PI * 0.85 + 0.6) * 1.35;
  const swayX = Math.sin(t * Math.PI * 0.7) * 3.0;

  // Brisk, natural lip-sync cadence driven by narration spaces + syllable wave + volume
  const pauseGate = getNarrationPauseGate(narration, frame, durationInFrames, safeFps);
  const syllableWave =
    Math.sin(t * Math.PI * 8.6) * 0.62 + Math.sin(t * Math.PI * 13.4 + 0.9) * 0.38;
  const rawMouthSignal =
    isSpeaking && clampedVolume > 0.06 ? syllableWave * pauseGate : -1;

  // Smooth 2-3 frame crossfade between closed (0) and open (1)
  const mouthOpen = interpolate(rawMouthSignal, [-0.18, 0.22], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Soft spring-like speech bounce (never jerky)
  const beatStep = Math.floor(frame / 7);
  const beatSpring = spring({
    frame: frame - beatStep * 7,
    fps: safeFps,
    config: {damping: 16, stiffness: 180, mass: 0.7},
  });
  const speechEnergy = isSpeaking
    ? clampedVolume * (0.35 + 0.65 * mouthOpen) * (0.8 + 0.2 * beatSpring)
    : 0;

  const bounceY = -speechEnergy * 9.5;
  const squashY = 1 + speechEnergy * 0.038;
  const squashX = 1 - speechEnergy * 0.018;
  const talkTiltDeg = isSpeaking ? Math.sin(t * Math.PI * 2.6) * (1.4 * clampedVolume) : 0;

  // Mood transition crossfade + short 5-frame pop when switching mood -> beatMood
  const hasBeatShift = Boolean(beatMood && beatMood !== mood && moodChangeFrame > 0);
  const moodBlend = hasBeatShift
    ? interpolate(frame, [moodChangeFrame, moodChangeFrame + 5], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      })
    : 0;

  const moodPopSpring =
    hasBeatShift && frame >= moodChangeFrame
      ? spring({
          frame: frame - moodChangeFrame,
          fps: safeFps,
          config: {damping: 12, stiffness: 220, mass: 0.65},
        })
      : 0;
  const moodPopScale =
    hasBeatShift && frame >= moodChangeFrame
      ? 1 + Math.sin(moodPopSpring * Math.PI) * 0.085
      : 1;

  const currentMood: MascotMood =
    hasBeatShift && moodBlend >= 0.5 && beatMood ? beatMood : mood;

  // Compute layered sprite opacities for smooth crossfade
  const baseOpenSprite = spriteForMood(mood, true);
  const targetOpenSprite = beatMood ? spriteForMood(beatMood, true) : baseOpenSprite;

  // When mood is normal, mouthOpen blends idle <-> speaking.
  // When mood is excited/surprised, mouthOpen blends idle (brief close) <-> mood sprite so mouth still visibly talks!
  const activeWeight = isSpeaking ? mouthOpen : currentMood === 'normal' ? 0 : 0.88;
  const idleOpacity = 1 - activeWeight;
  const baseActiveOpacity = activeWeight * (1 - moodBlend);
  const targetActiveOpacity = activeWeight * moodBlend;

  const enterY = interpolate(enter, [0, 1], [48, 0]);
  const enterScale = interpolate(enter, [0, 1], [0.85, 1]);
  const glowColor = currentMood === 'excited' ? THEME_COLORS.primary : THEME_COLORS.accent;
  const filterShadow = `drop-shadow(0 12px 24px rgba(11, 22, 38, 0.78)) drop-shadow(0 0 ${isSpeaking ? 14 : 7}px ${glowColor}52)`;

  const horizontalPos: React.CSSProperties =
    side === 'right' ? {right: 96} : {left: 32};

  return (
    <div
      style={{
        position: 'absolute',
        ...horizontalPos,
        bottom: 248,
        width: size,
        height: size,
        pointerEvents: 'none',
        zIndex: 25,
        opacity: enter,
        transform: `translate(${swayX}px, ${enterY + breathY + bounceY}px) scale(${enterScale * breathScaleX * squashX * moodPopScale}, ${enterScale * breathScaleY * squashY * moodPopScale}) rotate(${swayDeg + talkTiltDeg}deg)`,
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
      {baseActiveOpacity > 0.01 ? (
        <Img
          src={baseOpenSprite}
          style={{
            position: 'absolute',
            inset: 0,
            width: '100%',
            height: '100%',
            objectFit: 'contain',
            opacity: baseActiveOpacity,
            filter: filterShadow,
          }}
        />
      ) : null}
      {targetActiveOpacity > 0.01 && targetOpenSprite !== baseOpenSprite ? (
        <Img
          src={targetOpenSprite}
          style={{
            position: 'absolute',
            inset: 0,
            width: '100%',
            height: '100%',
            objectFit: 'contain',
            opacity: targetActiveOpacity,
            filter: filterShadow,
          }}
        />
      ) : null}
    </div>
  );
};
