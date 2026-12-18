import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, type Theme } from "../theme";

type KineticTextProps = {
  lines: string[];
  kicker?: string;
  theme: Theme;
  durationInFrames: number;
  variant?: "primary" | "extra";
  align?: "left" | "center";
};

/**
 * Word-by-word headline reveal. Each word rises 34px and fades in on a spring;
 * the last line carries the accent. Sizes step down with line count so three
 * lines still fit the 912px content column.
 */
export const KineticText: React.FC<KineticTextProps> = ({
  lines,
  kicker,
  theme,
  durationInFrames,
  variant = "primary",
  align = "left",
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const extra = variant === "extra";
  const clean = lines.map((line) => String(line)).filter((line) => line.trim().length > 0);
  const count = Math.max(1, clean.length);
  const totalWords = clean.reduce((sum, line) => sum + line.split(/\s+/).filter(Boolean).length, 0);
  const step = Math.min(2.4, Math.max(0.8, (durationInFrames * 0.55) / Math.max(1, totalWords)));

  const baseSize = extra ? 54 : count >= 3 ? 78 : count === 2 ? 94 : 108;
  const fontSize = extra ? Math.min(baseSize, 56) : baseSize;

  let wordCursor = 0;

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: extra ? "flex-end" : "center",
        alignItems: align === "center" ? "center" : "flex-start",
        textAlign: align,
        gap: extra ? 0 : 26,
      }}
    >
      {kicker ? (
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 14,
            marginBottom: extra ? 10 : 22,
          }}
        >
          <span style={{ width: 42, height: 4, backgroundColor: theme.accent, display: "block" }} />
          <span
            style={{
              fontFamily: FONTS.mono,
              fontSize: extra ? 18 : 22,
              letterSpacing: "0.18em",
              textTransform: "uppercase",
              color: theme.muted,
            }}
          >
            {kicker}
          </span>
        </div>
      ) : null}
      <div style={{ display: "flex", flexDirection: "column", gap: extra ? 4 : 18, maxWidth: "100%" }}>
        {clean.map((line, lineIndex) => {
          const words = line.split(/\s+/).filter(Boolean);
          return (
            <div
              key={`${lineIndex}-${line.slice(0, 12)}`}
              style={{
                fontFamily: FONTS.serif,
                fontSize,
                lineHeight: extra ? 1.12 : 1.14,
                fontWeight: 600,
                letterSpacing: "-0.028em",
                color: lineIndex === clean.length - 1 ? theme.accent : theme.ink,
                maxWidth: "100%",
              }}
            >
              {words.map((word) => {
                const delay = 2 + wordCursor * step + lineIndex * 1.5;
                const progress = spring({
                  frame: Math.max(0, frame - delay),
                  fps,
                  config: { damping: 200, mass: 0.55, stiffness: 120 },
                });
                wordCursor += 1;
                return (
                  <span
                    key={`${word}-${wordCursor}`}
                    style={{
                      display: "inline-block",
                      marginRight: "0.26em",
                      opacity: interpolate(progress, [0, 1], [0, 1]),
                      transform: `translateY(${interpolate(progress, [0, 1], [36, 0])}px)`,
                    }}
                  >
                    {word}
                  </span>
                );
              })}
            </div>
          );
        })}
      </div>
    </div>
  );
};
