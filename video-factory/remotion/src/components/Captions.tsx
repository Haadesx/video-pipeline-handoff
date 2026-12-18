import { interpolate, useCurrentFrame } from "remotion";
import { FONTS, type Theme } from "../theme";

export type CueFrame = {
  start: number;
  end: number;
  text: string;
  lines?: string[];
};

type CaptionsProps = {
  cues: CueFrame[];
  theme: Theme;
};

const MAX_CHARS = 34;

const wrapTwoLines = (text: string): string[] => {
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let current = "";
  for (const word of words) {
    if (!current.length) {
      current = word;
    } else if (`${current} ${word}`.length <= MAX_CHARS) {
      current = `${current} ${word}`;
    } else {
      lines.push(current);
      current = word;
    }
  }
  if (current.length) {
    lines.push(current);
  }
  if (lines.length <= 2) {
    return lines;
  }
  // Never show more than two lines: rebalance the whole phrase in half.
  const joined = words.join(" ");
  let best = 1;
  let bestDelta = Number.POSITIVE_INFINITY;
  for (let index = 1; index < joined.length; index += 1) {
    if (joined[index] !== " ") {
      continue;
    }
    const delta = Math.abs(index - joined.length / 2);
    if (delta < bestDelta) {
      bestDelta = delta;
      best = index;
    }
  }
  return [joined.slice(0, best), joined.slice(best + 1)];
};

/**
 * Bottom safe-area caption band. One phrase cue at a time, at most two lines,
 * 48px (44px for unusually long lines), on an ink plate that cannot collide
 * with the scene content above it.
 */
export const Captions: React.FC<CaptionsProps> = ({ cues, theme }) => {
  const frame = useCurrentFrame();
  const active = cues.find((cue) => frame >= cue.start && frame < cue.end);

  if (!active) {
    return null;
  }

  const declared = active.lines && active.lines.length > 0 && active.lines.length <= 2 ? active.lines : null;
  const lines = declared ?? wrapTwoLines(active.text);
  const longest = lines.reduce((max, line) => Math.max(max, line.length), 1);
  const fontSize = longest > 32 ? 44 : 48;
  const enter = interpolate(frame, [active.start, active.start + 5], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <div
      style={{
        position: "absolute",
        left: 72,
        right: 72,
        top: 1496,
        height: 264,
        display: "flex",
        alignItems: "flex-end",
        justifyContent: "center",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          maxWidth: "100%",
          boxSizing: "border-box",
          padding: "22px 34px 24px",
          borderRadius: 12,
          backgroundColor: "rgba(30, 26, 22, 0.90)",
          borderLeft: `4px solid ${theme.accent}`,
          opacity: enter,
          transform: `translateY(${interpolate(enter, [0, 1], [10, 0])}px)`,
        }}
      >
        <div
          style={{
            display: "-webkit-box",
            WebkitBoxOrient: "vertical",
            WebkitLineClamp: 2,
            overflow: "hidden",
            textAlign: "center",
            fontFamily: FONTS.sans,
            fontSize,
            lineHeight: 1.24,
            fontWeight: 500,
            letterSpacing: "-0.005em",
            color: "#FFFDF8",
          }}
        >
          {lines.map((line, index) => (
            <span key={`${index}-${line.slice(0, 10)}`} style={{ display: "block", whiteSpace: "nowrap" }}>
              {line}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
};
