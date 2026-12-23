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
  isLight: boolean;
  bgTop: string;
  bgBottom: string;
  accent: string;
  accentSoft: string;
  accentSecondary: string;
  headlineAccent: string;
  cardBg: string;
  cardActiveBg: string;
  cardBorder: string;
  textPrimary: string;
  textMuted: string;
  badgeText: string;
  subtitleBg: string;
  subtitleText: string;
  gridColor: string;
  floorGridColor: string;
  danger: string;
  success: string;
}

export const PRIMARY_THEME_IDS: readonly ThemeName[] = [
  'emerald_fintech',
  'editorial_light',
  'amber_broadcast',
  'cobalt_minimal',
];

export const THEMES: Record<ThemeName, ThemePalette> = {
  editorial_light: {
    name: 'editorial_light',
    isLight: true,
    bgTop: '#F4F7FB',
    bgBottom: '#E3ECF7',
    accent: '#E53935',
    accentSoft: 'rgba(229, 57, 53, 0.14)',
    accentSecondary: '#2563EB',
    headlineAccent: '#2563EB',
    cardBg: 'rgba(255, 255, 255, 0.92)',
    cardActiveBg: '#FFFFFF',
    cardBorder: 'rgba(15, 23, 42, 0.14)',
    textPrimary: '#0F172A',
    textMuted: '#475569',
    badgeText: '#FFFFFF',
    subtitleBg: 'rgba(15, 23, 42, 0.92)',
    subtitleText: '#FFFFFF',
    gridColor: 'rgba(15, 23, 42, 0.055)',
    floorGridColor: 'rgba(37, 99, 235, 0.22)',
    danger: '#DC2626',
    success: '#16A34A',
  },
  emerald_fintech: {
    name: 'emerald_fintech',
    isLight: false,
    bgTop: '#060D17',
    bgBottom: '#081C18',
    accent: '#2DD4BF',
    accentSoft: 'rgba(45, 212, 191, 0.18)',
    accentSecondary: '#34D399',
    headlineAccent: '#FBBF24',
    cardBg: 'rgba(13, 24, 38, 0.88)',
    cardActiveBg: 'rgba(13, 38, 44, 0.96)',
    cardBorder: 'rgba(45, 212, 191, 0.34)',
    textPrimary: '#F0FDF4',
    textMuted: '#A7F3D0',
    badgeText: '#031A0E',
    subtitleBg: 'rgba(4, 16, 10, 0.92)',
    subtitleText: '#FFFFFF',
    gridColor: 'rgba(34, 197, 94, 0.065)',
    floorGridColor: 'rgba(34, 197, 94, 0.32)',
    danger: '#FB7185',
    success: '#4ADE80',
  },
  amber_broadcast: {
    name: 'amber_broadcast',
    isLight: false,
    bgTop: '#160D05',
    bgBottom: '#2B1807',
    accent: '#F59E0B',
    accentSoft: 'rgba(245, 158, 11, 0.20)',
    accentSecondary: '#2DD4BF',
    headlineAccent: '#FBBF24',
    cardBg: 'rgba(34, 21, 9, 0.86)',
    cardActiveBg: 'rgba(52, 31, 12, 0.96)',
    cardBorder: 'rgba(245, 158, 11, 0.38)',
    textPrimary: '#FFFBEB',
    textMuted: '#FDE68A',
    badgeText: '#1C0D02',
    subtitleBg: 'rgba(18, 10, 4, 0.92)',
    subtitleText: '#FFFFFF',
    gridColor: 'rgba(245, 158, 11, 0.065)',
    floorGridColor: 'rgba(245, 158, 11, 0.30)',
    danger: '#F87171',
    success: '#4ADE80',
  },
  cobalt_minimal: {
    name: 'cobalt_minimal',
    isLight: false,
    bgTop: '#071124',
    bgBottom: '#0E234A',
    accent: '#38BDF8',
    accentSoft: 'rgba(56, 189, 248, 0.18)',
    accentSecondary: '#818CF8',
    headlineAccent: '#FBBF24',
    cardBg: 'rgba(12, 27, 56, 0.84)',
    cardActiveBg: 'rgba(18, 40, 82, 0.96)',
    cardBorder: 'rgba(56, 189, 248, 0.34)',
    textPrimary: '#F8FAFC',
    textMuted: '#BFDBFE',
    badgeText: '#041426',
    subtitleBg: 'rgba(6, 14, 30, 0.92)',
    subtitleText: '#FFFFFF',
    gridColor: 'rgba(56, 189, 248, 0.065)',
    floorGridColor: 'rgba(56, 189, 248, 0.28)',
    danger: '#FB7185',
    success: '#34D399',
  },
  // Legacy theme presets preserved for backwards compatibility
  cyber_dark_cyan: {
    name: 'cyber_dark_cyan',
    isLight: false,
    bgTop: '#060B18',
    bgBottom: '#0B1A30',
    accent: '#00E5FF',
    accentSoft: 'rgba(0, 229, 255, 0.16)',
    accentSecondary: '#7C4DFF',
    headlineAccent: '#FBBF24',
    cardBg: 'rgba(13, 25, 48, 0.80)',
    cardActiveBg: 'rgba(18, 36, 68, 0.96)',
    cardBorder: 'rgba(0, 229, 255, 0.32)',
    textPrimary: '#F8FAFC',
    textMuted: '#B6C6DC',
    badgeText: '#04121F',
    subtitleBg: 'rgba(6, 12, 24, 0.90)',
    subtitleText: '#FFFFFF',
    gridColor: 'rgba(0, 229, 255, 0.07)',
    floorGridColor: 'rgba(0, 229, 255, 0.28)',
    danger: '#FF5C77',
    success: '#22E5A0',
  },
  editorial_navy_red: {
    name: 'editorial_navy_red',
    isLight: false,
    bgTop: '#0B1626',
    bgBottom: '#172338',
    accent: '#FF3B4E',
    accentSoft: 'rgba(255, 59, 78, 0.18)',
    accentSecondary: '#F59E0B',
    headlineAccent: '#FBBF24',
    cardBg: 'rgba(17, 29, 48, 0.84)',
    cardActiveBg: 'rgba(24, 42, 70, 0.96)',
    cardBorder: 'rgba(255, 59, 78, 0.35)',
    textPrimary: '#FFFFFF',
    textMuted: '#CBD5E1',
    badgeText: '#FFFFFF',
    subtitleBg: 'rgba(8, 16, 28, 0.92)',
    subtitleText: '#FFFFFF',
    gridColor: 'rgba(255, 255, 255, 0.05)',
    floorGridColor: 'rgba(255, 59, 78, 0.28)',
    danger: '#FF5263',
    success: '#34D399',
  },
  sunset_dark_orange: {
    name: 'sunset_dark_orange',
    isLight: false,
    bgTop: '#120D14',
    bgBottom: '#261419',
    accent: '#FF7A18',
    accentSoft: 'rgba(255, 122, 24, 0.18)',
    accentSecondary: '#FACC15',
    headlineAccent: '#FACC15',
    cardBg: 'rgba(32, 19, 26, 0.84)',
    cardActiveBg: 'rgba(48, 28, 36, 0.96)',
    cardBorder: 'rgba(255, 122, 24, 0.35)',
    textPrimary: '#FFFBEB',
    textMuted: '#E2C8BC',
    badgeText: '#1A0B02',
    subtitleBg: 'rgba(18, 10, 14, 0.92)',
    subtitleText: '#FFFFFF',
    gridColor: 'rgba(255, 122, 24, 0.07)',
    floorGridColor: 'rgba(255, 122, 24, 0.28)',
    danger: '#FB7185',
    success: '#4ADE80',
  },
  emerald_tech_dark: {
    name: 'emerald_tech_dark',
    isLight: false,
    bgTop: '#051512',
    bgBottom: '#0B2722',
    accent: '#10B981',
    accentSoft: 'rgba(16, 185, 129, 0.18)',
    accentSecondary: '#38BDF8',
    headlineAccent: '#FBBF24',
    cardBg: 'rgba(10, 34, 29, 0.84)',
    cardActiveBg: 'rgba(14, 48, 40, 0.96)',
    cardBorder: 'rgba(16, 185, 129, 0.34)',
    textPrimary: '#F0FDF4',
    textMuted: '#B2D8CC',
    badgeText: '#022016',
    subtitleBg: 'rgba(4, 18, 14, 0.92)',
    subtitleText: '#FFFFFF',
    gridColor: 'rgba(16, 185, 129, 0.07)',
    floorGridColor: 'rgba(16, 185, 129, 0.30)',
    danger: '#F87171',
    success: '#34D399',
  },
};

const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/;

function hexToRgba(hex: string, alpha: number): string {
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function getTheme(name?: string): ThemePalette {
  if (name && name in THEMES) {
    return THEMES[name as ThemeName];
  }
  return THEMES.emerald_fintech;
}

export function getSceneTheme(name?: string, accentOverride?: string): ThemePalette {
  const base = getTheme(name);
  const cleanAccent = (accentOverride || '').trim();
  if (!HEX_COLOR_RE.test(cleanAccent)) {
    return base;
  }
  return {
    ...base,
    accent: cleanAccent,
    accentSoft: hexToRgba(cleanAccent, base.isLight ? 0.14 : 0.19),
    floorGridColor: hexToRgba(cleanAccent, base.isLight ? 0.22 : 0.30),
  };
}
