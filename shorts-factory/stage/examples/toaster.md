ON THE STAGE ALREADY
#toaster-open: a toaster cut open: two slices on a carriage between glowing wires, a stretched spring that wants to throw them up, and a small electromagnet that holds the carriage down.
Its parts, and where they are in the picture at zoom 1 when the shot begins: .toast x 137 to 671, y 777 to 1080, at the end x 137 to 671, y 519 to 822; .spring x 818 to 867, y 732 to 1059, at the end x 818 to 867, y 732 to 801; .magnet x 718 to 811, y 1119 to 1165; .carriage x 102 to 945, y 1046 to 1119, at the end x 102 to 945, y 788 to 861
Its handles:
lever: 0 is "up: the bread sticks out of the slots, the spring is short", 1 is "down: the slices sit between the wires, the latch plate touches the magnet, the spring is stretched". In this shot it begins at 1 and must end at 0.
heat: 0 is "the wires are dark grey", 1 is "the wires glow bright orange". In this shot it begins at 1 and must end at 0.
magnet: 0 is "the coil is dull, no pull lines", 1 is "blue pull lines reach from the magnet to the latch plate". In this shot it begins at 1 and must end at 0.
The order of events, whatever the order of the words: heat, then magnet, then lever.

NARRATION: "Cut the current, and the magnet lets go. The spring throws your toast up."
D = 6.29 s. Spoken words: Cut 0.05, the 0.36, current, 0.66, and 1.31, the 1.61, magnet 1.92, lets 2.36, go. 2.71, The 3.31, spring 3.61, throws 4.05, your 4.49, toast 4.84, up. 5.24

```plan
0.00 whole toaster, glowing; slow push
0.66 "current": wires die over 0.9 s, and their light on the counter with them
1.00-1.85 camera to the magnet, there before its word
2.36 "lets": the pull flickers, catches once more; 2.71 "go": gone, the carriage stirs by a hair
3.00-3.80 camera steps back: the throw needs room above the slots (y 519)
4.05 "throws": lever snaps up in 0.13 s; 4.17 it hits its stop, the toaster shakes
4.15-5.3 crumbs leave the slots (x 170-640, y 740) and land on the counter (y 1235)
4.60 steam rises from the tops of the slices (x 270 and 535, y 510)
4.70-6.20 slow push toward the toast, hold
```
```svg
<g class="world">
  <ellipse id="warm" cx="405" cy="1268" rx="430" ry="40" fill="#FF8A3C" opacity=".5" filter="url(#blur)"/>
  <g id="steam" fill="none" stroke="#fff" stroke-width="26" stroke-linecap="round" filter="url(#soft)" opacity="0"><path/><path/></g>
  <g id="crumbs" fill="#A9682C"><path d="M-9 4L-3 -8L8 -5L9 6L-2 9Z"/><path d="M-7 5L-5 -6L6 -7L9 3L1 8Z"/><path d="M-10 2L-2 -7L9 -2L5 8Z"/><path d="M-8 6L-4 -8L8 -4L7 7Z"/><path d="M-9 4L-3 -8L8 -5L9 6L-2 9Z"/><path d="M-7 5L-5 -6L6 -7L9 3L1 8Z"/><path d="M-10 2L-2 -7L9 -2L5 8Z"/><path d="M-8 6L-4 -8L8 -4L7 7Z"/></g>
</g>
```
```js
const off = S.at('current'), free = S.at('go'), up = S.at('throws');
S.cam({ z: 1.08 }, 0, 1, 'sine.in');                                   // the picture leans in from the first frame
S.pose({ heat: 0 }, off, 0.9).to('#warm', { opacity: 0, duration: 0.9 }, off);   // the light on the counter belongs to the wires
S.look('.magnet', 0.34, 1.0, 0.85);                                    // there before the narrator says "magnet"
// the pull flickers, catches once more, and is gone: the viewer sees it let go
S.pose({ magnet: 0.25 }, free - 0.35, 0.06).pose({ magnet: 0.85 }, free - 0.24, 0.1).pose({ magnet: 0 }, free, 0.1);
S.pose({ lever: 0.965 }, free + 0.14, 0.08);                           // loose now, it stirs by a hair: the run-up
S.look('#toaster-open', 0.92, free + 0.3, 0.8);
S.pose({ lever: 0 }, up, 0.13).shake('#toaster-open', up + 0.12, 0.4, 12);       // the spring acts, then everything answers
const fly = S.val(0), puff = S.val(0);
S.tl.to(fly, { v: 1, duration: 1.15, ease: 'none' }, up + 0.1).to(puff, { v: 1, duration: 0.8 }, up + 0.5);
S.frame(t => {
  // thrown up, pulled down: every crumb lands on the counter and stays there
  S.$$('#crumbs path').forEach((c, i) => {
    const k = S.clamp(fly.v * (0.85 + 0.3 * S.rand(i))), x = 170 + 64 * i + (S.rand(i + 20) - 0.5) * 300 * k;
    c.setAttribute('transform', `translate(${x} ${740 - (900 + 500 * S.rand(i + 9)) * k * (1 - k) + 495 * k * k}) rotate(${500 * k * (S.rand(i + 5) - 0.5)})`);
    c.setAttribute('opacity', fly.v > 0 ? 1 : 0);
  });
  S.$$('#steam path').forEach((p, i) => {
    let d = '';
    for (let k = 0; k <= 10; k++) d += `${k ? 'L' : 'M'}${270 + 265 * i + (4 + 3 * k) * Math.sin(k * 0.6 - t * 2.4 + i * 2)} ${510 - k * 24 * puff.v}`;
    p.setAttribute('d', d);
  });
});
S.to('#steam', { opacity: 0.75, duration: 0.7 }, up + 0.5);
S.look('.toast', 0.66, up + 0.65, 1.5, 'sine.inOut');
S.sfx('click', free).sfx('pop', up).sfx('thud', up + 0.12, 0.7);
```
