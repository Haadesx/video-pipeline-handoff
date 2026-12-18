import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONTS, withAlpha, type Theme } from "../theme";

type Node = { id?: string; label?: string };
type Edge = { from?: string; to?: string; label?: string };

type FlowDiagramProps = {
  nodes?: Node[];
  edges?: Edge[];
  terminal?: string;
  theme: Theme;
  durationInFrames: number;
};

const NODE_W = 730;
const NODE_H = 112;
const LEFT = 60;
const TOP = 16;
const W = 912;

/**
 * A vertical process diagram: 3-5 stacked nodes, connectors drawn only after
 * every node has landed. Adjacent forward edges are straight arrows; skips and
 * back-edges bow through the right gutter so they never cross a box.
 */
export const FlowDiagram: React.FC<FlowDiagramProps> = ({
  nodes = [],
  edges = [],
  terminal,
  theme,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const list = nodes.slice(0, 6);
  const gap = list.length > 5 ? Math.max(60, 86 - (list.length - 5) * 12) : 86;
  const step = NODE_H + gap;
  const nodeWindow = Math.max(6, Math.round(durationInFrames * 0.35));
  const revealFrames = Math.max(4, Math.round(durationInFrames * 0.1));
  const nodeDelay = (index: number): number =>
    2 + Math.round((index * nodeWindow) / Math.max(1, list.length));

  const yOf = (index: number): number => TOP + index * step;
  const indexById = new Map<string, number>();
  list.forEach((node, index) => indexById.set(String(node.id ?? index), index));

  const terminalId =
    terminal ??
    (() => {
      const sources = new Set(edges.map((edge) => edge.from));
      const sinks = list.filter((node) => !sources.has(node.id));
      return String((sinks[sinks.length - 1] ?? list[list.length - 1])?.id ?? "");
    })();

  const connectorsAt = 4 + nodeWindow;
  const edgeStep = Math.max(2, Math.round((durationInFrames * 0.35) / Math.max(1, edges.length)));
  const height = TOP + list.length * step + 10;

  return (
    <div style={{ width: "100%", height: "100%", position: "relative" }}>
      <svg
        viewBox={`0 0 ${W} ${height}`}
        preserveAspectRatio="xMidYMin meet"
        style={{ position: "absolute", inset: 0, width: "100%", height: "100%", overflow: "visible" }}
      >
        <defs>
          <marker id="cf-arrow" markerWidth="12" markerHeight="12" refX="9" refY="5" orient="auto" markerUnits="userSpaceOnUse">
            <path d="M 0 0 L 10 5 L 0 10 z" fill={theme.muted} />
          </marker>
          <marker id="cf-arrow-accent" markerWidth="12" markerHeight="12" refX="9" refY="5" orient="auto" markerUnits="userSpaceOnUse">
            <path d="M 0 0 L 10 5 L 0 10 z" fill={theme.accent} />
          </marker>
        </defs>

        {edges.map((edge, edgeIndex) => {
          const from = indexById.get(String(edge.from ?? ""));
          const to = indexById.get(String(edge.to ?? ""));
          if (from === undefined || to === undefined) {
            return null;
          }
          const at = connectorsAt + edgeIndex * edgeStep;
          const progress = interpolate(frame, [at, at + revealFrames], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          });
          const forwardAdjacent = to === from + 1;
          const back = to < from;

          if (forwardAdjacent) {
            const x = LEFT + NODE_W / 2;
            const y1 = yOf(from) + NODE_H + 6;
            const y2 = yOf(to) - 6;
            const label = String(edge.label ?? "").trim();
            return (
              <g key={`edge-${edgeIndex}`} opacity={progress > 0 ? 1 : 0}>
                <path
                  d={`M ${x} ${y1} L ${x} ${y2}`}
                  stroke={theme.muted}
                  strokeWidth={5}
                  strokeLinecap="round"
                  fill="none"
                  markerEnd="url(#cf-arrow)"
                  pathLength={1}
                  strokeDasharray="1"
                  strokeDashoffset={1 - progress}
                />
                {label ? (
                  <text
                    x={x + 18}
                    y={(y1 + y2) / 2 + 7}
                    fontFamily={FONTS.mono}
                    fontSize={20}
                    fill={theme.muted}
                    opacity={progress}
                  >
                    {label}
                  </text>
                ) : null}
              </g>
            );
          }

          const xRight = LEFT + NODE_W;
          const yFrom = yOf(from) + NODE_H / 2;
          const yTo = yOf(to) + NODE_H / 2;
          // Back-edges bow through the LEFT gutter; forward skips through the
          // RIGHT one, so a retry loop never sits on top of a branch arrow.
          const xSide = back ? LEFT : xRight;
          const bulge = back ? 8 : W - 8;
          const path = back
            ? `M ${xSide} ${yFrom} C ${bulge} ${yFrom}, ${bulge} ${yTo}, ${xSide - 2} ${yTo}`
            : `M ${xSide} ${yFrom} C ${bulge} ${yFrom}, ${bulge} ${yTo}, ${xSide + 2} ${yTo}`;
          const label = String(edge.label ?? "").trim();
          return (
            <g key={`edge-${edgeIndex}`} opacity={progress > 0 ? 1 : 0}>
              <path
                d={path}
                stroke={back ? theme.accent : theme.muted}
                strokeWidth={4}
                strokeLinecap="round"
                fill="none"
                strokeDasharray="1"
                strokeDashoffset={1 - progress}
                pathLength={1}
                markerEnd={back ? "url(#cf-arrow-accent)" : "url(#cf-arrow)"}
              />
              {label ? (
                <text
                  x={back ? 14 : bulge - 10}
                  y={(yFrom + yTo) / 2 - 8}
                  textAnchor={back ? "start" : "end"}
                  fontFamily={FONTS.mono}
                  fontSize={18}
                  fill={back ? theme.accent : theme.muted}
                  opacity={progress}
                >
                  {label}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>

      {list.map((node, index) => {
        const delay = nodeDelay(index);
        const progress = spring({
          frame: Math.max(0, frame - delay),
          fps,
          config: { damping: 200, mass: 0.6, stiffness: 120 },
        });
        const isTerminal = String(node.id ?? "") === String(terminalId);
        return (
          <div
            key={`${node.id ?? index}`}
            style={{
              position: "absolute",
              left: LEFT,
              top: yOf(index),
              width: NODE_W,
              height: NODE_H,
              boxSizing: "border-box",
              display: "flex",
              flexDirection: "column",
              justifyContent: "center",
              gap: 6,
              padding: "14px 26px",
              borderRadius: 14,
              border: `${isTerminal ? 2 : 1}px solid ${isTerminal ? theme.accent : theme.hairline}`,
              backgroundColor: isTerminal ? withAlpha(theme.accent, 0.06) : theme.panel,
              opacity: progress,
              transform: `translateY(${interpolate(progress, [0, 1], [28, 0])}px)`,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <span
                style={{
                  fontFamily: FONTS.mono,
                  fontSize: 18,
                  letterSpacing: "0.16em",
                  color: theme.muted,
                }}
              >
                {String(index + 1).padStart(2, "0")}
              </span>
              {isTerminal ? (
                <span
                  style={{
                    fontFamily: FONTS.mono,
                    fontSize: 16,
                    letterSpacing: "0.18em",
                    textTransform: "uppercase",
                    color: theme.accent,
                  }}
                >
                  stop
                </span>
              ) : null}
            </div>
            <div
              style={{
                fontFamily: FONTS.sans,
                fontSize: 33,
                fontWeight: 600,
                lineHeight: 1.12,
                letterSpacing: "-0.015em",
                color: theme.ink,
              }}
            >
              {node.label ?? node.id ?? ""}
            </div>
          </div>
        );
      })}
    </div>
  );
};
