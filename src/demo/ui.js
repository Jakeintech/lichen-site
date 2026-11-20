// The site's playable rocks: the first three compounds. Adapted from the app repo's web twin
// (web/src/ui.js): the same board drawing and input, with the compound version's words and marks.
// Each rock is a compound, each colony gathers one element, and each grown cell carries the element's
// symbol. Nothing is stored and nothing is requested. build.py puts Engine (engine.js, verbatim),
// LICHEN_ROCKS, LICHEN_GEO (board geometry and timing from design/tokens.json) and LICHEN_AT_REST
// ahead of this file.
(() => {
  const root = document.getElementById('demo'); if (!root) return;
  const ROCKS = LICHEN_ROCKS, GEO = LICHEN_GEO, AT_REST = LICHEN_AT_REST;
  const TONES = ['sulphur', 'rust', 'sage', 'slate', 'rose', 'plum', 'sulphur', 'rust']; // colour tokens by colony order
  const $ = name => root.querySelector('[data-el="' + name + '"]');
  const canvas = $('board'), ctx = canvas.getContext('2d');
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const made = {}, clean = {};   // this visit only

  // ---- session state ----
  let index = 0, rock, level, owner, history, moves, undos, finder, birth, pressed = null, armed = false, hintK = null, hintUntil = 0, shake = null, winAt = 0, note = null;
  const element = k => rock.elements[k];

  function load(i) {
    index = i; rock = ROCKS[i]; level = rock.level; owner = Engine.board(level); history = []; moves = []; undos = 0; finder = Engine.solver(level);
    birth = new Array(owner.length).fill(-1e9); pressed = null; hintK = null; shake = null; winAt = 0; note = null;
    $('eyebrow').textContent = `${rock.formula} · ${i + 1} of ${ROCKS.length}`;   // a formula is shown as written, never uppercased
    $('name').textContent = rock.name;
    canvas.setAttribute('aria-label', `The rock for ${rock.name}, ${level.width} by ${level.height}. Use the colony buttons below it to grow each colony.`);
    buildLegend(); refresh(); resize(); render();
  }
  const status = () => Engine.status(level, owner);
  const sizes = () => Engine.sizes(level, owner);

  function tap(k) {
    const st = status(); if (st !== 'playing') return;
    if (Engine.remaining(level, owner, k) <= 0) { shakeIt(k); return; }
    const f = Engine.frontier(level, owner, k); if (!f.length) { shakeIt(k); return; }
    history.push(owner); moves.push(k); owner = Engine.grow(level, owner, k); note = null; hintK = null;
    const now = performance.now(), src = level.colonies[k].seeds[0], w = level.width;
    for (const i of f) { const d = Math.abs(i % w - src % w) + Math.abs(((i / w) | 0) - ((src / w) | 0)); birth[i] = now + (reduceMotion ? -1e6 : d * GEO.growStagger); }
    const after = status();
    if (after === 'solved') { winAt = reduceMotion ? 0 : now; made[level.id] = true; if (!undos) clean[level.id] = true; sound('win'); }
    else if (after !== 'playing') { if (after.overgrown !== undefined) shakeIt(after.overgrown); sound('bad'); }
    else sound('grow', f.length);
    animate(); refresh();
  }
  function undo() { if (!history.length) return; owner = history.pop(); moves.pop(); undos++; note = null; hintK = null; winAt = 0; sound('undo'); render(); refresh(); }
  function restart() { if (!history.length) return; owner = Engine.board(level); history = []; moves = []; undos = 0; note = null; hintK = null; winAt = 0; birth.fill(-1e9); render(); refresh(); }
  function hint() {
    if (status() === 'solved') return;
    if (!finder.canWin(owner)) {
      let n = 0; while (history.length && !finder.canWin(owner)) { owner = history.pop(); moves.pop(); n++; }
      undos += n; note = `Rewound ${n} tap${n === 1 ? '' : 's'} to the last board that can still be finished.`;
    } else { hintK = finder.winningMove(owner); hintUntil = performance.now() + GEO.hintPulse; note = `Try ${element(hintK)}.`; undos = Math.max(undos, 1); }
    animate(); refresh();
  }
  function shakeIt(k) { if (!reduceMotion) shake = { k, t: performance.now() }; sound('bad'); animate(); }

  // ---- status line, legend, controls, rock tiles ----
  function previewText(el, st, s) { // the count for the colony being held; false when none is held
    if (pressed === null || st !== 'playing') return false;
    const n = Engine.frontier(level, owner, pressed).length, r = level.colonies[pressed].target - s[pressed];
    if (r <= 0) el.textContent = `${element(pressed)} is finished.`;
    else if (!n) el.textContent = `${element(pressed)} has nowhere to grow.`;
    else if (n > r) { el.textContent = `${element(pressed)} would take ${n} but needs only ${r}.`; el.classList.add('over'); }
    else el.textContent = `${element(pressed)} takes ${n} of the ${r} it needs.`;
    return true;
  }
  function restText(el, st, s) { // what the line says when no colony is held
    if (st === 'solved') { el.textContent = `${rock.name} made in ${moves.length} taps${undos ? '' : ', no undos'}. ${rock.note}`; el.classList.add('win'); }
    else if (st === 'stuck') { const k = s.findIndex((v, i) => v < level.colonies[i].target); el.textContent = `${element(k)} is boxed in, ${level.colonies[k].target - s[k]} short. Undo to step back.`; el.classList.add('over'); }
    else if (st.overgrown !== undefined) { const k = st.overgrown; el.textContent = `${element(k)} overgrew by ${s[k] - level.colonies[k].target}. Undo to step back.`; el.classList.add('over'); }
    else el.textContent = note || rock.lines[moves.length] || AT_REST;   // the rock's opening lines, by taps so far
  }
  function refreshStatusOnly() { // the text alone, while a colony is held or hovered
    const el = $('status'), st = status(), s = sizes(); el.className = 'status';
    if (!previewText(el, st, s)) restText(el, st, s);
  }
  function buildLegend() { // one button per colony; kept in place between taps so keyboard focus stays put
    const legend = $('legend'); legend.innerHTML = '';
    level.colonies.forEach((c, k) => {
      const b = document.createElement('button'); b.type = 'button'; b.dataset.colony = k;
      const sym = rock.symbols[k];
      b.innerHTML = `<i style="background:var(--${TONES[k]});color:var(--${TONES[k]}-deep)"${sym.length > 1 ? ' class="wide"' : ''}>${sym}</i>${element(k)} <b></b>`;
      b.onclick = () => tap(k);
      b.onpointerenter = b.onfocus = () => { pressed = k; armed = true; refreshStatusOnly(); render(); };
      b.onpointerleave = b.onblur = () => { pressed = null; refreshStatusOnly(); render(); };
      legend.appendChild(b);
    });
  }
  function buildTiles() {
    const tiles = $('tiles'); tiles.innerHTML = '';
    ROCKS.forEach((e, i) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = i + 1; b.onclick = () => load(i); tiles.appendChild(b); });
  }
  function refresh() {
    const st = status(), s = sizes(), el = $('status'); el.className = 'status';
    if (!(armed && previewText(el, st, s))) restText(el, st, s);
    $('undo').disabled = !history.length; $('restart').disabled = !history.length; $('hint').hidden = st === 'solved';
    $('next').hidden = !(st === 'solved' && index + 1 < ROCKS.length);
    [...$('legend').children].forEach((b, k) => { const c = level.colonies[k], r = c.target - s[k];
      b.className = 'chip' + (r === 0 ? ' done' : r < 0 ? ' over' : '');
      b.setAttribute('aria-label', `${element(k)}: ${r > 0 ? `${s[k]} of ${c.target} cells filled` : r === 0 ? 'finished' : 'overgrown by ' + -r}. Grow one ring.`);
      b.lastElementChild.textContent = r > 0 ? `${s[k]}/${c.target}` : r === 0 ? '✓' : '+' + -r; });   // cells filled of cells needed
    [...$('tiles').children].forEach((b, i) => { const id = ROCKS[i].level.id;
      b.className = 'tile' + (made[id] ? ' solved' : '') + (clean[id] ? ' clean' : '') + (i === index ? ' current' : '');
      b.setAttribute('aria-label', `Rock ${i + 1}, ${ROCKS[i].name}${made[id] ? ', made' : ''}`);
      if (i === index) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current'); });
  }

  // ---- drawing ----
  let cell = 60, dpr = 1, css = {};
  function tokens() { const g = getComputedStyle(document.documentElement); const t = n => g.getPropertyValue('--' + n).trim();
    css = { onDeep: t('on-deep'), r100: t('rock-100'), r200: t('rock-200'), r300: t('rock-300'), ink: t('ink'), over: t('signal-over'), font: t('font-display') };
    TONES.slice(0, 6).forEach(s => { css[s] = t(s); css[s + 'd'] = t(s + '-deep'); }); }
  function resize() {
    const stage = $('stage'), aw = stage.clientWidth, edge = 2 * GEO.slabPad;
    const fit = l => Math.max(1, Math.floor(Math.min((aw - edge) / l.width, GEO.cellMax)));
    cell = fit(level);
    stage.style.minHeight = Math.max(...ROCKS.map(e => fit(e.level) * e.level.height)) + edge + 'px'; // the page never jumps between rocks
    const w = cell * level.width + edge, h = cell * level.height + edge; dpr = window.devicePixelRatio || 1;
    canvas.style.width = w + 'px'; canvas.style.height = h + 'px'; canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
  }
  const ease = t => { t = Math.max(0, Math.min(1, t)); const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); };
  function rr(x, y, w, h, r) { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); ctx.fill(); }
  function render(now = performance.now()) {
    tokens(); const W = level.width, H = level.height, pad = cell * GEO.inset, rad = cell * GEO.radius, off = GEO.slabPad, s = sizes(), st = status();
    const pop = GEO.growPop;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    const X = i => off + (i % W) * cell, Y = i => off + ((i / W) | 0) * cell;
    const prog = i => ease((now - birth[i]) / pop);
    let busy = false;
    // rock and bare patches
    for (let i = 0; i < owner.length; i++) {
      if (owner[i] === Engine.WALL) { ctx.fillStyle = css.r300; rr(X(i) + pad, Y(i) + pad, cell - 2 * pad, cell - 2 * pad, rad);
        ctx.fillStyle = css.r100; ctx.globalAlpha = .28; for (const [a, b] of [[.3, .34], [.62, .28], [.44, .62], [.7, .66]]) { ctx.beginPath(); ctx.arc(X(i) + cell * a, Y(i) + cell * b, cell * .045, 0, 7); ctx.fill(); } ctx.globalAlpha = 1; }
      else { ctx.fillStyle = css.r200; rr(X(i) + pad, Y(i) + pad, cell - 2 * pad, cell - 2 * pad, rad); }
    }
    // colony bodies: bridges first, then cells
    for (let i = 0; i < owner.length; i++) { const k = owner[i]; if (k < 0) continue; if (now < birth[i] + pop) { busy = true; continue; }
      ctx.fillStyle = css[TONES[k]]; const x = i % W, y = (i / W) | 0;
      if (x + 1 < W && owner[i + 1] === k && now >= birth[i + 1] + pop) ctx.fillRect(X(i) + cell - pad - rad, Y(i) + pad, 2 * (pad + rad), cell - 2 * pad);
      if (y + 1 < H && owner[i + W] === k && now >= birth[i + W] + pop) ctx.fillRect(X(i) + pad, Y(i) + cell - pad - rad, cell - 2 * pad, 2 * (pad + rad));
      if (x + 1 < W && y + 1 < H) { const a = owner[i + 1], b = owner[i + W], c = owner[i + W + 1];
        if (a === k && b === k && c === k) ctx.fillRect(X(i) + cell - pad - rad, Y(i) + cell - pad - rad, 2 * (pad + rad), 2 * (pad + rad));
        else if (c === k && level.colonies[k].reach === 'corner') { ctx.beginPath(); ctx.arc(X(i) + cell, Y(i) + cell, cell * .17, 0, 7); ctx.fill(); } }
      if (x > 0 && y + 1 < H && owner[i + W - 1] === k && level.colonies[k].reach === 'corner' && !(owner[i - 1] === k && owner[i + W] === k)) { ctx.beginPath(); ctx.arc(X(i), Y(i) + cell, cell * .17, 0, 7); ctx.fill(); }
    }
    for (let i = 0; i < owner.length; i++) { const k = owner[i]; if (k < 0) continue; const p = prog(i); if (p <= 0) { busy = true; continue; }
      let dx = 0; if (shake && shake.k === k) { const t = (now - shake.t) / GEO.refuseShake; if (t < 1) { dx = Math.sin(t * Math.PI * 6) * cell * .05 * (1 - t); busy = true; } else shake = null; }
      let lift = 0; if (winAt) { const t = (now - winAt - (X(i) + Y(i)) * 1.1) / GEO.winWave; if (t > 0 && t < 1) { lift = Math.sin(t * Math.PI) * cell * .07; } if (now - winAt < 1500) busy = true; }
      const size = (cell - 2 * pad) * p, cx = X(i) + cell / 2 + dx, cy = Y(i) + cell / 2 - lift;
      ctx.fillStyle = css[TONES[k]]; rr(cx - size / 2, cy - size / 2, size, size, rad * p);
      if (!level.colonies[k].seeds.includes(i)) { // the element's symbol on every grown cell, in the colony's deep tone
        const sym = rock.symbols[k]; ctx.fillStyle = css[TONES[k] + 'd'];
        ctx.font = `700 ${Math.max(1, Math.round(cell * (sym.length > 1 ? GEO.symbolWide : GEO.symbol) * p))}px ${css.font}`; ctx.fillText(sym, cx, cy + cell * .015); }
    }
    // next-ring preview
    const showK = pressed !== null && armed ? pressed : (hintK !== null && now < hintUntil ? hintK : null);
    if (showK !== null && st === 'playing' && s[showK] < level.colonies[showK].target) {
      const f = Engine.frontier(level, owner, showK), over = f.length > level.colonies[showK].target - s[showK];
      const hinting = hintK === showK && pressed === null;
      const pulse = hinting && !reduceMotion ? .55 + .45 * Math.sin(now / 160) : 1; if (hinting) busy = true;
      for (const i of f) { ctx.globalAlpha = .34 * pulse; ctx.fillStyle = over ? css.over : css[TONES[showK]]; rr(X(i) + pad, Y(i) + pad, cell - 2 * pad, cell - 2 * pad, rad);
        ctx.globalAlpha = pulse; ctx.strokeStyle = over ? css.over : css[TONES[showK] + 'd']; ctx.lineWidth = 2.5; ctx.setLineDash([cell * .11, cell * .09]);
        ctx.beginPath(); ctx.roundRect(X(i) + pad + 2, Y(i) + pad + 2, cell - 2 * pad - 4, cell - 2 * pad - 4, rad - 2); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1; }
    } else if (hintK !== null && now >= hintUntil) hintK = null;
    // seed badges: cells still to fill
    level.colonies.forEach((c, k) => { const r = c.target - s[k];
      for (const i of c.seeds) { let dx = 0; if (shake && shake.k === k) { const t = (now - shake.t) / GEO.refuseShake; if (t < 1) dx = Math.sin(t * Math.PI * 6) * cell * .05 * (1 - t); }
        const cx = X(i) + cell / 2 + dx, cy = Y(i) + cell / 2, R = cell * GEO.badge;
        ctx.fillStyle = r < 0 ? css.over : r === 0 ? css[TONES[k] + 'd'] : css.ink;
        if (c.reach === 'corner') { ctx.save(); ctx.translate(cx, cy); ctx.rotate(Math.PI / 4); rr(-R * .86, -R * .86, R * 1.72, R * 1.72, R * .28); ctx.restore(); }
        else { ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.fill(); }
        ctx.fillStyle = css.r100;
        if (r === 0) { ctx.strokeStyle = css.onDeep; ctx.lineWidth = cell * .055; ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.beginPath(); ctx.moveTo(cx - R * .42, cy + R * .02); ctx.lineTo(cx - R * .1, cy + R * .34); ctx.lineTo(cx + R * .46, cy - R * .3); ctx.stroke(); }
        else { const label = r < 0 ? '+' + -r : String(r); ctx.font = `700 ${Math.round(cell * (label.length > 1 ? .3 : .36))}px ${css.font}`; ctx.fillText(label, cx, cy + cell * .015); } } });
    return busy;
  }
  let raf = 0;
  function animate() { cancelAnimationFrame(raf); const step = t => { if (render(t)) raf = requestAnimationFrame(step); }; raf = requestAnimationFrame(step); }

  // ---- pointer: press shows the ring, release grows, slide off cancels ----
  function colonyAt(ev) { const b = canvas.getBoundingClientRect(), x = Math.floor((ev.clientX - b.left - GEO.slabPad) / cell), y = Math.floor((ev.clientY - b.top - GEO.slabPad) / cell);
    if (x < 0 || y < 0 || x >= level.width || y >= level.height) return null; const o = owner[y * level.width + x]; return o >= 0 ? o : null; }
  canvas.addEventListener('pointerdown', ev => { const k = colonyAt(ev); if (k === null) return; try { canvas.setPointerCapture(ev.pointerId); } catch (e) {} pressed = k; armed = true; refreshStatusOnly(); render(); });
  canvas.addEventListener('pointermove', ev => { if (pressed === null || !ev.buttons && ev.pointerType === 'mouse') return; const was = armed; armed = colonyAt(ev) === pressed; if (was !== armed) { if (!armed) { $('status').className = 'status'; $('status').textContent = 'Released off the colony: nothing grows.'; } else refreshStatusOnly(); render(); } });
  const up = ev => { if (pressed === null) return; const k = pressed, go = armed; pressed = null; armed = false; if (go && ev.type === 'pointerup') tap(k); else { render(); refresh(); } };
  canvas.addEventListener('pointerup', up); canvas.addEventListener('pointercancel', up);

  // ---- sound: short procedural plucks, off until the visitor turns it on ----
  let audio = null, soundOn = false;
  function sound(kind, n = 1) { if (!soundOn) return; try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { return; }
    const t0 = audio.currentTime, scale = [261.6, 293.7, 329.6, 392, 440, 523.3, 587.3, 659.3, 784];
    const notes = kind === 'grow' ? [scale[Math.min(n, 8)]] : kind === 'win' ? [392, 523.3, 659.3, 784] : kind === 'undo' ? [220] : [130.8];
    notes.forEach((f, i) => { const o = audio.createOscillator(), g = audio.createGain(); o.type = kind === 'bad' ? 'sawtooth' : 'triangle'; o.frequency.value = f;
      const t = t0 + i * .09; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(kind === 'bad' ? .05 : .12, t + .012); g.gain.exponentialRampToValueAtTime(.0001, t + .32);
      o.connect(g).connect(audio.destination); o.start(t); o.stop(t + .34); }); }

  $('undo').onclick = undo; $('restart').onclick = restart; $('hint').onclick = hint;
  $('next').onclick = () => load(index + 1);
  $('sound').onclick = () => { soundOn = !soundOn; $('sound').textContent = soundOn ? 'Sound on' : 'Sound off'; $('sound').setAttribute('aria-pressed', soundOn); };
  addEventListener('resize', () => { resize(); render(); });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => render());
  if (document.fonts) { document.fonts.load('700 20px "Bricolage Grotesque"').then(() => render(), () => {}); document.fonts.ready.then(() => render()); }

  buildTiles(); load(0);
  // Read-only hooks for the site's own checks (tools/shots.js). They do not play the rock.
  window.lichenDemo = { state: () => ({ id: level.id, index, status: status(), moves: moves.slice(), undos, cell }),
    settle: () => { birth.fill(-1e9); winAt = 0; shake = null; hintUntil = 0; render(); } };
})();
