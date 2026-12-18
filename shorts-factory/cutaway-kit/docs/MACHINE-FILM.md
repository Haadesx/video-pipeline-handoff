# MachineFilm: code-rendered 3D machine explainers

A `machine.json` scene describes a machine built from procedural parts, what moves
when, and one camera move per shot. Remotion renders it with three.js
(`@remotion/three`) at 1080x1920, 30 fps. Every frame is a pure function of time.
There is no physics, no randomness and no external assets.

```
src/machine/types.ts      the schema (name lists are the source of truth)
src/machine/eval.ts       time -> part state, section planes, camera pose (pure)
src/machine/parts/        procedural parts library (bevelled geometry)
src/machine/materials.ts  material presets (PBR, lit by a RoomEnvironment PMREM)
src/machine/env.ts        set presets: sky, workshop, studio, kitchen, night
src/machine/fg.ts         foreground particle layer (motes, snow, embers) per shot
src/machine/world.ts      builds the three.js world, update(t)
src/machine/MachineFilm.tsx  composition: canvas + callouts + pill + chunk captions + audio
tools/check_machine.py    validator
tools/episode_to_machine.py  episode folder + plan -> machine.json
tools/machine_stills.py   render chosen frames + a contact sheet
tools/machine_sfx.py      scene -> sfx.json for the factory mixer (factory/sound.py)
tools/make_machine_fridge.py  writes the fridge sample plan
```

## Writing a scene (for an LLM author)

Write JSON only. Keep these rules:

- Units: metres, degrees, seconds. Y is up and the floor is at y = 0. The front of the
  machine faces +Z (towards a camera at yaw 0).
- Every `type`, `material`, anim `type`, camera `move` and `ease` must be one of the
  names listed below. Anything else is an error.
- Give every part a unique snake_case `id`. Anims, shots and callouts refer to parts
  by id.
- Times: `anims[].at/out/dur` and `sfx[].at` are **global** film seconds. A shot's
  `callouts[].at/out` and `pill.at/out` are **shot-local** seconds.
- The film length is the sum of `shots[].duration`. Cut to a new camera setup every
  2 to 4 s.
- At most 4 callouts per shot. Callout text is 18 characters at most and is shown in
  capitals.
- Run `python3 tools/check_machine.py SCENE.json` before rendering.

### Minimal scene

```json
{
  "version": 1,
  "env": {"preset": "workshop", "focus": [0, 0.5, 0]},
  "parts": [
    {"id": "base", "type": "box", "pos": [0, 0.05, 0], "size": [0.6, 0.1, 0.4], "material": "painted_metal", "color": "#3b6ea5"},
    {"id": "wheel", "type": "gear", "pos": [0, 0.35, 0], "radius": 0.18, "teeth": 24, "thickness": 0.04, "material": "brass"}
  ],
  "anims": [
    {"type": "spin", "part": "wheel", "at": 0, "axis": "z", "rps": 0.5, "ramp": 1.0},
    {"type": "glow", "part": "wheel", "at": 3, "out": 5, "color": "#ff8a2a", "level": 0.8}
  ],
  "shots": [
    {"id": "wide", "duration": 3, "cam": {"look": [0, 0.3, 0], "dist": 1.8, "yaw": 25, "pitch": 15, "move": "orbit", "amount": 30}},
    {"id": "close", "duration": 3, "cam": {"look": "wheel", "dist": 0.6, "yaw": -15, "pitch": 5, "move": "push"},
     "callouts": [{"part": "wheel", "text": "Drive gear", "at": 0.5}],
     "pill": {"text": "Watt · 1781", "at": 0.2}}
  ],
  "captions": {"lines": [{"at": 0.2, "text": "This gear never stops turning.", "key": "gear"}]}
}
```

### Parts

Common fields are `id`, `type`, `pos` (the centre of the part's bounding box; for
tube and path parts it is the origin of `points`), `rot` [x, y, z] in degrees,
`scale`, `parent` (pos and rot are then relative to that part, which it follows),
`material`, `color` ('#rrggbb'), and `hidden` (bring it in with an `appear` anim).

| type | reads | notes |
|---|---|---|
| box | size [w,h,d], bevel | rounded box |
| cabinet | size, wall | hollow 5-wall shell, open at the front (+Z) |
| cylinder | radius + height (or size [d,h]), axis | default axis y |
| can | radius, height | rolled rims |
| tube | points, radius, bend | pipe through points (relative to pos); brass end fittings; flows run along it |
| path | points, bend | invisible; only carries flows and callouts |
| coil | radius, length, turns, wire, axis | helix |
| condenser | size [w,h], rows, radius, wire | serpentine pipe grid with wire rods; `wire: 0` leaves the rods off (evaporator) |
| fan | radius, blades | faces +Z; spin it about z |
| propeller | radius | two twisted blades |
| gear | radius, teeth, thickness | XY plane |
| piston | radius, stroke | sleeve, piston, rod, crank; drive with `pump` |
| compressor | radius, height | hermetic dome; motor and piston inside; drive with `pump`, show it with `section` |
| rod | length, radius, axis | default axis x |
| spring | radius, length, turns, wire | squash it with `squash` |
| glass | size [w,h,t] | glass panel |
| door | size, hinge left/right, swing, bins | pivots on its hinge edge; drive with `open`/`close` |
| shelf | size [w,-,d] | thin glass shelf |
| bottle | radius, height | |
| carton | size [w,h,d] | gable-top carton |
| apple | radius | |
| fins | size, count | heat-sink fin block |
| valve | radius, axis | small brass valve |
| arrow | length, radius | points along +X; rotate it |
| lamp | radius, intensity, light | glowing bulb that also lights the scene |
| figure | height, pose stand/point/reach/walk | stylised mannequin, no detailed hands; keep it small in frame |
| hand | length, grip open/grip/point | mannequin forearm + hand; origin at the wrist, fingers along +Y (rot [90,0,0] points them to +Z) |
| jar | radius, height, color (contents), text | glass jar, gold lid, printed label |
| carrot | length, radius | along +Y, with leaves |
| lettuce | radius | leafy head |
| eggs | size [w,-,d], count | tray of eggs |
| label | size [w,h], text, color (ground), ink | flat printed plate (badges, rating plates); `\n` breaks lines |

`seams: true` on cabinet and door adds dark panel seams (cabinet: side seams and a kick-plate
grille; door: freezer split line). Cartons print `text` (default MILK). Compressors carry a
terminal box, a rating plate and a base plate; condensers with wires get mounting rails.

Materials: `painted_metal`, `brushed_steel`, `chrome`, `copper`, `brass`,
`white_plastic`, `black_plastic`, `rubber`, `glass`, `frost`, `wood`, `enamel`,
`food`, `glow_hot`, `glow_cold`, `glow_white`. `color` tints any of them.

### Anims

Every anim has `type` and `at`. Most also take `dur` (default about 1 s), `out` (when
it stops or reverses) and `ease`.

| type | fields | effect |
|---|---|---|
| spin | part, axis, rps, ramp | keeps turning; spins up and down over `ramp` s |
| pump | part, rate | drives a piston or compressor, strokes per second |
| move | part, by [x,y,z] | slides by `by` metres over `dur` and stays there |
| turn | part, by [x,y,z] | rotates by `by` degrees and stays there |
| oscillate | part, axis, amount or degrees, rate | back and forth |
| press | part, axis, depth | pushed in and released once |
| squash | part, axis, amount, rate | springs |
| open / close | part (a door) | swings to `swing` and back |
| flow | part (tube/path/coil/condenser), colors, stops, speed, count, size, shape dot/dash/arrow, reverse, trail, jitter, glow | glowing particles along the pipe with a colour ramp (hot to cold); `trail` 0..6 fading ghost copies behind each one (3 reads as a streak), `jitter` 0..1 size/brightness/speed variation (default 0.25), `glow` halo strength |
| shimmer | part, height, color | heat waves rising above it |
| frost | part, crystals, color | ice film grows over it during `dur`; `crystals` (0..600) six-armed crystal sprites are scattered over its surface and appear one by one |
| glow | part, color, level 0..3, pulse | emissive glow, optional pulse in Hz; also dims or brightens lamps |
| section | parts[], axis, side +/-, from, to, cap | cutaway: a plane sweeps from `from` to `to` and removes the `side` half; cut faces are drawn in `cap` colour; reverses at `out`. Compressor and piston parts lose only their casing |
| explode | parts[], center, amount | parts move away from `center` |
| appear / disappear | part, style pop/rise/grow | eased in or out (`appear` overshoots by default) |

Eases: `standard`, `smooth`, `decel`, `accel`, `linear`, `sine`, `snap`, `overshoot`.

### Shots and camera

```json
{"id": "s05_compressor", "duration": 3.2,
 "cam": {"look": "compressor", "dist": 0.75, "yaw": 70, "pitch": 16, "fov": 38,
         "move": "push", "amount": 0.32, "ease": "smooth", "drift": 1},
 "callouts": [{"part": "compressor", "offset": [0, -0.05, 0], "text": "Compressor", "at": 0.7, "side": "left"}],
 "pill": {"text": "Jacob Perkins · 1834", "at": 0.15}}
```

- `look` is a point or a part id (the part's position at the shot start). The eye is
  either `pos`, or `dist` + `yaw` + `pitch` around `look`. Yaw 0 is in front (+Z),
  yaw 90 is on +X, pitch is upwards. fov is vertical (default 38).
- The camera must not sit inside a solid part. For close-ups inside a cabinet, keep
  the eye inside the walls (small yaw).
- Moves over the whole shot:

| move | amount (default) |
|---|---|
| static | none, but handheld drift only |
| push | fraction of distance closer (0.28) |
| pull | fraction further (0.35) |
| orbit | yaw degrees (30) |
| crane | pitch degrees (18) |
| rise | metres up (0.4); the target rises 60% as much |
| truck | metres sideways (0.5) |
| to | to: a second camera spec |

- `drift` 0..2 scales the seeded handheld wobble (default 1). The default ease
  `smooth` never fully stops.
- `spin` (degrees per second) adds a constant orbit on top of any move, so a shot never
  settles. `punch` (fraction of dist, e.g. 0.25) starts the shot that much further out and
  snaps in over `punchDur` s (default 0.55) with a decelerating ease: cuts land on motion.
- `fg` (or `env.fg` for every shot): a foreground particle layer drifting between the
  camera and its target, fixed in the world for the shot so camera moves parallax against
  it: `{"kind": "motes" | "snow" | "embers" | "none", "color", "count" (<=160), "size"
  (fraction of the shot's scale), "speed", "opacity"}`.
- `grade`: `{"exposure", "saturation", "contrast", "tint": "#rrggbb", "tintAmount" 0..1,
  "to": {...}}` colour-grades the 3D picture only (captions and callouts stay clean); `to`
  is reached at the shot end, so a shot can warm up while heat is explained. A scene-level
  `grade` is the default every shot starts from.
- Callouts: the dot sits on the part (plus `offset`, in the part's frame); the tag goes
  to `side` (auto by default) and is kept above the caption band.
- Pill: black rounded label near the top, for names, dates and labels.

### Captions, sound, render

- `captions.words` (global `{text, start, end}`, from the episode) is preferred. Without
  it, `captions.lines` (`{at, text, key}`) are spread word by word. Captions are drawn
  in "chunk" style: 2 to 4 words, bold white with a dark outline, centred at y 1350
  (`captions.y`), with the first `emphasis` word of each chunk in yellow #ffd84d.
- `sfx`: `{at, kind, gain}` with kind whoosh, whip, pop, tick, zap, hum, riser or
  thud (played in the Remotion preview), or hiss, door_open, door_close, compressor, chime,
  click (mixer only: `tools/machine_sfx.py` exports every cue for `factory/sound.py`). With `audio.autoSfx` (default on), cuts get a whoosh, callouts a pop, pills a
  tick and sections a riser, with explicit cues taking priority.
- `audio.narration` / `audio.music` are paths under `public/`.
- `render`: `pixelRatio` (0.75 is the speed/quality sweet spot on CPU), `shadowMap`
  (1024), `antialias`, `shadows`, `softShadows` (false = plain PCF), `shadowMinSize`
  (metres; smaller parts and meshes cast no shadow, the shadow pass is draw-call bound),
  `bloom` `{strength, radius, threshold}` (UnrealBloom post pass; looks best but costs about
  +50% per frame on SwiftShader, so leave it off for cloud renders).

### Look

`env.preset: "night"` is a dark navy kitchen with a cool key, warm (right) and cold (left)
rim lights from behind and a warm pool behind the machine, so silhouettes and glowing flows
read against a dark ground; `env.rim` scales the rims.

### Final sound

The film's own `<Audio>` is a preview. For delivery, mix one continuous track:

```
python3 tools/machine_sfx.py src/data/machine-fridge.json /tmp/sfx.json
cd .. && python3 -m factory.sound NARRATION.wav /tmp/sfx.json mix.wav --duration 56.93
```

(music bed + room tone under the voice, effects on the cues, -14 LUFS, true peak <= -1 dBTP,
no silent gaps), then mux it over a `--muted` render.

## From an episode

The episode folder holds `clock.json` (scenes with scene-local word starts, plus
`beats` with global t0/t1), `narration.wav` and optionally `sfx.json`. Write a plan,
which is a machine.json with **no shot durations and no caption words**, and one
shot per beat (or per scene). Times can be word references:

- anims and sfx (global): `"w:boils"`, `"w:boils#2"`, `"w:hot@s09_squeeze"` (first
  match inside that shot), `"s:s12_leaving"` (shot start), `"e:s12_leaving"` (shot end),
  each with an optional offset such as `"w:pipe+0.3"`;
- callouts and pills (shot-local): `"w:valve"`, `"w:valve#2-0.1"`, `"end"`.

```
python3 tools/make_machine_fridge.py            # writes src/data/machine-fridge.plan.json
python3 tools/episode_to_machine.py /mnt/project-files/video-pipeline/overnight/fridge-episode \
    src/data/machine-fridge.plan.json src/data/machine-fridge.json
python3 tools/check_machine.py src/data/machine-fridge.json
```

The converter snaps shot boundaries to whole frames, so the film is exactly as long
as the narration. It copies narration.wav to `public/episodes/<slug>/`, which git
ignores (run the converter again on a fresh checkout). Plan keys that start with `_`
are notes and are dropped.

## Rendering

Locally on a Mac (real GPU):

```
npx remotion render src/index.ts MachineFilm out/fridge.mp4
```

In the cloud container (no GPU, Chromium 158, SwiftShader):

```
npx remotion render src/index.ts MachineFilm OUT.mp4 \
  --browser-executable=/home/user/browsers/chromium --gl=swangle \
  --chromium-flags='{"enable-unsafe-swiftshader":true}' \
  --concurrency=2 --timeout=240000
```

`--gl=swiftshader` fails here ("Error creating WebGL context"). `swangle` needs
`--enable-unsafe-swiftshader`, which Remotion does not add. Concurrency above 2 is
slower, because all tabs share one SwiftShader GPU process. The first frame takes
about 40 s to compile shaders, hence the long timeout. At pixelRatio 0.75 a frame
takes about 1.1 s.

Stills and a contact sheet:

```
python3 tools/machine_stills.py src/data/machine-fridge.json /tmp/st --mid      # middle of every shot
python3 tools/machine_stills.py src/data/machine-fridge.json /tmp/st --times 1.2,8.8 --debug
```

The `MachineFilmDebug` composition prints the shot id and time on every frame.

## Making it fast enough

In order of cost: pixel ratio, anti-aliasing, shadow map size, flow particle counts.
Keep the output 1080x1920. Lower `render.pixelRatio` (0.6 is still acceptable) before
anything else. Physical materials (clearcoat, transmission) were dropped for speed;
glass is a plain transparent standard material.
