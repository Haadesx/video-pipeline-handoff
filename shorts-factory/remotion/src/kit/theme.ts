// Palette, frame constants, depth ladder and published motion tokens.
// Every number cites docs/ANIMATION-STANDARDS.md (section) or the evidence
// files docs/research/animation-{A,B,C,D}*.md. Rule of the house: a number
// without a citation is a project choice, marked [project].

export const PALETTE = {
  ink: "#0a1024",
  bgTop: "#0d1530",
  bgBottom: "#050814",
  cyan: "#7dfefc",
  cyanDim: "#1c3a5c",
  yellow: "#ffd84d",
  white: "#f4f8ff",
  // Skin/nail palette from library/fingertip.json (owner-approved asset style, score 9).
  skin: "#EBAE85",
  skinLight: "#F8CDAB",
  skinShadow: "#CF8560",
  skinDeep: "#B06A44",
  nail: "#FCE6D8",
};

export const FRAME = { width: 1080, height: 1920, fps: 30, duration: 150 }; // 5.000 s

// Parallax depth ladder — ANIMATION-STANDARDS §7 [project]: parallax layers at
// 0.25/0.6/1.0/1.3×, three parallax layers plus one blurred (bg blur 3 px,
// inside the published 2–6 px band).
export const DEPTH = {
  bg: 0.25,
  grid: 0.6,
  glass: 0.78,
  fx: 1.0,
  finger: 1.15,
  particles: 1.3,
  caption: 0.85,
};

// Camera dolly push 6.2% — inside the published 3–8% band (§7 [project]).
export const DOLLY = 0.062;
// Film grain 4.5% — inside the 3–5% band (§7).
export const GRAIN = 0.045;
// Background depth blur 3 px — inside the 2–6 px band (§7).
export const BG_BLUR = 3;