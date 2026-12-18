ON THE STAGE ALREADY
#kettle-open: a jug kettle cut open: water over a copper heating coil, a channel inside the handle, and at its lower end a strip of two metals above the switch.
Its parts, and where they are in the picture at zoom 1 when the shot begins: .water x 77 to 724, y 610 to 1161; .coil x 241 to 748, y 957 to 1183; .handle-steam x 583 to 939, y 439 to 952; .bimetal x 741 to 924, y 981 to 1013, at the end x 741 to 927, y 981 to 1031; .switch x 756 to 1020, y 1013 to 1081
Its handles:
boil: 0 is "the water is still, the coil dull", 1 is "the coil glows orange and bubbles rise through the water". In this shot it begins at 1 and must end at 0.
steam: 0 is "no steam anywhere", 1 is "steam gathers under the lid and streams down the channel in the handle to the strip". In this shot it begins at 0 and must end at 1.
strip: 0 is "the strip is straight", 1 is "its free end is bent down onto the switch". In this shot it begins at 0 and must end at 1.
switch: 0 is "on: the lever touches its contact", 1 is "off: the lever has tipped away from the contact". In this shot it begins at 0 and must end at 1.
The order of events, whatever the order of the words: steam, then strip, then switch, then boil.

NARRATION: "Steam slips down the handle, warms a strip of two metals, and the strip bends onto the switch."
D = 7.55 s. Spoken words: Steam 0.05, slips 0.45, down 0.84, the 1.19, handle, 1.50, warms 2.10, a 2.49, strip 2.71, of 3.10, two 3.36, metals, 3.67, and 4.27, the 4.57, strip 4.88, bends 5.27, onto 5.66, the 6.01, switch. 6.32

```plan
0.00 whole kettle, boiling hard
0.15 steam gathers and streams; 0.35-1.35 camera to the channel in the handle
1.95-2.65 camera follows it down to strip and switch, there before "strip"
2.10 "warms": a glow grows on the strip (x 741-924, y 997)
3.67 the strip stirs, 5.27 "bends": it comes down in 0.95 s and touches the switch at 6.22
6.32 "switch": the lever tips in 0.1 s, the kettle shivers
6.50 the coil goes dull: effect after cause; 6.55-7.35 camera back to the whole kettle, still water
```
```svg
<g class="world">
  <ellipse id="warm" cx="832" cy="997" rx="135" ry="44" fill="#FF7A2E" opacity="0" filter="url(#blur)"/>
</g>
```
```js
const bend = S.at('bends'), trip = S.at('switch');
S.pose({ steam: 1 }, 0.15, 0.9);
S.look('.handle-steam', 0.62, 0.35, 1.0);                              // the camera goes where the steam goes
S.look('.bimetal, .switch', 0.6, 1.95, 0.7);
S.to('#warm', { opacity: 0.6, duration: 1.6 }, S.at('warms'));
S.frame(t => S.$('#warm').setAttribute('ry', 44 + 5 * Math.sin(t * 7)));   // heat is never still
S.pose({ strip: 0.12 }, S.at('metals'), 0.5);                          // it stirs: the run-up
S.cam({ z: 2.75 }, 3.2, 2.6, 'sine.inOut');                            // a slow push while it bends
S.pose({ strip: 1 }, bend, 0.95);
S.pose({ switch: 1 }, trip, 0.1).shake('#kettle-open', trip + 0.05, 0.3, 7);
S.look('#kettle-open', 0.9, trip + 0.23, 0.8);
S.pose({ boil: 0 }, trip + 0.2, 0.7).to('#warm', { opacity: 0.25, duration: 0.7 }, trip + 0.3);   // and the whole kettle calms down
S.sfx('whoosh', 0.4, 0.6).sfx('click', trip);
```
