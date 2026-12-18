// machine.json — a code-rendered 3D "machine explainer" scene (three.js inside Remotion).
//
// Written to be authored by a local LLM: every part, preset, material and
// animation is a NAME from a fixed list; numbers are metres, degrees and seconds;
// there is no free-form code. Full field reference: docs/MACHINE-FILM.md.
//
// Units and axes: metres, Y up, the floor is y = 0, the "front" of the set faces +Z
// (the default camera stands at +Z looking towards -Z). Rotations are degrees.
// Times: anims, captions and sfx use GLOBAL seconds (from the film start);
// a shot's callouts and pill use SHOT-LOCAL seconds (from that shot's start).

export type V3 = [number, number, number];

export const ENV_PRESETS = ['sky', 'workshop', 'studio', 'kitchen', 'night'] as const; // night: dark kitchen, cold/warm rim lights
export type EnvPreset = (typeof ENV_PRESETS)[number];

export const MATERIALS = [
  'painted_metal',
  'brushed_steel',
  'chrome',
  'copper',
  'brass',
  'white_plastic',
  'black_plastic',
  'rubber',
  'glass',
  'frost',
  'wood',
  'enamel', // glossy appliance paint
  'food', // matte, slightly waxy
  'glow_hot', // emissive amber
  'glow_cold', // emissive cyan
  'glow_white', // emissive white (lamps)
] as const;
export type MaterialName = (typeof MATERIALS)[number];

export const PART_TYPES = [
  'box', // rounded box: size [w,h,d], bevel
  'cabinet', // hollow 5-wall shell, open at the front: size, wall
  'cylinder', // size [diameter, height, -] or radius/height; axis
  'can', // cylinder with rolled rims
  'tube', // pipe through points (relative to pos), radius, bend
  'path', // invisible path through points, only for flow anims and callouts
  'coil', // helix: radius, length, turns, wire; axis
  'condenser', // serpentine pipe grid with wire rods: size [w,h,-], rows, radius; wire 0 = no rods (evaporator)
  'fan', // hub + blades in the XY plane, facing +Z: radius, blades
  'propeller', // two long twisted blades: radius
  'gear', // spur gear in the XY plane: radius, teeth, thickness
  'piston', // cylinder + piston + rod + crank wheel; drive with a "pump" anim: radius, stroke
  'compressor', // fridge-style hermetic dome with a piston and motor windings inside: radius, height
  'rod', // round bar along its axis: length, radius, axis
  'spring', // coil spring: radius, length, turns, wire; squash it with a "squash" anim
  'glass', // glass panel: size [w,h,t]
  'door', // door leaf hinged on one vertical edge: size, hinge, swing, bins; drive with "open"/"close"
  'shelf', // thin shelf (glass by default): size [w,-,d]
  'bottle', // size [diameter, height, -]
  'carton', // milk/juice carton: size [w,h,d]
  'apple', // round fruit: radius
  'fins', // heat-sink fin block: size, count
  'valve', // small brass valve body with a cap: radius
  'arrow', // 3D arrow along +X (rotate it): length, radius
  'lamp', // small glowing bulb that also lights the scene: radius, intensity, light
  'figure', // stylised mannequin, centre at the hips: height, pose
  'jar', // glass jar with a coloured lid and contents: radius, height
  'carrot', // tapered root with leaves, along +Y: length, radius
  'lettuce', // leafy head: radius
  'eggs', // egg tray with eggs: size [w,-,d], count
  'label', // flat printed plate with text: size [w,h,-], text, color (plate) and ink
  'hand', // stylised mannequin hand + forearm, fingers along +Y: length (hand+arm), pose open/grip/point
] as const;
export type PartType = (typeof PART_TYPES)[number];

export type Part = {
  id: string; // unique, snake_case; anims, shots and callouts refer to it
  type: PartType;
  pos?: V3; // centre of the part's bounding box (tube/path: origin of its points)
  rot?: V3; // degrees, applied X then Y then Z
  scale?: number;
  parent?: string; // id of a part this one is attached to (pos/rot become relative to it)
  material?: MaterialName;
  color?: string; // '#rrggbb', tints the material
  hidden?: boolean; // start invisible (bring it in with an "appear" anim)
  // shape numbers (which ones a type reads: docs/MACHINE-FILM.md)
  size?: V3;
  radius?: number;
  height?: number;
  length?: number;
  thickness?: number;
  wall?: number;
  bevel?: number;
  axis?: 'x' | 'y' | 'z';
  points?: V3[];
  bend?: number;
  turns?: number;
  wire?: number;
  rows?: number;
  blades?: number;
  teeth?: number;
  count?: number;
  stroke?: number;
  hinge?: 'left' | 'right';
  swing?: number; // door: fully-open angle, degrees (default 105)
  bins?: number; // door: number of shelf bins on the inner face
  intensity?: number; // lamp
  light?: string; // lamp light colour
  pose?: 'stand' | 'point' | 'reach' | 'walk';
  handle?: boolean; // door/cabinet: add a handle (default true for door)
  seams?: boolean; // cabinet/door/box: dark panel seam grooves (default false)
  text?: string; // label (and carton): printed text
  ink?: string; // label: text colour (default '#1b1f24')
  grip?: 'open' | 'grip' | 'point'; // hand pose
};

export const EASES = ['standard', 'smooth', 'decel', 'accel', 'linear', 'sine', 'snap', 'overshoot'] as const;
export type EaseName = (typeof EASES)[number];

type AnimBase = {at: number; dur?: number; out?: number; ease?: EaseName};

export type Anim =
  // keeps turning about its own axis (rps = turns per second); spins up/down over `ramp` s
  | (AnimBase & {type: 'spin'; part: string; axis?: 'x' | 'y' | 'z'; rps?: number; ramp?: number})
  // drives a piston/compressor mechanism: strokes per second
  | (AnimBase & {type: 'pump'; part: string; rate?: number})
  // offsets the part by `by` metres over `dur`, and stays there
  | (AnimBase & {type: 'move'; part: string; by: V3})
  // rotates the part by `by` degrees over `dur`, and stays there
  | (AnimBase & {type: 'turn'; part: string; by: V3})
  // back-and-forth: translate `amount` m along axis (or rotate `degrees`) at `rate` Hz
  | (AnimBase & {type: 'oscillate'; part: string; axis?: 'x' | 'y' | 'z'; amount?: number; degrees?: number; rate?: number})
  // pushed in by `depth` m along -axis and released, once, over `dur`
  | (AnimBase & {type: 'press'; part: string; axis?: 'x' | 'y' | 'z'; depth?: number})
  // squashes along its axis by `amount` (0..0.6) at `rate` Hz (springs)
  | (AnimBase & {type: 'squash'; part: string; axis?: 'x' | 'y' | 'z'; amount?: number; rate?: number})
  // door hinge: open swings to the door's `swing` angle, close swings back
  | (AnimBase & {type: 'open' | 'close'; part: string})
  // glowing particles moving along a tube or path, colour ramp along the path
  | (AnimBase & {
      type: 'flow';
      part: string; // a tube, path, coil or condenser
      colors?: string[]; // spread evenly along the path, or placed at `stops`
      stops?: number[]; // 0..1 per colour
      speed?: number; // m/s along the path
      count?: number;
      size?: number; // particle radius, m
      shape?: 'dot' | 'dash' | 'arrow';
      reverse?: boolean;
      trail?: number; // ghost copies behind each particle (0..6, default 0; 3 reads as a streak)
      jitter?: number; // 0..1 random size/brightness variation per particle (default 0.25)
      glow?: number; // halo strength multiplier (default 1)
    })
  // heat waves rising above the part
  | (AnimBase & {type: 'shimmer'; part: string; height?: number; color?: string})
  // ice crystals growing over the part's surface over `dur`
  | (AnimBase & {type: 'frost'; part: string; crystals?: number; color?: string}) // crystals: sprite count growing on the surface (default 0 = film only)
  // emissive glow (level 0..3), optionally pulsing at `pulse` Hz; also dims/brightens lamps
  | (AnimBase & {type: 'glow'; part: string; color?: string; level?: number; pulse?: number})
  // cutaway: a clipping plane sweeps from `from` to `to` (world metres along axis), removing the `side` half
  | (AnimBase & {type: 'section'; parts: string[]; axis?: 'x' | 'y' | 'z'; side?: '+' | '-'; from?: number; to?: number; cap?: string})
  // exploded view: parts move away from `center` by `amount` m
  | (AnimBase & {type: 'explode'; parts: string[]; center?: V3; amount?: number})
  // bring in / take out
  | (AnimBase & {type: 'appear' | 'disappear'; part: string; style?: 'pop' | 'rise' | 'grow'});

export type AnimType = Anim['type'];
export const ANIM_TYPES: AnimType[] = ['spin', 'pump', 'move', 'turn', 'oscillate', 'press', 'squash', 'open', 'close', 'flow', 'shimmer', 'frost', 'glow', 'section', 'explode', 'appear', 'disappear'];

// A camera pose. `look` is a point or a part id. Give the eye either as `pos`
// (world metres) or as `dist` + `yaw` + `pitch` around `look`
// (yaw 0 = in front, on +Z; yaw 90 = on +X; pitch 90 = straight above).
export type CamSpec = {
  look: V3 | string;
  pos?: V3;
  dist?: number;
  yaw?: number;
  pitch?: number;
  fov?: number; // vertical, degrees (default 38)
};

export const CAM_MOVES = ['static', 'push', 'pull', 'orbit', 'crane', 'truck', 'rise', 'to'] as const;
export type CamMove = (typeof CAM_MOVES)[number];

export type Shot = {
  id: string;
  duration: number; // seconds
  beat?: string; // the line of script this shot carries (notes only)
  cam: CamSpec & {
    move?: CamMove; // default 'push'
    amount?: number; // push/pull: fraction of distance; orbit: degrees; crane/rise: degrees of pitch; truck: metres
    to?: CamSpec; // for move 'to'
    ease?: EaseName; // default 'smooth'
    drift?: number; // hand-held drift strength, 0..2 (default 1)
    spin?: number; // extra constant orbit, degrees per second, on top of the move (default 0)
    punch?: number; // the shot starts this fraction of dist further out and snaps in over punchDur (default 0)
    punchDur?: number; // seconds (default 0.55)
  };
  fg?: ShotFg; // foreground particle layer (overrides env.fg)
  grade?: Grade & {to?: Grade}; // colour grade for this shot; `to` is reached at the shot end
  callouts?: ShotCallout[];
  pill?: {text: string; at?: number; out?: number}; // black rounded label at the top (dates, names)
};

export type ShotCallout = {
  part: string; // the dot sits on this part
  offset?: V3; // metres from the part's centre, in the part's own frame
  text: string; // <= 18 characters, shown in caps
  at?: number; // shot-local seconds (default 0.3)
  out?: number; // shot-local seconds (default shot end)
  side?: 'auto' | 'left' | 'right' | 'up' | 'down';
};

// Foreground particles that drift through the frame near the camera (parallax, depth, motion).
// motes: slow dust; snow: falling frost crystals; embers: rising warm sparks; none: off.
export const FG_KINDS = ['motes', 'snow', 'embers', 'none'] as const;
export type ShotFg = {kind: (typeof FG_KINDS)[number]; color?: string; count?: number; size?: number; speed?: number; opacity?: number};

// Colour grade (post, applied to the 3D picture only, not to captions/callouts).
export type Grade = {
  exposure?: number; // brightness multiplier (default 1)
  saturation?: number; // default 1
  contrast?: number; // default 1
  tint?: string; // '#rrggbb' laid over the picture in soft-light
  tintAmount?: number; // 0..1 (default 0)
};

export type Word = {text: string; start: number; end: number};
export type CaptionLine = {at: number; text: string; key?: string; out?: number};

// kit kinds + mixer-only kinds (factory/sound.py): hiss, door_open, door_close, compressor, chime, click
export const SFX_NAMES = ['whoosh', 'whip', 'pop', 'tick', 'zap', 'hum', 'riser', 'thud', 'hiss', 'door_open', 'door_close', 'compressor', 'chime', 'click'] as const;
export type SfxName = (typeof SFX_NAMES)[number];

export type MachineScene = {
  version: 1;
  title?: string;
  fps?: number;
  env: {
    preset: EnvPreset;
    focus?: V3; // where the action is (shadow camera centre); default [0,1,0]
    fog?: number; // haze density multiplier (default 1)
    exposure?: number; // default 1
    props?: boolean; // preset set dressing (kitchen counters, workshop bench...), default true
    fg?: ShotFg; // default foreground particle layer for every shot (default none)
    rim?: number; // rim-light strength multiplier (night preset; default 1)
  };
  grade?: Grade; // film-wide default grade
  parts: Part[];
  anims?: Anim[];
  shots: Shot[];
  captions?: {
    words?: Word[]; // whisper timings (global seconds) — preferred
    lines?: CaptionLine[]; // or script lines; words are spread evenly until the next line
    emphasis?: string[]; // keywords drawn yellow
    y?: number; // caption centre line (default 1350)
  };
  sfx?: {at: number; kind: SfxName; gain?: number}[];
  audio?: {narration?: string; music?: string; musicGainDb?: number; sfxGainDb?: number; autoSfx?: boolean};
  render?: {
    pixelRatio?: number;
    shadowMap?: number;
    antialias?: boolean;
    shadows?: boolean;
    softShadows?: boolean; // PCF soft shadows (default true); false = plain PCF, cheaper
    shadowMinSize?: number; // metres: parts (and meshes) smaller than this cast no shadow (default 0 = all cast)
    lensGuard?: {margin?: number; maxRadius?: number; thin?: number; push?: boolean} | false; // camera collision: hide small props in the line of sight, pull the camera past large solid parts (default on)
    bloom?: {strength?: number; radius?: number; threshold?: number}; // post bloom on bright/emissive pixels
  };
};
