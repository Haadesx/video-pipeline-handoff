import { Easing, interpolate, useCurrentFrame } from "remotion";
import { FONTS, seriesColor, type Theme } from "../theme";

type Series = {
  name?: string;
  color_key?: string;
  points?: Array<number | string>;
};

type MetricChartProps = {
  title?: string;
  x_label?: string;
  note?: string;
  eyebrow?: string;
  series?: Series[];
  theme: Theme;
  durationInFrames: number;
};

const W = 912;
const H = 880;
const PAD = { left: 96, right: 132, top: 44, bottom: 80 };

const formatTick = (value: number, range: number): string =>
  range < 10 ? value.toFixed(1) : String(Math.round(value));

/**
 * Two-series line/area chart. The first series gets an area wash; both lines
 * draw left-to-right on a staggered ease. Axis labels are drawn in-frame so the
 * card never depends on a chart library.
 */
export const MetricChart: React.FC<MetricChartProps> = ({
  title,
  x_label,
  note,
  eyebrow = "metric",
  series = [],
  theme,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const drawFrames = Math.max(8, Math.min(56, Math.round(durationInFrames * 0.45)));
  const drawn = series.slice(0, 2).map((item) => ({
    ...item,
    points: (item.points ?? []).map((point) => Number(point)).filter((point) => Number.isFinite(point)),
  }));
  const all = drawn.flatMap((item) => item.points);
  const rawLow = all.length ? Math.min(...all) : 0;
  const rawHigh = all.length ? Math.max(...all) : 1;
  const span = rawHigh - rawLow < 1e-9 ? 1 : rawHigh - rawLow;
  const pad = span * 0.14;
  const low = rawLow >= 0 && rawLow - pad < 0 ? 0 : rawLow - pad;
  const high = rawHigh + pad;
  const range = high - low;

  const innerW = W - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;

  const xAt = (index: number, count: number): number =>
    PAD.left + (count <= 1 ? innerW / 2 : (innerW * index) / (count - 1));
  const yAt = (value: number): number =>
    PAD.top + innerH * (1 - (value - low) / range);

  const ticks = [0, 1, 2, 3].map((index) => {
    const value = high - range * (index / 3);
    return { y: PAD.top + (innerH * index) / 3, value };
  });

  return (
    <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column" }}>
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 24 }}>
        <div>
          <div
            style={{
              fontFamily: FONTS.mono,
              fontSize: 20,
              letterSpacing: "0.18em",
              textTransform: "uppercase",
              color: theme.accent,
              marginBottom: 12,
            }}
          >
            {eyebrow}
          </div>
          <div
            style={{
              fontFamily: FONTS.serif,
              fontSize: 56,
              lineHeight: 1.08,
              fontWeight: 600,
              letterSpacing: "-0.025em",
              color: theme.ink,
              maxWidth: 620,
            }}
          >
            {title ?? "untitled metric"}
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 10, paddingBottom: 6 }}>
          {drawn.map((item, index) => (
            <div key={`${item.name}-${index}`} style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <span
                style={{
                  width: 22,
                  height: 6,
                  borderRadius: 3,
                  backgroundColor: seriesColor(item.color_key ?? "muted", theme),
                  display: "block",
                }}
              />
              <span style={{ fontFamily: FONTS.sans, fontSize: 22, color: theme.muted }}>
                {item.name ?? `series ${index + 1}`}
              </span>
            </div>
          ))}
        </div>
      </div>

      <div style={{ flex: "1 1 auto", minHeight: 0, marginTop: 6 }}>
        <svg
          viewBox={`0 0 ${W} ${H}`}
          preserveAspectRatio="xMidYMid meet"
          style={{ width: "100%", height: "100%", display: "block", overflow: "visible" }}
        >
          <defs>
            <linearGradient id="cf-area-0" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={seriesColor(drawn[0]?.color_key ?? "accent", theme)} stopOpacity={0.28} />
              <stop offset="100%" stopColor={seriesColor(drawn[0]?.color_key ?? "accent", theme)} stopOpacity={0.02} />
            </linearGradient>
          </defs>

          {ticks.map((tick, index) => (
            <g key={`tick-${index}`}>
              <line
                x1={PAD.left}
                y1={tick.y}
                x2={W - PAD.right}
                y2={tick.y}
                stroke={theme.hairline}
                strokeWidth={index === 3 ? 1.5 : 1}
              />
              <text
                x={PAD.left - 20}
                y={tick.y + 8}
                textAnchor="end"
                fontFamily={FONTS.mono}
                fontSize={22}
                fill={theme.muted}
              >
                {formatTick(tick.value, range)}
              </text>
            </g>
          ))}

          {drawn.map((item, index) => {
            const points = item.points;
            if (points.length === 0) {
              return null;
            }
            const color = seriesColor(item.color_key ?? (index === 0 ? "accent" : "muted"), theme);
            const coords = points.map((value, pointIndex) => ({
              x: xAt(pointIndex, points.length),
              y: yAt(value),
            }));
            const line = coords
              .map((point, pointIndex) => `${pointIndex === 0 ? "M" : "L"} ${point.x.toFixed(2)} ${point.y.toFixed(2)}`)
              .join(" ");
            const area = `${line} L ${coords[coords.length - 1].x.toFixed(2)} ${(PAD.top + innerH).toFixed(
              2,
            )} L ${coords[0].x.toFixed(2)} ${(PAD.top + innerH).toFixed(2)} Z`;
            const start = 4 + index * 8;
            const end = start + drawFrames;
            const progress = interpolate(frame, [start, end], [0, 1], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
              easing: Easing.out(Easing.cubic),
            });
            const last = coords[coords.length - 1];

            return (
              <g key={`series-${index}`}>
                {index === 0 ? <path d={area} fill="url(#cf-area-0)" opacity={progress} /> : null}
                <path
                  d={line}
                  fill="none"
                  stroke={color}
                  strokeWidth={index === 0 ? 8 : 7}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeDasharray="1"
                  strokeDashoffset={1 - progress}
                  pathLength={1}
                />
                {coords.map((point, pointIndex) => (
                  <circle
                    key={`dot-${pointIndex}`}
                    cx={point.x}
                    cy={point.y}
                    r={pointIndex === coords.length - 1 ? 7 : 3}
                    fill={color}
                    opacity={progress * (pointIndex === coords.length - 1 ? 1 : 0.55)}
                  />
                ))}
                <text
                  x={last.x + 16}
                  y={last.y - 16}
                  fontFamily={FONTS.mono}
                  fontSize={28}
                  fontWeight={600}
                  fill={color}
                  opacity={progress}
                >
                  {points[points.length - 1].toFixed(1)}
                </text>
              </g>
            );
          })}

          {drawn[0]?.points.length
            ? [0, Math.floor((drawn[0].points.length - 1) / 2), drawn[0].points.length - 1]
                .filter((value, index, list) => list.indexOf(value) === index)
                .map((pointIndex) => (
                  <text
                    key={`x-${pointIndex}`}
                    x={xAt(pointIndex, drawn[0].points.length)}
                    y={PAD.top + innerH + 34}
                    textAnchor="middle"
                    fontFamily={FONTS.mono}
                    fontSize={22}
                    fill={theme.muted}
                  >
                    {pointIndex}
                  </text>
                ))
            : null}
        </svg>
      </div>

      <div
        style={{
          display: "flex",
          alignItems: "baseline",
          justifyContent: "space-between",
          gap: 24,
          borderTop: `1px solid ${theme.hairline}`,
          paddingTop: 14,
        }}
      >
        <span style={{ fontFamily: FONTS.sans, fontSize: 22, color: theme.muted }}>
          {note ?? "illustrative data, not a measured run"}
        </span>
        <span
          style={{
            fontFamily: FONTS.mono,
            fontSize: 22,
            letterSpacing: "0.12em",
            textTransform: "uppercase",
            color: theme.muted,
          }}
        >
          {x_label ?? "x"}
        </span>
      </div>
    </div>
  );
};
