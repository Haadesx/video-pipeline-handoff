// world.json — one persistent set, many camera views of it.
// Coordinates for anchors, fx and camera centres are SET pixels (the source
// art's pixel grid, origin top-left). Times are seconds. A shot's own times
// (camera keys, callouts, fx, sfx) are shot-local, matching WorldFilm.

export type Pt = {x: number; y: number};

export type CamPose = {
  cx: number; // camera centre, set px
  cy: number;
  z: number; // zoom, 1 = set height fills the frame height when set is 1920 tall
  px?: number; // extra truck pan (set px), applied per layer as px*k (WorldFilm rule)
  py?: number;
  rot?: number; // degrees, small dutch tilt
};

export type CamKey = CamPose & {t: number; ease?: EaseName};

export type EaseName = 'standard' | 'emphasized' | 'decel' | 'accel' | 'linear' | 'sine' | 'productive' | 'sweep';

export type Transition = {type: 'move' | 'cut' | 'whip'; dur?: number};

export type Layer = {
  id: string;
  depth: number; // 0 = far wall, 1 = nearest foreground
  src?: string; // RGBA image in public/ (Krea2 + depth bands path)
  proc?: string; // or a procedural layer id registered in src/sets
  opacity?: number;
  blur?: number; // px, depth-of-field softening for near/far plates
};

export type Anchor = Pt & {layer: string};

export type Callout = {
  anchor: string;
  text: string;
  at: number; // shot-local seconds
  out?: number; // shot-local seconds; default = shot end
  side?: 'auto' | 'left' | 'right' | 'up' | 'down';
  dx?: number; // explicit tag offset from the dot, screen px
  dy?: number;
  kind?: 'tag' | 'pill'; // tag = black box + yellow leader; pill = rounded date/name label
  tag?: [number, number]; // fixed screen position of the tag centre (WorldFilm lx/ly); overrides dx/dy
};

export type Fx =
  | {type: 'glow'; anchor: string; at: number; out?: number; radius?: number; color?: string; pulse?: number}
  | {type: 'highlight'; layer: string; rect?: [number, number, number, number]; poly?: string[]; at: number; out?: number; color?: string}
  | {type: 'trace'; layer: string; path: string[]; at: number; dur?: number; out?: number; color?: string; width?: number}
  | {type: 'particles'; anchor: string; at: number; out?: number; preset: 'smoke' | 'sparks' | 'charge' | 'dust'; rate?: number; seed?: number}
  | {type: 'flow'; layer: string; path: string[]; at: number; out?: number; color?: string; count?: number; speed?: number}
  | {type: 'pulse'; anchor: string; at: number; rings?: number; period?: number; color?: string};

export type SfxCue = {at: number; kind: SfxKind; gain?: number};
export type SfxKind = 'whoosh' | 'whip' | 'pop' | 'tick' | 'zap' | 'hum' | 'riser' | 'thud';

export type Shot = {
  id: string;
  duration: number;
  beat?: string; // the line of script this shot carries
  transition?: Transition; // how the camera arrives (default move 0.6 s)
  camera: {keys?: CamKey[]; from?: CamPose; to?: CamPose; shake?: number};
  callouts?: Callout[];
  fx?: Fx[];
  sfx?: SfxCue[]; // explicit cues; auto cues are added unless world.audio.autoSfx === false
};

export type Word = {text: string; start: number; end: number}; // global seconds (whisper)
export type CaptionChunk = {start: number; end: number; words: string[]; key?: number}; // key: index of the keyword in words, -1 none

export type CaptionStyle = {
  mode?: 'line' | 'chunk'; // line (default): <= maxWords with the spoken word lit; chunk: 2-4 words, one keyword lit
  chunks?: CaptionChunk[]; // chunk mode, written by tools/episode_to_world.py; computed from words when absent
  keywords?: string[]; // chunk mode without chunks: words to light (else the longest content word of each sentence)
  font?: string;
  size?: number;
  y?: number; // centre line, screen px
  maxChars?: number; // per line
  maxWords?: number; // per screen
  emphasis?: string[]; // words drawn in the accent colour
  accent?: string;
};

export type World = {
  version: 1;
  title?: string;
  fps?: number;
  width?: number;
  height?: number;
  set: {width: number; height: number; background?: string; layers: Layer[]; parallax?: 'depth' | 'worldfilm'};
  anchors: Record<string, Anchor>;
  shots: Shot[];
  words?: Word[];
  captions?: CaptionStyle;
  style?: {accent?: string; ink?: string; paper?: string; font?: string};
  audio?: {narration?: string; music?: string; musicGainDb?: number; sfxGainDb?: number; autoSfx?: boolean};
};
