import {loadFont} from '@remotion/google-fonts/NotoSansThai';
import type {ThemeName} from './types';

// Load Noto Sans Thai for crisp Thai typography everywhere (zero tofu boxes)
const notoThai = loadFont('normal', {
  weights: ['400', '600', '700', '800'],
  subsets: ['thai', 'latin'],
});

export const FONT_FAMILY = `${notoThai.fontFamily}, "Noto Sans Thai", "Noto Sans", sans-serif`;

export interface ThemePalette {
  name: ThemeName;
  bgTop: string;
  bgBottom: string;
  accent: string;
  accentSoft: string;
  accentSecondary: string;
  cardBg: string;
  cardBorder: string;
  textPrimary: string;
  textMuted: string;
  badgeText: string;
  gridColor: string;
  danger: string;
  success: string;
}

export const THEMES: Record<ThemeName, ThemePalette> = {
  cyber_dark_cyan: {
    name: 'cyber_dark_cyan',
    bgTop: '#060B18',
    bgBottom: '#0B1A30',
    accent: '#00E5FF',
    accentSoft: 'rgba(0, 229, 255, 0.16)',
    accentSecondary: '#7C4DFF',
    cardBg: 'rgba(13, 25, 48, 0.78)',
    cardBorder: 'rgba(0, 229, 255, 0.30)',
    textPrimary: '#F8FAFC',
    textMuted: '#B6C6DC',
    badgeText: '#04121F',
    gridColor: 'rgba(0, 229, 255, 0.07)',
    danger: '#FF5C77',
    success: '#22E5A0',
  },
  editorial_navy_red: {
    name: 'editorial_navy_red',
    bgTop: '#0B1626',
    bgBottom: '#172338',
    accent: '#FF3B4E',
    accentSoft: 'rgba(255, 59, 78, 0.18)',
    accentSecondary: '#F59E0B',
    cardBg: 'rgba(17, 29, 48, 0.84)',
    cardBorder: 'rgba(255, 59, 78, 0.35)',
    textPrimary: '#FFFFFF',
    textMuted: '#CBD5E1',
    badgeText: '#FFFFFF',
    gridColor: 'rgba(255, 255, 255, 0.05)',
    danger: '#FF5263',
    success: '#34D399',
  },
  sunset_dark_orange: {
    name: 'sunset_dark_orange',
    bgTop: '#120D14',
    bgBottom: '#261419',
    accent: '#FF7A18',
    accentSoft: 'rgba(255, 122, 24, 0.18)',
    accentSecondary: '#FACC15',
    cardBg: 'rgba(32, 19, 26, 0.82)',
    cardBorder: 'rgba(255, 122, 24, 0.35)',
    textPrimary: '#FFFBEB',
    textMuted: '#E2C8BC',
    badgeText: '#1A0B02',
    gridColor: 'rgba(255, 122, 24, 0.07)',
    danger: '#FB7185',
    success: '#4ADE80',
  },
  emerald_tech_dark: {
    name: 'emerald_tech_dark',
    bgTop: '#051512',
    bgBottom: '#0B2722',
    accent: '#10B981',
    accentSoft: 'rgba(16, 185, 129, 0.18)',
    accentSecondary: '#38BDF8',
    cardBg: 'rgba(10, 34, 29, 0.82)',
    cardBorder: 'rgba(16, 185, 129, 0.34)',
    textPrimary: '#F0FDF4',
    textMuted: '#B2D8CC',
    badgeText: '#022016',
    gridColor: 'rgba(16, 185, 129, 0.07)',
    danger: '#F87171',
    success: '#34D399',
  },
};

export function getTheme(name?: string): ThemePalette {
  if (name && name in THEMES) {
    return THEMES[name as ThemeName];
  }
  return THEMES.cyber_dark_cyan;
}
