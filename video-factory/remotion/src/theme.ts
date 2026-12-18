/** Editorial light theme: paper, ink, one hot accent. No remote assets. */

import type { EpisodeStyle } from "./types";

export const COLORS = {
  paper: "#F4EFE6",
  paperDeep: "#EAE1D2",
  panel: "#FBF7F0",
  ink: "#1E1A16",
  muted: "#6F6456",
  hairline: "#D9CEBD",
  accent: "#D9480F",
  accentSoft: "#F1D2C2",
  success: "#2F7D4F",
  warn: "#A96612",
  danger: "#C92A2A",
  info: "#2B6CB0",
  white: "#FFFDF8",
} as const;

export const FONTS = {
  serif: 'Georgia, "Iowan Old Style", "Times New Roman", serif',
  sans: '"Helvetica Neue", Helvetica, Arial, sans-serif',
  mono: '"SF Mono", "Menlo", "Monaco", "Courier New", monospace',
} as const;

export type Theme = {
  paper: string;
  ink: string;
  muted: string;
  hairline: string;
  panel: string;
  accent: string;
  accentSoft: string;
  success: string;
  warn: string;
  danger: string;
  info: string;
  kicker: string;
};

export const DEFAULT_THEME: Theme = {
  paper: COLORS.paper,
  ink: COLORS.ink,
  muted: COLORS.muted,
  hairline: COLORS.hairline,
  panel: COLORS.panel,
  accent: COLORS.accent,
  accentSoft: COLORS.accentSoft,
  success: COLORS.success,
  warn: COLORS.warn,
  danger: COLORS.danger,
  info: COLORS.info,
  kicker: "CONTENT FACTORY",
};

export const resolveTheme = (style?: EpisodeStyle): Theme => ({
  ...DEFAULT_THEME,
  paper: style?.paper ?? DEFAULT_THEME.paper,
  ink: style?.ink ?? DEFAULT_THEME.ink,
  accent: style?.accent ?? DEFAULT_THEME.accent,
  kicker: style?.kicker ?? DEFAULT_THEME.kicker,
});

export const seriesColor = (key: string, theme: Theme): string => {
  switch (key) {
    case "accent":
      return theme.accent;
    case "danger":
      return theme.danger;
    case "success":
      return theme.success;
    case "warn":
      return theme.warn;
    case "info":
      return theme.info;
    case "muted":
    default:
      return theme.muted;
  }
};

/** `#RRGGBB` + alpha -> `rgba(...)`; a tiny helper so no color library is needed. */
export const withAlpha = (hex: string, alpha: number): string => {
  const value = hex.replace("#", "");
  if (value.length !== 6) {
    return `rgba(30, 26, 22, ${alpha})`;
  }
  const r = parseInt(value.slice(0, 2), 16);
  const g = parseInt(value.slice(2, 4), 16);
  const b = parseInt(value.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
};
