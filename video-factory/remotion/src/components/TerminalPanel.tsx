import { Easing, interpolate, useCurrentFrame } from "remotion";
import { FONTS, type Theme } from "../theme";

type LogLine = {
  time?: string;
  kind?: string;
  text?: string;
};

type TerminalPanelProps = {
  title?: string;
  lines?: LogLine[];
  counter?: { label?: string; to?: number };
  theme: Theme;
  durationInFrames: number;
};

const kindColor = (kind: string | undefined, theme: Theme): string => {
  switch (kind) {
    case "ok":
      return theme.success;
    case "fail":
      return theme.danger;
    case "warn":
      return theme.warn;
    case "info":
      return theme.info;
    default:
      return theme.muted;
  }
};

/**
 * A light terminal window whose log lines land one at a time, with a counted
 * summary figure underneath. Monospace throughout; colors map to ok/fail/warn/info.
 */
export const TerminalPanel: React.FC<TerminalPanelProps> = ({
  title,
  lines = [],
  counter,
  theme,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const compact = lines.length > 7;
  const rowFont = compact ? 23 : 27;
  const rowGap = compact ? 10 : 16;
  const stagger = Math.min(
    14,
    Math.max(2, Math.floor((durationInFrames * 0.6 - 10) / Math.max(1, lines.length))),
  );
  const target = Number(counter?.to ?? 0);

  const counterStart = Math.min(
    Math.max(8, durationInFrames - 30),
    8 + lines.length * stagger + 2,
  );
  const countFrames = Math.max(10, Math.min(52, durationInFrames - counterStart - 4));
  const counted = interpolate(frame, [counterStart, counterStart + countFrames], [0, target], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });

  return (
    <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column" }}>
      <div
        style={{
          border: `1px solid ${theme.hairline}`,
          borderRadius: 18,
          backgroundColor: theme.panel,
          overflow: "hidden",
          boxShadow: `0 24px 60px ${"rgba(30,26,22,0.08)"}`,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 18,
            padding: "18px 26px",
            borderBottom: `1px solid ${theme.hairline}`,
          }}
        >
          <div style={{ display: "flex", gap: 9 }}>
            {[0, 1, 2].map((dot) => (
              <span
                key={dot}
                style={{
                  width: 12,
                  height: 12,
                  borderRadius: 6,
                  backgroundColor: dot === 0 ? theme.accent : theme.hairline,
                  display: "block",
                }}
              />
            ))}
          </div>
          <span style={{ fontFamily: FONTS.mono, fontSize: 21, color: theme.muted }}>{title ?? "agent.log"}</span>
          <span style={{ marginLeft: "auto", fontFamily: FONTS.mono, fontSize: 19, color: theme.muted }}>bash</span>
        </div>
        <div style={{ padding: "24px 28px 28px", display: "flex", flexDirection: "column", gap: rowGap }}>
          {lines.map((line, index) => {
            const at = 8 + index * stagger;
            const progress = interpolate(frame, [at, at + 10], [0, 1], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            });
            return (
              <div
                key={`${index}-${line.time ?? ""}-${line.text ?? ""}`}
                style={{
                  display: "flex",
                  alignItems: "baseline",
                  gap: 16,
                  opacity: progress,
                  transform: `translateX(${interpolate(progress, [0, 1], [-10, 0])}px)`,
                }}
              >
                <span
                  style={{
                    flex: "0 0 92px",
                    fontFamily: FONTS.mono,
                    fontSize: 21,
                    color: theme.muted,
                    fontVariantNumeric: "tabular-nums",
                  }}
                >
                  {line.time ?? ""}
                </span>
                <span
                  style={{
                    flex: "0 0 12px",
                    width: 12,
                    height: 12,
                    borderRadius: 3,
                    backgroundColor: kindColor(line.kind, theme),
                    display: "block",
                    transform: "translateY(-1px)",
                  }}
                />
                <span
                  style={{
                    fontFamily: FONTS.mono,
                    fontSize: rowFont,
                    color: theme.ink,
                    letterSpacing: "-0.01em",
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                  }}
                >
                  {line.text ?? ""}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      <div style={{ marginTop: 46, display: "flex", alignItems: "flex-end", gap: 30 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span
            style={{
              fontFamily: FONTS.mono,
              fontSize: 24,
              letterSpacing: "0.18em",
              textTransform: "uppercase",
              color: theme.muted,
            }}
          >
            {counter?.label ?? "count"}
          </span>
          <span
            style={{
              fontFamily: FONTS.mono,
              fontSize: 138,
              lineHeight: 1,
              fontWeight: 700,
              letterSpacing: "-0.05em",
              color: theme.accent,
              fontVariantNumeric: "tabular-nums",
            }}
          >
            {Math.round(counted)}
          </span>
        </div>
        <span style={{ flex: "1 1 auto", height: 3, backgroundColor: theme.hairline, marginBottom: 18 }} />
      </div>
    </div>
  );
};
