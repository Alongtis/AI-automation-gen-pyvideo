import React from 'react';
import {AbsoluteFill, Audio, Series, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {AmbientBackground} from './components/AmbientBackground';
import {IntroCard, OutroCard} from './components/IntroOutro';
import {MushroomMascot} from './components/MushroomMascot';
import {
  ChecklistScene,
  HeroChipsScene,
  NumberedListScene,
  QuoteCardScene,
  StatBarsScene,
  VsCompareScene,
} from './components/Scenes';
import {SubtitleBar} from './components/SubtitleBar';
import {FONT_FAMILY, getSceneTheme, getTheme} from './themes';
import type {
  ChecklistData,
  HeroChipsData,
  NewsVideoProps,
  NumberedListData,
  QuoteCardData,
  StatBarsData,
  StoryboardSceneProps,
  VsCompareData,
} from './types';

const SceneRenderer: React.FC<{
  scene: StoryboardSceneProps;
  themeName: string;
  channelName: string;
  badge: string;
  sceneIndex: number;
  totalScenes: number;
}> = ({scene, themeName, channelName, badge, sceneIndex, totalScenes}) => {
  const theme = getSceneTheme(themeName, scene.accent_override);
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const totalFrames = Math.max(45, scene.durationInFrames || 90);
  const speakingEndFrame = Math.max(15, totalFrames - Math.round(fps * 0.35));
  const hasNarration = Boolean(scene.narration && scene.narration.trim().length > 0);
  const isSpeaking = hasNarration && frame >= 3 && frame <= speakingEndFrame;

  // Deterministic syllable-like speech volume envelope (0..1)
  const rawEnvelope = isSpeaking
    ? 0.45 + 0.35 * Math.sin(frame * 0.52 + sceneIndex) + 0.2 * Math.sin(frame * 1.13)
    : 0;
  const volume = Math.max(0, Math.min(1, rawEnvelope));

  const isFullscreenDataScene = scene.type === 'stat_bars' || scene.type === 'vs_compare';
  const showMascot =
    typeof scene.show_mascot === 'boolean' ? scene.show_mascot : !isFullscreenDataScene;
  const mascotSide = scene.mascot_side || (sceneIndex % 2 === 0 ? 'left' : 'right');
  const beatMood = scene.beat_mood || undefined;
  const moodChangeFrame = beatMood && beatMood !== (scene.mood || 'normal')
    ? Math.round(totalFrames * 0.48)
    : -1;

  const renderContent = () => {
    const commonProps = {
      theme,
      durationInFrames: totalFrames,
      narration: scene.narration,
      imageSrc: scene.imageSrc,
      emphasis: scene.emphasis,
      showMascot,
    };

    switch (scene.type) {
      case 'hero_chips':
        return <HeroChipsScene data={scene.data as unknown as HeroChipsData} {...commonProps} />;
      case 'numbered_list':
        return (
          <NumberedListScene data={scene.data as unknown as NumberedListData} {...commonProps} />
        );
      case 'vs_compare':
        return <VsCompareScene data={scene.data as unknown as VsCompareData} {...commonProps} />;
      case 'stat_bars':
        return <StatBarsScene data={scene.data as unknown as StatBarsData} {...commonProps} />;
      case 'checklist':
        return <ChecklistScene data={scene.data as unknown as ChecklistData} {...commonProps} />;
      case 'quote_card':
      default:
        return <QuoteCardScene data={scene.data as unknown as QuoteCardData} {...commonProps} />;
    }
  };

  return (
    <AbsoluteFill>
      <AmbientBackground theme={theme} imageSrc={scene.imageSrc} />

      {/* Top safe header bar (>= 64px margin) */}
      <div
        style={{
          position: 'absolute',
          top: 72,
          left: 68,
          right: 68,
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          fontFamily: FONT_FAMILY,
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            fontSize: 26,
            fontWeight: 800,
            letterSpacing: '0.08em',
            color: theme.textMuted,
          }}
        >
          <span
            style={{
              width: 12,
              height: 12,
              borderRadius: '50%',
              background: theme.accent,
            }}
          />
          {channelName}
        </div>
        <div
          style={{
            padding: '8px 20px',
            borderRadius: 999,
            background: theme.cardBg,
            border: `1.5px solid ${theme.cardBorder}`,
            fontSize: 24,
            fontWeight: 700,
            color: theme.accent,
          }}
        >
          {badge} • {sceneIndex + 1}/{totalScenes}
        </div>
      </div>

      {renderContent()}

      <MushroomMascot
        mood={scene.mood || 'normal'}
        beatMood={beatMood}
        moodChangeFrame={moodChangeFrame}
        isSpeaking={isSpeaking}
        volume={volume}
        narration={scene.narration}
        durationInFrames={totalFrames}
        visible={showMascot}
        side={mascotSide}
      />

      <SubtitleBar
        narration={scene.narration}
        durationInFrames={scene.durationInFrames}
        theme={theme}
      />

      {scene.audioSrc ? <Audio src={staticFile(scene.audioSrc)} /> : null}
    </AbsoluteFill>
  );
};

export const NewsVideo: React.FC<NewsVideoProps> = (props) => {
  const resolvedThemeName = props.theme_id || props.theme;
  const theme = getTheme(resolvedThemeName);
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const progressPct = Math.min(100, (frame / Math.max(1, durationInFrames)) * 100);

  return (
    <AbsoluteFill style={{backgroundColor: theme.bgTop}}>
      <Series>
        <Series.Sequence durationInFrames={Math.max(30, props.introDurationInFrames || 60)}>
          <IntroCard
            channelName={props.channel_name || 'ALONG TECH NEWS'}
            badge={props.badge || 'ข่าวเด่น AI'}
            headline={props.headline}
            dateLabel={props.date_label || ''}
            theme={theme}
          />
        </Series.Sequence>

        {props.scenes.map((scene, idx) => (
          <Series.Sequence
            key={`${scene.type}-${idx}`}
            durationInFrames={Math.max(45, scene.durationInFrames || 90)}
          >
            <SceneRenderer
              scene={scene}
              themeName={resolvedThemeName}
              channelName={props.channel_name || 'ALONG TECH NEWS'}
              badge={props.badge || 'ข่าวเด่น AI'}
              sceneIndex={idx}
              totalScenes={props.scenes.length}
            />
          </Series.Sequence>
        ))}

        <Series.Sequence durationInFrames={Math.max(45, props.outroDurationInFrames || 90)}>
          <OutroCard
            channelName={props.channel_name || 'ALONG TECH NEWS'}
            title={props.outro?.title || 'อัปเดตข่าวเทคโนโลยีทุกวัน'}
            cta={props.outro?.cta || 'กดติดตามไว้ไม่พลาดทุกเทรนด์ AI'}
            theme={theme}
          />
        </Series.Sequence>
      </Series>

      {/* Subtle top progress indicator */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: 0,
          right: 0,
          height: 8,
          background: 'rgba(255,255,255,0.08)',
        }}
      >
        <div
          style={{
            width: `${progressPct}%`,
            height: '100%',
            background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
