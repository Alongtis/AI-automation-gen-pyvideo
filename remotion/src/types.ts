export type ThemeName =
  | 'editorial_light'
  | 'emerald_fintech'
  | 'amber_broadcast'
  | 'cobalt_minimal'
  | 'cyber_dark_cyan'
  | 'editorial_navy_red'
  | 'sunset_dark_orange'
  | 'emerald_tech_dark';

export type SceneType =
  | 'hero_chips'
  | 'numbered_list'
  | 'vs_compare'
  | 'stat_bars'
  | 'checklist'
  | 'quote_card';

export interface HeroChipsData {
  badge?: string;
  headline: string;
  subtitle?: string;
  chips: string[];
}

export interface NumberedListItem {
  number: string;
  title: string;
  desc?: string;
}

export interface NumberedListData {
  title: string;
  items: NumberedListItem[];
}

export interface VsCompareData {
  title: string;
  left_label: string;
  left_points: string[];
  right_label: string;
  right_points: string[];
}

export interface StatBarItem {
  label: string;
  value: string;
  percent: number;
  note?: string;
}

export interface StatBarsData {
  title: string;
  stats: StatBarItem[];
}

export interface ChecklistItem {
  title: string;
  desc?: string;
}

export interface ChecklistData {
  title: string;
  items: ChecklistItem[];
}

export interface QuoteCardData {
  tag?: string;
  quote: string;
  author?: string;
}

export type MascotMood = 'normal' | 'excited' | 'surprised';
export type MascotSide = 'left' | 'right';

export interface StoryboardSceneProps {
  type: SceneType;
  narration: string;
  data: Record<string, unknown>;
  mood?: MascotMood;
  beat_mood?: MascotMood | '';
  emphasis?: string;
  accent_override?: string;
  show_mascot?: boolean;
  mascot_side?: MascotSide;
  durationInFrames: number;
  audioSrc?: string | null;
  imageSrc?: string | null;
}

export interface OutroProps {
  title: string;
  cta: string;
}

export interface NewsVideoProps {
  theme: ThemeName;
  theme_id?: ThemeName;
  badge: string;
  headline: string;
  date_label: string;
  channel_name: string;
  fps: number;
  introDurationInFrames: number;
  outroDurationInFrames: number;
  scenes: StoryboardSceneProps[];
  outro: OutroProps;
}
