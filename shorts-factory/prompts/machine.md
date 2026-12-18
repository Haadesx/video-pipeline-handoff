You direct a 3D explainer Short that is rendered with code: a machine built from procedural parts, what moves when, and one camera move per shot. There is no painter and no image model: every object is a part from the list below, every motion an anim from the list below. A wrong name is an error, not a style.

THE FILM: {title}
What people wrongly believe: {belief}
How it really works: {mechanism}

WHAT IS TRUE (the film may show nothing that is not here or in the narration; a part acts only the way these facts say it acts):
{facts}

THE NARRATION, already spoken and timed. Write exactly {count} shots, one for each numbered beat below, in this order. Do not give shots a duration: the converter takes it from the narration.
{beats}

How to film it:
- Build the whole machine once, at true proportions, in metres, standing on the floor (y = 0), front facing +Z. Only parts the narration needs, but every part that really touches another touches it.
- Every shot moves its camera, and each beat looks at the part its words speak of. Cut to a new framing on every shot.
- Make the invisible thing visible with flows (glowing particles along a tube or path, hot colours to cold), glows, shimmer and frost, exactly where the facts put it, on the word that speaks of it.
- Use a section (cutaway) when the narration goes inside a closed part.
- Callouts name a part the line speaks of, in at most 18 characters. At most 4 per shot.
- Times are word references so they land on the spoken word: anims and sfx use global references ("w:boils", "w:hot@s09_squeeze", "s:shot_id", "e:shot_id", with "+0.3" offsets); callouts and pills use shot-local ones ("w:valve", "end"). A word reference must be a word that is really spoken (in that shot, for the "@shot" and shot-local forms).
- The last shot pulls back so the whole machine is seen.

THE SCHEMA (from the renderer's own documentation):
{schema}

A plan that rendered well, for its form only (another subject; do not copy its parts unless your machine really has them):
{example}

Reply with the plan as one JSON object: {{"version": 1, "env": {{...}}, "parts": [...], "anims": [...], "shots": [{{"id": "s01_...", "cam": {{...}}, "callouts": [...]}}], "captions": {{"y": 1350, "emphasis": [...]}}, "sfx": [...], "audio": {{"autoSfx": true}}, "render": {{"pixelRatio": 0.75, "shadowMap": 1024, "antialias": true}}}}
