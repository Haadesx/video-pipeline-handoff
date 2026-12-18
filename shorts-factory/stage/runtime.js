// The stage every film plays on. A film is a list of scenes; a scene is SVG plus a script that
// receives `S`. Everything is a pure function of time, so any frame can be rendered on its own.
(() => {
  const W = 1080, H = 1920, HERO = { x: 540, y: 720 };
  const NS = 'http://www.w3.org/2000/svg';
  const FILM = window.FILM, problems = (window.PROBLEMS = []);
  const svg = document.getElementById('stage'), film = document.getElementById('film');
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const rand = i => { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
  const norm = w => w.toLowerCase().replace(/[^a-z0-9]/g, '');
  const make = (tag, attrs = {}, parent) => {
    const el = document.createElementNS(NS, tag);
    for (const k in attrs) el.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(el);
    return el;
  };
  // ids are private to where they were written (`from`): a scene, the place, a drawing
  const scope = (markup, p, from = markup) => {
    const ids = new Set([...from.matchAll(/\bid="([\w-]+)"/g)].map(m => m[1])), own = id => (ids.has(id) ? `${p}--${id}` : id);
    return [own, markup.replace(/\bid="([\w-]+)"/g, (_, i) => `id="${own(i)}"`)
      .replace(/url\(\s*(['"]?)#([\w-]+)\1\s*\)/g, (_, q, i) => `url(${q}#${own(i)}${q})`)
      .replace(/href="#([\w-]+)"/g, (_, i) => `href="#${own(i)}"`)];
  };
  // where an element is, in the coordinates of another one: [left, top, right, bottom]
  const between = (el, frame) => frame.getScreenCTM().inverse().multiply(el.getScreenCTM());
  const boxIn = (els, frame) => {
    const at = els.flatMap(el => {
      const b = el.getBBox(), m = between(el, frame);
      if (!b.width && !b.height) return [];
      return [[b.x, b.y], [b.x + b.width, b.y], [b.x, b.y + b.height], [b.x + b.width, b.y + b.height]].map(([x, y]) => [m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f]);
    });
    return [Math.min, Math.max].flatMap(pick => [0, 1].map(i => pick(...at.map(p => p[i]))));
  };

  // A drawing with handles. A handle is a number from 0 to 1, and `code` says what each one does: flap: (v, t, run, all) => P.turn('.flap', -14 * v, 90, 40).
  // v is where it stands, t the time, run how many seconds it has been running at full speed, all where every handle stands. All points are in the drawing's own coordinates.
  function puppet(el, code) {
    const rest = new Map(), streams = {}, matrix = m => `matrix(${m.a} ${m.b} ${m.c} ${m.d} ${m.e} ${m.f})`;
    const remember = e => {
      const m = between(e.parentNode, el), still = m.isIdentity;
      rest.set(e, [still ? '' : matrix(m.inverse()), `${still ? '' : matrix(m)} ${e.getAttribute('transform') || ''}`, e.getAttribute('transform') || '']);
    };
    el.querySelectorAll('[class]').forEach(remember);  // now, while nothing has moved yet
    let moves = new Map(), flowing = new Set(), acting;
    const touched = {};  // handle: what it acts on
    const all = sel => {
      const found = [...el.querySelectorAll(sel)];
      (touched[acting] ||= new Set()).add(sel);
      if (!found.length) throw Error(`nothing in the drawing matches "${sel}"`);
      return found;
    };
    const push = (sel, move) => all(sel).forEach(e => moves.set(e, `${moves.get(e) || ''} ${move}`));
    const P = {
      turn: (sel, degrees, x = 0, y = 0) => push(sel, `rotate(${degrees} ${x} ${y})`),
      move: (sel, x, y = 0) => push(sel, `translate(${x} ${y})`),
      grow: (sel, kx, ky = kx, x = 0, y = 0) => push(sel, `translate(${x} ${y}) scale(${kx} ${ky}) translate(${-x} ${-y})`),
      fade: (sel, v) => all(sel).forEach(e => e.setAttribute('opacity', clamp(v))),
      set: (sel, name, v) => all(sel).forEach(e => e.setAttribute(name, v)),
      // drops that travel along a path: gas, water, air, charge, heat
      flow(sel, v, run, { n = 9, r = 9, color = 'var(--a)', speed = 0.5, soft = false } = {}) {
        flowing.add(sel);
        streams[sel] ||= all(sel).map(p => ({ p, len: p.getTotalLength(), drops: Array.from({ length: n }, (_, i) =>
          make('circle', { fill: color, r: r * (0.7 + 0.6 * rand(i)), ...(soft ? { filter: 'url(#soft)' } : {}) }, p.parentNode)) }));
        for (const { p, len, drops } of streams[sel]) drops.forEach((d, i) => {
          const k = (i / n + run * speed) % 1, at = p.getPointAtLength(k * len);
          d.setAttribute('cx', at.x);
          d.setAttribute('cy', at.y);
          d.setAttribute('opacity', clamp(v) * clamp(Math.min(k, 1 - k) / 0.08));
        });
      },
    };
    const handles = new Function('P', `return {${code}}`)(P);
    return { el, handles, touched, paint(now) {
      const was = moves;  // a part no handle moves this frame stands where it was drawn, however the frame was reached
      moves = new Map();
      flowing = new Set();
      for (const n in handles) try { acting = n; handles[n](...now(n)); } catch (e) { throw Error(`the handle ${n} does not work: ${e.message}`); }
      for (const e of was.keys()) if (!moves.has(e)) e.setAttribute('transform', rest.get(e)[2]);
      for (const sel in streams) if (!flowing.has(sel)) streams[sel].forEach(s => s.drops.forEach(d => d.setAttribute('opacity', 0)));
      for (const [e, move] of moves) {
        if (!rest.has(e)) remember(e);
        const [before, after] = rest.get(e);
        e.setAttribute('transform', `${before}${move} ${after}`);
      }
    } };
  }

  gsap.defaults({ duration: 0.6, ease: 'power3.inOut', overwrite: false });
  const master = gsap.timeline({ paused: true });
  const sfx = (window.SFX = []);

  // The ground is painted one picture wide. Mirrored to both sides and downward it never ends, wherever the camera goes.
  const floor = FILM.set && `<defs><clipPath id="floor-tile"><rect y="1236" width="${W}" height="764"/></clipPath></defs>`
    + ['-1 -1 0 4000', '1 -1 0 4000', '-1 -1 2160 4000', '-1 1 0 0', '-1 1 2160 0'].map(m => m.split(' ')).map(([sx, sy, x, y]) => `<use href="#floor" transform="translate(${x} ${y}) scale(${sx} ${sy})"/>`).join('')
    + `<g id="floor" clip-path="url(#floor-tile)">${scope(FILM.set.ground || '', 'set', (FILM.set.far || '') + FILM.set.ground)[1]}</g>`;

  function build(spec) {
    const root = make('g', { class: 'scene', id: spec.id }, film);
    let markup = spec.svg.replace(/<!--[\s\S]*?-->/g, '');
    if (spec.main || spec.set) {  // what is the same in every shot stands there already: the place, and the object the shot is about
      if (!/<g[^>]*class="world"/.test(markup)) markup = `<g class="world">${markup}</g>`;
      if (!/<g[^>]*class="far"/.test(markup)) markup = `<g class="far"></g>${markup}`;
      const into = (layer, more) => { markup = markup.replace(new RegExp(`<g[^>]*class="${layer}"[^>]*>`), tag => (tag.endsWith('/>') ? `${tag.slice(0, -2)}>${more}</g>` : tag + more)); };
      if (markup.includes(`data-cast="${spec.main}"`)) problems.push(`${spec.main} already stands on the stage as #${spec.main}. Do not place it again: move the camera with S.look and its handles with S.pose`);
      into('far', spec.set ? scope(FILM.set.far || '', 'set', FILM.set.far + FILM.set.ground)[1] : '');
      into('world', (spec.set ? floor : '') + (spec.main ? `<g id="${spec.main}" data-hero="1" data-cast="${spec.main}" transform="${FILM.at[spec.main]}"></g>` : ''));
    }
    markup = markup.replace(/<g([^>]*?)data-cast="([\w-]+)"([^>]*?)(\/>|>\s*<\/g>)/g, (_, a, name, b) => {
      if (!FILM.cast[name]) problems.push(`no cast object called "${name}"; the cast is: ${Object.keys(FILM.cast).join(', ')}`);
      return `<g${a}data-cast="${name}"${b}>${FILM.cast[name] ? scope(FILM.cast[name], name)[1] : ''}</g>`;
    });
    // ids are private to a scene, so two scenes may both have a #phone
    const [own, mine] = scope(markup, spec.id);
    markup = mine;
    const parsed = new DOMParser().parseFromString(`<svg xmlns="${NS}" xmlns:xlink="http://www.w3.org/1999/xlink">${markup}</svg>`, 'image/svg+xml');
    const broken = parsed.querySelector('parsererror');
    if (/<(style|script|image|foreignObject)\b/i.test(markup)) problems.push('no <style>, <script>, <image> or <foreignObject>: paint with attributes');
    if (broken) problems.push('the SVG is not well formed: ' + broken.textContent.replace(/\s+/g, ' ').slice(0, 260));
    root.innerHTML = markup;

    const tl = gsap.timeline(), painters = [], notes = [];
    // Where every handle stands is planned for the whole film, so what was shut at the end of one shot is shut at the start of the next.
    const planned = spec.states || {}, course = {}, puppets = [];
    for (const el of root.querySelectorAll('[data-cast]')) if (FILM.rigs?.[el.dataset.cast]) {
      try {
        puppets.push(puppet(el, FILM.rigs[el.dataset.cast]));
        for (const n in puppets.at(-1).handles) course[n] = [];
      } catch (e) { problems.push(`the handles of ${el.dataset.cast} do not work: ${e.message}`); }
    }
    const value = (n, t) => course[n].reduce((v, m) => {
      const k = clamp((t - m.at) / m.dur);
      return v + (m.to - v) * k * k * (3 - 2 * k);
    }, planned[n]?.[0] ?? 0);
    const ran = (n, t) => { let sum = 0; for (let k = 0; k < t * 30; k++) sum += value(n, k / 30) / 30; return sum; };
    // around the middle of the element, unless the shot names a hinge
    const turn = v => (v.svgOrigin || v.transformOrigin ? v : { transformOrigin: '50% 50%', ...v });
    const scoped = sel => sel.replace(/#([\w-]+)/g, (_, i) => '#' + own(i));
    const note = text => notes.includes(text) || notes.push(text);
    const tween = (how, sel, ...rest) => {
      const free = S.$$(sel).filter(el => !puppets.some(p => p.el !== el && p.el.contains(el)));
      if (free.length) tl[how](free, ...rest);
      else note(`"${sel}" is a part of the object, and only its handles move it, so that nothing comes loose: use S.pose`);
      return S;
    };
    const S = {
      D: spec.dur, tl, rand, clamp,
      $$(sel) {
        if (typeof sel !== 'string') return [].concat(sel);
        const found = [...root.querySelectorAll(scoped(sel))];
        if (!found.length) throw Error(`nothing in this scene matches "${sel}"`);
        return found;
      },
      $: sel => S.$$(sel)[0],
      // when the narrator says a word (seconds from the start of this scene)
      at(word, n = 1) {
        const want = norm(word), hits = spec.words.filter(w => norm(w.text) === want);
        const pick = hits[n - 1] || hits[0] || spec.words.find(w => norm(w.text).startsWith(want));
        if (!pick) throw Error(`S.at("${word}"): the narrator never says that here. Words: ${spec.words.map(w => w.text).join(' ')}`);
        return pick.start;
      },
      to: (sel, vars, at = 0) => tween('to', sel, turn(vars), at),
      from: (sel, vars, at = 0) => tween('from', sel, turn(vars), at),
      fromTo: (sel, a, b, at = 0) => tween('fromTo', sel, turn(b.svgOrigin ? { svgOrigin: b.svgOrigin, ...a } : a), b, at),
      set: (sel, vars, at = 0) => tween('set', sel, turn(vars), at),
      val: v => ({ v }),
      frame: fn => (painters.push(fn), S),
      pop: (sel, at, dur = 0.55) => S.fromTo(sel, { scale: 0, opacity: 0 }, { scale: 1, opacity: 1, duration: dur, ease: 'back.out(1.7)', stagger: 0.07 }, at),
      draw(sel, at, dur = 0.8) {
        for (const el of S.$$(sel)) {
          const n = el.getTotalLength();
          tl.fromTo(el, { strokeDasharray: n, strokeDashoffset: n, opacity: 1 }, { strokeDashoffset: 0, duration: dur, ease: 'power2.inOut' }, at);
        }
        return S;
      },
      count(sel, { from = 0, to, at = 0, dur = 1, format = v => Math.round(v).toLocaleString('en-US'), ease = 'power2.out' }) {
        const el = S.$(sel), box = { v: from };
        tl.to(box, { v: to, duration: dur, ease }, at);
        return S.frame(() => { el.textContent = format(box.v); });
      },
      shake(sel, at, dur = 0.4, px = 10) {
        const wrap = S.$$(sel).map(nest);
        return S.frame(t => {
          const k = t >= at && t < at + dur ? px * (1 - (t - at) / dur) : 0;
          wrap.forEach(w => w.setAttribute('transform', `translate(${k * Math.sin(t * 73)} ${k * Math.cos(t * 61)})`));
        });
      },
      idle(sel, { y = 8, x = 0, rot = 0, period = 3.2 } = {}) {
        const wrap = S.$$(sel).map(nest);
        return S.frame(t => wrap.forEach((w, i) => {
          const p = (t / period + i * 0.23) * 2 * Math.PI;
          w.setAttribute('transform', `translate(${x * Math.cos(p)} ${y * Math.sin(p)}) rotate(${rot * Math.sin(p * 0.5)})`);
        }));
      },
      // things travelling along a path: charges, bits, light, sound, water
      flow(path, { n = 8, start = 0, end = spec.dur, speed = 420, r = 12, color = 'var(--a)', shape = 'dot', back = false, fade = 60 } = {}) {
        const p = S.$(path), len = p.getTotalLength(), gap = len / n, group = make('g', {}, p.parentNode);
        const art = { dot: `<circle r="${r}"/>`, bit: `<rect x="${-r}" y="${-r}" width="${2 * r}" height="${2 * r}" rx="${r * 0.3}"/>`,
          pill: `<rect x="${-1.8 * r}" y="${-0.6 * r}" width="${3.6 * r}" height="${1.2 * r}" rx="${0.6 * r}"/>`,
          bolt: `<path d="M${-0.5 * r} ${-1.5 * r}L${0.9 * r} ${-1.5 * r}L${0.2 * r} ${-0.2 * r}L${r} ${-0.2 * r}L${-0.6 * r} ${1.6 * r}L${-0.1 * r} ${0.3 * r}L${-r} ${0.3 * r}Z"/>` }[shape] || shape;
        const items = Array.from({ length: n }, () => { const g = make('g', { fill: color }, group); g.innerHTML = art; return g; });
        const rate = typeof speed === 'object' ? speed : { v: speed };
        return S.frame(t => items.forEach((g, i) => {
          const gone = (t - start) * rate.v - i * gap;
          const live = t >= start && gone >= 0 && (t <= end || (gone % len) > (t - end) * rate.v);
          let d = gone % len;
          if (back) d = len - d;
          const a = p.getPointAtLength(clamp(d, 0, len)), b = p.getPointAtLength(clamp(d + (back ? -2 : 2), 0, len));
          g.setAttribute('transform', `translate(${a.x} ${a.y}) rotate(${Math.atan2(b.y - a.y, b.x - a.x) * 57.3})`);
          g.setAttribute('opacity', live ? clamp(Math.min(d, len - d) / fade) : 0);
        }));
      },
      // a travelling sine on a <path>; amp and len may be S.val() boxes you tween
      wave(sel, { x0, x1, y, amp = 60, len = 180, speed = 1.2, phase = 0, taper = 0.12 }) {
        const el = S.$(sel), num = v => (typeof v === 'object' ? v.v : v);
        return S.frame(t => {
          let d = '';
          for (let x = x0; x <= x1; x += 6) {
            const u = (x - x0) / (x1 - x0), k = taper ? clamp(Math.min(u, 1 - u) / taper) : 1;
            d += `${d ? 'L' : 'M'}${x} ${(y + num(amp) * k * Math.sin(2 * Math.PI * ((x - x0) / num(len) - t * speed) + num(phase))).toFixed(1)}`;
          }
          el.setAttribute('d', d);
        });
      },
      // reshape a path into another with the same commands
      morph(sel, from, to, at, dur = 0.8, ease = 'power3.inOut') {
        const number = /-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?/g, el = S.$(sel), a = from.match(number).map(Number), b = to.match(number).map(Number), box = { v: 0 };
        if (a.length !== b.length) throw Error('S.morph: both paths need the same commands in the same order');
        tl.to(box, { v: 1, duration: dur, ease }, at);
        return S.frame(() => { let i = -1; el.setAttribute('d', from.replace(number, () => (i++, ` ${+(a[i] + (b[i] - a[i]) * box.v).toFixed(2)}`))); });
      },
      // move handles: S.pose({flap: 0}, S.at('shut'), 0.2)
      pose(values, at = 0, dur = 0.5) {
        for (const [n, to] of Object.entries(values)) {
          if (!course[n]) note(`there is no handle called "${n}" in this shot; the handles here are: ${Object.keys(course).join(', ') || 'none'}`);
          else if (![to, at, dur].every(Number.isFinite)) note(`S.pose({${n}: ...}) needs a number from 0 to 1, a time and a duration`);
          else course[n] = [...course[n], { at, dur: Math.max(0.01, dur), to: clamp(to) }].sort((a, b) => a.at - b.at);
        }
        return S;
      },
      // the camera goes to a part until it fills that share of the picture's width
      look(sel, fill = 0.6, at = 0, dur = 1.2, ease = 'power3.inOut') { looks.push({ sel, els: S.$$(sel), fill, at, dur, ease }); return S; },
      // a hand comes in from outside, its tip is on the part at that second, follows it while it stays, and leaves the way it came
      touch(sel, target, at = 0, hold = 0.6) {
        const hand = S.$(sel), els = S.$$(target), [tx, ty, dx, dy] = FILM.tips[hand.dataset.cast] || [0, 0, 0, -1], wrap = nest(hand);
        return S.frame(t => {
          const m = between(hand, wrap), long = Math.hypot(m.a * dx + m.c * dy, m.b * dx + m.d * dy), ex = (m.a * dx + m.c * dy) / long, ey = (m.b * dx + m.d * dy) / long;
          const [x0, y0, x1, y1] = boxIn(els, wrap.parentNode), came = 1 - clamp((t - at + 0.5) / 0.5), went = clamp((t - at - hold) / 0.45), away = 1500 * (came * came * came + went * went * went);
          const x = (x0 + x1) / 2 + ex * (0.35 * (x1 - x0) + away), y = (y0 + y1) / 2 + ey * (0.35 * (y1 - y0) + away);
          wrap.setAttribute('transform', `translate(${x - (m.a * tx + m.c * ty + m.e)} ${y - (m.b * tx + m.d * ty + m.f)})`);
        });
      },
      // a word beside the part it names, joined to it by a line, equally large wherever the camera is
      label(sel, text, at = 0) {
        const els = S.$$(sel), g = make('g', { opacity: 0, filter: 'drop-shadow(0 0 5px #000)' }, root), line = make('path', { stroke: '#fff', 'stroke-width': 6, 'stroke-linecap': 'round' }, g), dot = make('circle', { r: 10, fill: '#fff' }, g);
        const word = make('text', { class: 'label', 'text-anchor': 'middle', stroke: 'var(--ink)', 'stroke-width': 16, 'stroke-linejoin': 'round', 'paint-order': 'stroke', style: 'fill:#fff' }, g);
        word.textContent = text;
        const half = word.getBBox().width / 2;
        // the word on one side of the part, and the line between the two points where they are nearest
        const spot = ([dx, dy]) => {
          const [x0, y0, x1, y1] = boxIn(els, root), x = clamp(dx ? (dx < 0 ? x0 - 110 - half : x1 + 110 + half) : (x0 + x1) / 2, 50 + half, W - 50 - half);
          const y = clamp(dy ? (dy < 0 ? y0 - 130 : y1 + 150) : (y0 + y1) / 2, 170, 1310), tx = clamp(x, x0 + 8, x1 - 8), ty = clamp(y, y0 + 8, y1 - 8);
          return { x, y, tx, ty, wx: clamp(tx, x - half - 16, x + half + 16), wy: clamp(ty, y - 46, y + 46), own: [x0, y0, x1, y1] };
        };
        const size = ([x0, y0, x1, y1]) => Math.max(x1 - x0, y1 - y0);
        labels.push({ at, els, half, spot, size, paint(t, side, full) {
          const { x, y, tx, ty, wx, wy, own } = spot(side);
          const seen = Math.min(own[2], W - own[0], own[3], 1350 - own[1]) / Math.max(1, size(own));  // below 0 once the part is out of the picture
          g.setAttribute('opacity', clamp((t - at) / 0.25) * clamp((size(own) / full - 0.55) / 0.2) * clamp(seen / 0.2 + 1));  // it goes when the camera leaves the part
          word.setAttribute('x', x);
          word.setAttribute('y', y + 23);
          line.setAttribute('d', `M${wx} ${wy}L${tx} ${ty}`);
          dot.setAttribute('cx', tx);
          dot.setAttribute('cy', ty);
        } });
        return S;
      },
      // put the point (x,y) of .world in the middle of the picture at zoom z
      cam(to, at = 0, dur = 1.2, ease = 'power3.inOut') { shots.push({ to, at, dur, ease: gsap.parseEase(ease) }); return S; },
      sfx: (name, at = 0, gain = 1) => (Number.isFinite(at) && sfx.push({ name, at: spec.start + at, gain: Number.isFinite(gain) ? gain : 1 }), S),
    };
    function nest(el) { // a wrapper, so drift and shake never fight the tweens on the element itself
      const g = make('g');
      el.parentNode.insertBefore(g, el);
      g.appendChild(el);
      return g;
    }
    const world = root.querySelector('.world'), far = root.querySelector('.far'), main = spec.main && root.querySelector(`[data-cast="${spec.main}"]`);
    const cam = { x: HERO.x, y: HERO.y, z: 1 }, looks = [], shots = [], labels = [];
    if (main) {
      const [left, top, right, bottom] = FILM.box[spec.main];  // as it was drawn, without the paths of steam and gas that reach beyond it
      if (!spec.full) cam.y = (top + bottom) / 2;
      if (spec.set) main.before(make('ellipse', { cx: (left + right) / 2, cy: bottom + 6, rx: (right - left) * 0.45, ry: 20, fill: '#000', opacity: 0.4, filter: 'url(#soft)' }));
    }
    try {
      new Function('S', 'gsap', spec.js)(S, gsap);
    } catch (e) {
      const line = /<anonymous>:(\d+)/.exec(e.stack || '');
      problems.push(`the script stopped: ${e.message}${line ? ` (script line ${line[1] - 2})` : ''}`);
    }
    const changing = Object.keys(planned).filter(n => course[n] && planned[n][0] !== planned[n][1]);  // in the order in which the plan lets them happen
    for (const n in course) {
      const [from, to] = planned[n] || [0, value(n, spec.dur)], moves = course[n];
      if (!moves.length && from !== to) {  // the story needs it, so it happens anyway, and the animator hears about it
        moves.push({ at: spec.dur * (0.3 + 0.45 * changing.indexOf(n) / changing.length), dur: 0.5, to });
        note(`${n} goes from ${from} to ${to} in this shot and you never move it: S.pose({${n}: ${to}}, S.at('word'), 0.4)`);
      } else if (value(n, spec.dur) !== to) {  // the next shot begins with it there, so here it ends there
        const last = moves.at(-1), dur = Math.min(last.dur, spec.dur * 0.6);
        Object.assign(last, { to, dur, at: clamp(last.at, 0, spec.dur - dur - 0.05) });
      }
    }
    // Effects follow their causes. The plan gives the order and the animator the moments: a cause that comes too late is brought forward, until most of it has happened when its effect begins.
    const chain = changing.map(n => course[n].at(-1));
    if (chain.length > 1) chain.reduceRight((effect, cause) => Object.assign(cause, { at: Math.min(cause.at, effect.at - 0.7 * cause.dur) }));
    if (chain[0]?.at < 0) {  // there is no room for that, so what leads to the last event happens faster
      const last = chain.at(-1), at = Math.max(last.at, 0.2 * (chain.length - 1)), k = at / (last.at - chain[0].at);
      chain.forEach(m => m !== last && Object.assign(m, { at: at - (last.at - m.at) * k, dur: Math.max(0.1, m.dur * k) }));
      last.at = at;
    }
    changing.forEach((n, i) => { course[n] = course[n].filter(m => m === chain[i] || m.at < chain[i].at); });
    const play = (t, as) => {
      const all = {};
      for (const n in planned) all[n] = planned[n][0];
      for (const n in course) all[n] = value(n, t);
      Object.assign(all, as);
      puppets.forEach(p => p.paint(n => [all[n], t, ran(n, t), all]));
    };
    if (puppets.length) painters.unshift(t => play(t));
    for (const { sel, els, fill, at, dur, ease } of looks) try {  // only now, because a part is framed where it will be when the camera arrives
      tl.time(at + dur, true);
      painters.forEach(p => p(at + dur));
      const [x0, y0, x1, y1] = sel.trim() !== `#${spec.main}` ? boxIn(els, world) : spec.full ? [0, 0, W, 2 * HERO.y] : FILM.box[spec.main];
      if (!(x1 - x0 > 1)) throw Error(`"${sel}" has no size, so the camera cannot frame it`);
      S.cam({ x: (x0 + x1) / 2, y: (y0 + y1) / 2, z: clamp(Math.min(fill * W / (x1 - x0), 1150 / (y1 - y0)), 0.6, 6) }, at, dur, ease);
    } catch (e) { problems.push(`S.look: ${e.message}`); }
    shots.sort((a, b) => a.at - b.at);  // each camera move blends from wherever the earlier ones have it, so overlaps never snap back
    tl.time(0, true);
    const camera = t => {
      const c = shots.reduce((c, m) => {
        const k = m.dur > 0 ? m.ease(clamp((t - m.at) / m.dur)) : +(t >= m.at);
        for (const key in m.to) c[key] += (m.to[key] - c[key]) * k;
        return c;
      }, { ...cam });
      if (!spec.full) return c;
      const [l, u, r, d] = FILM.box[spec.main], z = Math.max(c.z, W / (r - l), H / (d - u));  // a view from inside has no edge that anybody could see
      return { z, x: clamp(c.x, l + HERO.x / z, r - (W - HERO.x) / z), y: clamp(c.y, u + HERO.y / z, d - (H - HERO.y) / z) };
    };
    // What happens is seen, and large. If the camera is elsewhere or too far away when a handle moves, it goes there first and stays until that is done.
    const events = changing.flatMap((n, i) => {
      if (Math.abs(planned[n][1] - planned[n][0]) < 0.15) return [];  // a hint of a change is not an event
      const { at, dur } = chain[i], mid = Math.min(at + dur / 2, spec.dur), p = puppets.find(p => n in p.handles);
      play(mid);
      const parts = [...p.touched[n] || []].map(sel => [...p.el.querySelectorAll(sel)]);
      const [a, b] = planned[n].map(v => (play(mid, { [n]: v }), parts.map(els => boxIn(els, world))));
      const moved = parts.filter((_, k) => a[k].some((x, j) => Math.abs(x - b[k][j]) > 1));  // a disc that turns with the clock inside the same handle is not the event
      play(mid);
      const els = (moved.length ? moved : parts).flat(), [l, u, r, d] = main ? FILM.box[spec.main] : [-9999, -9999, 9999, 9999];
      if (!els.length) return [];
      const [x0, y0, x1, y1] = boxIn(els, world), box = [clamp(x0, l, r), clamp(y0, u, d), clamp(x1, l, r), clamp(y1, u, d)];  // nobody follows a lid out of the picture
      return box.every(Number.isFinite) && box[2] - box[0] > 4 && box[3] - box[1] > 4 ? [{ at, mid, end: at + dur, box }] : [];
    });
    const large = ({ mid, box: [l, u, r, d] }) => {
      const c = camera(mid), x = HERO.x + ((l + r) / 2 - c.x) * c.z, y = HERO.y + ((u + d) / 2 - c.y) * c.z;
      return x > 0 && x < W && y > 60 && y < 1400 && Math.max((r - l) / W, (d - u) / 1250) * c.z > 0.22;
    };
    for (let i = 0, j, done = 0; i < events.length; i = j) {
      for (j = i + 1; j < events.length && events[j].at - events[i].at < 1.1; j++);  // what happens in one breath is framed together
      const group = events.slice(i, j), first = group[0].at, at = Math.max(0, first - 0.8, Math.min(done, first)), end = Math.max(...group.map(e => e.end));
      done = Math.max(done, end);  // nobody leaves an event while it is still going on
      if (group.every(large)) continue;
      const [l, u, r, d] = [Math.min, Math.min, Math.max, Math.max].map((pick, k) => pick(...group.map(e => e.box[k])));
      shots.forEach(m => { if (m.at > at && m.at < end) m.at = end + 0.1; });
      S.cam({ x: (l + r) / 2, y: (u + d) / 2, z: clamp(Math.min(0.55 * W / (r - l), 0.7 * 1250 / (d - u)), 1, 3.2) }, at, first - at < 0.5 ? 0 : 0.7);  // a cut is calmer than a crash zoom
      shots.sort((a, b) => a.at - b.at);
    }
    painters.push(t => {
      const c = camera(t);
      world?.setAttribute('transform', `translate(${HERO.x - c.x * c.z} ${HERO.y - c.y * c.z}) scale(${c.z})`);
      const k = 1 + (c.z - 1) * 0.25;
      far?.setAttribute('transform', `translate(${HERO.x - (HERO.x + (c.x - HERO.x) * 0.25) * k} ${HERO.y - (HERO.y + (c.y - HERO.y) * 0.25) * k}) scale(${k})`);
    });
    for (const l of labels) {  // the side on which word and line cross the fewest other parts, decided once, when the word appears
      tl.time(Math.min(l.at + 0.4, spec.dur), true);
      painters.forEach(p => p(Math.min(l.at + 0.4, spec.dur)));
      const own = boxIn(l.els, root), cx = (own[0] + own[2]) / 2, cy = (own[1] + own[3]) / 2, hit = ([x0, y0, x1, y1], x, y) => x > x0 && x < x1 && y > y0 && y < y1;
      const others = [...root.querySelectorAll('[data-cast] [class]')].filter(e => !l.els.some(t => t.contains(e) || e.contains(t))).map(e => boxIn([e], root))
        .filter(b => b.every(Number.isFinite) && !hit(b, cx, cy) && (b[2] - b[0]) * (b[3] - b[1]) < 0.35 * W * 1350);
      const cost = side => {
        const { x, y, tx, ty, wx, wy } = l.spot(side), steps = Array.from({ length: 11 }, (_, k) => k / 10);
        const word = [-1, -0.5, 0, 0.5, 1].flatMap(a => [-40, 0, 40].map(b => [x + a * l.half, y + b])), line = steps.map(k => [wx + (tx - wx) * k, wy + (ty - wy) * k]);
        return [...word, ...line].filter(p => others.some(b => hit(b, ...p))).length + 3 * word.filter(p => hit(own, ...p)).length + (Math.hypot(tx - wx, ty - wy) < 30 ? 6 : 0);
      };
      l.full = l.size(own);
      l.side = [[0, -1], [-1, -1], [1, -1], [-1, 0], [1, 0], [0, 1], [-1, 1], [1, 1]].reduce((a, b) => (cost(b) < cost(a) ? b : a));
    }
    if (labels.length) painters.push(t => labels.forEach(l => l.paint(t, l.side, l.full)));
    tl.time(0, true);
    master.add(tl, spec.start);
    const shown = { warned: false };
    return { spec, root, notes, paint(t) {
      for (const p of painters) try { p(t); } catch (e) { if (!shown.warned) { shown.warned = true; problems.push(`S.frame failed at ${t.toFixed(2)}s: ${e.message}`); } }
      const enter = spec.enter || 'cut', k = clamp(t / 0.32), e = 1 - Math.pow(1 - k, 3);
      root.setAttribute('transform', enter === 'zoom' ? `translate(${HERO.x} ${HERO.y}) scale(${1.22 - 0.22 * e}) translate(${-HERO.x} ${-HERO.y})`
        : enter === 'rise' ? `translate(0 ${(1 - e) * 260})` : enter === 'slide' ? `translate(${(1 - e) * 420} 0)` : '');
    } };
  }

  const scenes = FILM.scenes.map(build);
  const total = Math.max(...FILM.scenes.map(s => s.start + s.dur));

  // slow dust in the air, so the background is never dead
  const dust = Array.from({ length: 26 }, (_, i) => make('circle', { r: 2 + rand(i) * 5, fill: 'var(--glow)', opacity: 0.1 + 0.22 * rand(i + 50) }, document.getElementById('dust')));
  const hills = [[1235, 34, 620, 0.30, 5], [1385, 30, 480, 0.45, -8], [1560, 24, 760, 0.75, 11]].map(([y, amp, len, opacity, drift], i) =>
    ({ y, amp, len, drift, i, el: make('path', { fill: 'var(--floor)', opacity }, document.getElementById('hills')) }));
  const paintHills = t => hills.forEach(h => {
    let d = `M-20 ${H + 20}`;
    for (let x = -20; x <= W + 20; x += 40) {
      const u = (x + t * h.drift) / h.len + h.i * 1.7;
      d += `L${x} ${(h.y + h.amp * (Math.sin(u * 2 * Math.PI) + 0.45 * Math.sin(u * 4.4 * Math.PI + h.i))).toFixed(1)}`;
    }
    h.el.setAttribute('d', d + `L${W + 20} ${H + 20}Z`);
  });
  document.getElementById('title').textContent = FILM.title || '';
  const caps = document.getElementById('captions');
  let cueShown = null;

  window.seek = t => {
    // the scene whose start was passed last, within half a frame: never none, never two
    const now = scenes.reduce((a, s) => (t >= s.spec.start - 1 / 60 ? s : a), scenes[0]);
    master.time(Math.max(t, now.spec.start), false);
    document.getElementById('hills').style.display = now.spec.set ? 'none' : '';  // a painted place has its own horizon
    for (const s of scenes) {
      const on = s === now;
      s.root.style.display = on ? '' : 'none';
      if (on) s.paint(Math.max(0, t - s.spec.start));
    }
    dust.forEach((c, i) => {
      c.setAttribute('cx', (rand(i + 9) * W + t * (6 + 14 * rand(i + 3))) % W);
      c.setAttribute('cy', (rand(i + 21) * H - t * (8 + 18 * rand(i + 7)) + 40 * H) % H);
    });
    paintHills(t);
    const cue = FILM.captions.find(c => t >= c.start && t < c.end) || null;
    if (cue !== cueShown) {
      caps.innerHTML = cue ? cue.words.map(w => `<span>${w.text.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</span>`).join(' ') : '';
      cueShown = cue;
    }
    if (cue) {
      [...caps.children].forEach((el, i) => el.classList.toggle('on', t >= cue.words[i].start - 0.02 && (i + 1 === cue.words.length || t < cue.words[i + 1].start - 0.02)));
      caps.style.transform = `translate(-50%, -50%) scale(${0.94 + 0.06 * clamp((t - cue.start) / 0.1)})`;
    }
    return problems.length;
  };
  window.total = total;

  window.boxes = () => Object.fromEntries([...film.querySelectorAll('[data-cast]')].map(el => {
    const b = el.getBBox();
    return [el.id.split('--').pop() || el.dataset.cast, [b.x, b.y, b.x + b.width, b.y + b.height].map(Math.round)];
  }));

  // every named part of the drawing on screen, in the drawing's own coordinates, and as "*" all that one sees of it, without hidden shapes and paths
  window.parts = () => {
    const el = scenes.find(s => s.root.style.display !== 'none')?.root.querySelector('[data-cast]'), named = {};
    if (!el) return {};
    el.querySelectorAll('[class]').forEach(p => (named[p.getAttribute('class').split(' ')[0]] ||= []).push(p));
    named['*'] = [...el.querySelectorAll('path,rect,circle,ellipse,line,polyline,polygon,text,use')].filter(e => {
      const s = getComputedStyle(e);
      return !e.closest('defs,clipPath,mask,pattern') && visible(e) && (s.fill !== 'none' && +s.fillOpacity > 0.05 || s.stroke !== 'none' && +s.strokeOpacity > 0.05);
    });
    return Object.fromEntries(Object.entries(named).map(([n, els]) => [n, boxIn(els, el).map(Math.round)]));
  };

  const visible = el => { for (let e = el; e && e !== svg; e = e.parentNode) if (+getComputedStyle(e).opacity < 0.15 || getComputedStyle(e).display === 'none' || getComputedStyle(e).visibility === 'hidden') return false; return true; };

  // What is measurably wrong with the picture right now. Eyes judge beauty; this catches slips.
  window.lint = () => {
    const now = scenes.find(s => s.root.style.display !== 'none'), root = now?.root;
    if (!root) return ['nothing is on screen'];
    const found = [...now.notes];
    const texts = [...root.querySelectorAll('text')].filter(t => t.textContent.trim() && visible(t)).map(el => ({ el, b: el.getBoundingClientRect(), s: el.textContent.trim().slice(0, 30) })).filter(t => t.b.width > 2);
    for (const { el, b, s } of texts) {
      const m = el.getScreenCTM(), size = parseFloat(getComputedStyle(el).fontSize) * Math.hypot(m.b, m.d);
      if (b.right < 0 || b.left > W || b.bottom < 0 || b.top > H) continue;
      if (size < 40) found.push(`text "${s}" is ${Math.round(size)}px, unreadable on a phone (min 40)`);
      if (b.left < 36 || b.right > W - 36) found.push(`text "${s}" runs off the side (x ${Math.round(b.left)} to ${Math.round(b.right)})`);
      if (b.bottom > 1360 && b.top < 1550) found.push(`text "${s}" sits in the caption zone (y ${Math.round(b.top)} to ${Math.round(b.bottom)})`);
    }
    texts.forEach((a, i) => texts.slice(i + 1).forEach(c => {
      const w = Math.min(a.b.right, c.b.right) - Math.max(a.b.left, c.b.left), h = Math.min(a.b.bottom, c.b.bottom) - Math.max(a.b.top, c.b.top);
      if (w > 8 && h > 10) found.push(`texts "${a.s}" and "${c.s}" overlap`);
    }));
    const hero = [...root.querySelectorAll('[data-hero]')].filter(visible).map(el => el.getBoundingClientRect());
    const share = b => Math.max(0, Math.min(b.right, W) - Math.max(b.left, 0)) * Math.max(0, Math.min(b.bottom, 1350) - Math.max(b.top, 0)) / (W * 1350);
    if (hero.length && !hero.some(b => share(b) >= 0.26)) found.push('the main object covers only ' + Math.round(100 * Math.max(...hero.map(share))) + '% of the picture: go closer with S.look');
    for (const b of hero) if (b.right < 120 || b.left > W - 120 || b.bottom < 120) found.push('the main object is almost off screen');
    return found;
  };
})();
