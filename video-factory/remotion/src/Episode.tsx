import type { CSSProperties } from "react";
import { AbsoluteFill, Sequence, interpolate, useCurrentFrame } from "remotion";
import { Backdrop } from "./components/Backdrop";
import { Captions, type CueFrame } from "./components/Captions";
import { FlowDiagram } from "./components/FlowDiagram";
import { KineticText } from "./components/KineticText";
import { MetricChart } from "./components/MetricChart";
import { TerminalPanel } from "./components/TerminalPanel";
import { FONTS, resolveTheme, type Theme } from "./theme";
import type { EpisodeProps, Scene, SceneExtra } from "./types";

const PAD = { top: 150, left: 84, right: 84, bottom: 470 };

const asString = (value: unknown, fallback = ""): string =>
  typeof value === "string" && value.length > 0 ? value : fallback;

const asNumber = (value: unknown, fallback: number): number => {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
};

const ComponentBody: React.FC<{
  name: string;
  raw: Record<string, unknown>;
  theme: Theme;
  durationInFrames: number;
  variant?: "primary" | "extra";
}> = ({ name, raw, theme, durationInFrames, variant = "primary" }) => {
  switch (name) {
    case "KineticText":
      return (
        <KineticText
          lines={Array.isArray(raw.lines) ? raw.lines.map((line) => String(line)) : [asString(raw.text)]}
          kicker={asString(raw.kicker) || undefined}
          theme={theme}
          durationInFrames={durationInFrames}
          variant={variant}
        />
      );
    case "MetricChart":
    case "MetricLineChart": {
      const series = Array.isArray(raw.series) ? (raw.series as Array<Record<string, unknown>>) : [];
      return (
        <MetricChart
          title={asString(raw.title, "untitled metric")}
          x_label={asString(raw.x_label, "x")}
          note={asString(raw.note, "illustrative data, not a measured run")}
          eyebrow={asString(raw.eyebrow, "metric")}
          series={series.map((item) => ({
            name: asString(item.name),
            color_key: asString(item.color_key, "muted"),
            points: Array.isArray(item.points) ? (item.points as Array<number | string>) : [],
          }))}
          theme={theme}
          durationInFrames={durationInFrames}
        />
      );
    }
    case "TerminalPanel":
      return (
        <TerminalPanel
          title={asString(raw.title, "agent.log")}
          lines={Array.isArray(raw.lines) ? (raw.lines as Array<Record<string, string>>) : []}
          counter={
            raw.counter && typeof raw.counter === "object"
              ? {
                  label: asString((raw.counter as Record<string, unknown>).label, "count"),
                  to: asNumber((raw.counter as Record<string, unknown>).to, 0),
                }
              : { label: "count", to: 0 }
          }
          theme={theme}
          durationInFrames={durationInFrames}
        />
      );
    case "FlowDiagram":
      return (
        <FlowDiagram
          nodes={Array.isArray(raw.nodes) ? (raw.nodes as Array<Record<string, string>>) : []}
          edges={Array.isArray(raw.edges) ? (raw.edges as Array<Record<string, string>>) : []}
          terminal={asString(raw.terminal) || undefined}
          theme={theme}
          durationInFrames={durationInFrames}
        />
      );
    default:
      return (
        <div
          style={{
            height: "100%",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            border: `1px dashed ${theme.hairline}`,
            borderRadius: 14,
            fontFamily: FONTS.mono,
            fontSize: 26,
            color: theme.muted,
          }}
        >
          unsupported component: {name}
        </div>
      );
  }
};

const SceneLayer: React.FC<{
  scene: Scene;
  index: number;
  count: number;
  durationInFrames: number;
  theme: Theme;
}> = ({ scene, index, count, durationInFrames, theme }) => {
  const frame = useCurrentFrame();
  const enter = interpolate(frame, [0, 5], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const exit = interpolate(frame, [durationInFrames - 4, durationInFrames], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const opacity = Math.min(enter, exit);
  const extras: SceneExtra[] = Array.isArray(scene.extras) ? scene.extras : [];
  const props = (scene.props ?? {}) as Record<string, unknown>;
  const chrome: CSSProperties = {
    position: "absolute",
    top: 108,
    left: PAD.left,
    right: PAD.right,
    display: "flex",
    justifyContent: "space-between",
    fontFamily: FONTS.mono,
    fontSize: 20,
    letterSpacing: "0.16em",
    textTransform: "uppercase",
    color: theme.muted,
  };

  return (
    <AbsoluteFill style={{ opacity }}>
      <div style={chrome}>
        <span>{theme.kicker}</span>
        <span>
          {String(index + 1).padStart(2, "0")} / {String(count).padStart(2, "0")} · {scene.id}
        </span>
      </div>
      <div
        style={{
          position: "absolute",
          top: PAD.top,
          left: PAD.left,
          right: PAD.right,
          bottom: PAD.bottom,
          display: "flex",
          flexDirection: "column",
          gap: extras.length ? 18 : 0,
        }}
      >
        <div style={{ flex: "1 1 auto", minHeight: 0 }}>
          <ComponentBody name={scene.component} raw={props} theme={theme} durationInFrames={durationInFrames} />
        </div>
        {extras.slice(0, 2).map((extra, extraIndex) => (
          <div
            key={`extra-${extraIndex}`}
            style={{ flex: "0 0 auto", height: extras.length > 1 ? 120 : 240 }}
          >
            <ComponentBody
              name={extra.component}
              raw={(extra.props ?? {}) as Record<string, unknown>}
              theme={theme}
              durationInFrames={durationInFrames}
              variant="extra"
            />
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
};

export const Episode: React.FC<EpisodeProps> = (input) => {
  const theme = resolveTheme(input.style);
  const scenes: Scene[] = Array.isArray(input.scenes)
    ? input.scenes
    : Array.isArray(input.scenes?.scenes)
      ? input.scenes.scenes
      : [];
  const fps = asNumber(input.timings?.fps, 30);
  const total = Math.max(1, Math.round(asNumber(input.timings?.total_frames, 0) || scenes.length * Math.round(fps * 6)));
  const timingById = new Map<string, { start: number; duration: number }>();
  (input.timings?.scenes ?? []).forEach((timing) => {
    timingById.set(String(timing.scene_id), {
      start: Math.round(asNumber(timing.start_frame, 0)),
      duration: Math.round(asNumber(timing.duration_frames, 0)),
    });
  });
  const fallbackDuration = Math.max(1, Math.floor(total / Math.max(1, scenes.length)));

  let cursor = 0;
  const placed = scenes.map((scene) => {
    const timing = timingById.get(scene.id);
    const from = Math.max(0, timing?.start ?? cursor);
    const duration = Math.max(1, timing?.duration || fallbackDuration);
    cursor = from + duration;
    return { scene, from, duration };
  });

  const cues: CueFrame[] = (input.captions?.scenes ?? []).flatMap((entry) =>
    (entry.cues ?? []).map((cue) => {
      const start = Math.round(asNumber(cue.start_frame, asNumber(cue.start_s, 0) * fps));
      const end = Math.round(asNumber(cue.end_frame, asNumber(cue.end_s, 0) * fps));
      return {
        start,
        end,
        text: asString(cue.text),
        lines: Array.isArray(cue.lines) ? cue.lines.map((line) => String(line)) : undefined,
      };
    }),
  );

  return (
    <AbsoluteFill style={{ backgroundColor: theme.paper }}>
      <Backdrop theme={theme} />
      {placed.map(({ scene, from, duration }, index) => (
        <Sequence key={scene.id} from={from} durationInFrames={duration} name={scene.id}>
          <SceneLayer
            scene={scene}
            index={index}
            count={placed.length}
            durationInFrames={duration}
            theme={theme}
          />
        </Sequence>
      ))}
      <Captions cues={cues.filter((cue) => cue.end > cue.start && cue.text.trim().length > 0)} theme={theme} />
    </AbsoluteFill>
  );
};
