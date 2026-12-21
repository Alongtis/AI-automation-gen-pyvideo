import {FONT_FAMILY as NOTO_SANS_THAI_FONT} from './themes';

export const THEME_COLORS = {
  background: '#0B1626',
  primary: '#E53935',
  accent: '#00E5FF',
  text: '#FFFFFF',
} as const;

export const FONT_FAMILY = NOTO_SANS_THAI_FONT;

export const THEME = {
  colors: THEME_COLORS,
  fontFamily: FONT_FAMILY,
} as const;

export type MascotTheme = typeof THEME;
