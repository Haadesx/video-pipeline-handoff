/**
 * Shared prop types for the Remotion Episode composition.
 *
 * The shapes mirror the content factory documents on disk:
 * `scenes.json`, `build/timings.json` and `build/captions.json`.
 */

export type SceneExtra = {
  component: string;
  props?: Record<string, unknown>;
};

export type Scene = {
  id: string;
  component: string;
  narration?: string;
  props?: Record<string, unknown>;
  extras?: SceneExtra[];
};

export type ScenesDoc = {
  schema?: number;
  episode?: string;
  aspect?: string;
  fps?: number;
  scenes: Scene[];
};

export type Timing = {
  scene_id: string;
  start_frame?: number;
  duration_frames?: number;
  [key: string]: unknown;
};

export type TimingsDoc = {
  schema?: number;
  fps?: number;
  total_frames?: number;
  scenes: Timing[];
};

export type Cue = {
  cue_id?: string;
  start_s?: number;
  end_s?: number;
  start_frame?: number;
  end_frame?: number;
  text: string;
  lines?: string[];
};

export type CaptionsScene = {
  scene_id: string;
  cues?: Cue[];
};

export type CaptionsDoc = {
  schema?: number;
  fps?: number;
  total_frames?: number;
  scenes?: CaptionsScene[];
};

export type EpisodeStyle = {
  paper?: string;
  ink?: string;
  accent?: string;
  kicker?: string;
};

export type EpisodeProps = {
  scenes: ScenesDoc | Scene[];
  timings: TimingsDoc;
  captions?: CaptionsDoc;
  style?: EpisodeStyle;
};

export const DEFAULT_PROPS: EpisodeProps = {
  scenes: {
    schema: 1,
    episode: "remotion-default",
    fps: 30,
    scenes: [
      {
        id: "scene-01",
        component: "KineticText",
        props: { lines: ["Remotion renderer"], kicker: "content factory" },
      },
    ],
  },
  timings: {
    fps: 30,
    total_frames: 90,
    scenes: [{ scene_id: "scene-01", start_frame: 0, duration_frames: 90 }],
  },
  captions: { fps: 30, scenes: [] },
  style: {},
};
