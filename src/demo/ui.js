// The site's playable boards: the first lessons of the app's field guide. The rules come from
// engine.js, which is the twin of the Swift package and is checked against it by tools/test-parity.js.
// This file is only the board, the input and the words.
//
// Three ways in, all three doing the same thing:
//   drag from one atom toward the next, and drag again over the same pair for a double then a triple;
//   press the line between two atoms;
//   or move to an atom with the keyboard, where it reads out what it is, what it still needs and what
//   it is bonded to, and carries one action per neighbour.
// Nothing depends on colour: every atom carries its symbol and the bonds it still needs, and every
// refusal is said in words.
//
// Nothing is stored and nothing is requested. build.py puts Bonds (engine.js, verbatim), LICHEN_BOARDS,
// LICHEN_GEO and LICHEN_BOND ahead of this file.
(() => {
  const root = document.getElementById('demo');
  if (!root) return;
  const BOARDS = LICHEN_BOARDS, GEO = LICHEN_GEO, M = LICHEN_BOND;
  const $ = name => root.querySelector('[data-el="' + name + '"]');
  const canvas = $('canvas'), ctx = canvas.getContext('2d');
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const made = {}, clean = {};        // this visit only
  const TALLEST = 340;                // the most board height the page gives up, in CSS pixels

  // ---- words, mirrored from the app's Narration ------------------------------------------------
  const SEALED = 'These atoms are full but cut off. Every atom must join one molecule.';
  const DRAG_HELP = 'Drag between atoms to bond them.';
  const bondsPlural = n => n + (n === 1 ? ' bond' : ' bonds');
  const ORDER = { b1: 'Single bond.', b2: 'Double bond.', b3: 'Triple bond.' };

  function refusal(code) {
    if (code[0] === 'f') return { text: board.names[Number(code.slice(1))] + ' already has all its bonds.', tone: 'over' };
    if (code[0] === 'x') return { text: "Bonds can't cross. Another bond is in the way.", tone: 'over' };
    if (code === 'g') return { text: 'This bond came with the puzzle.', tone: '' };
    return { text: '', tone: '' };
  }
  function preview(code) {
    if (ORDER[code]) return { text: ORDER[code], tone: '' };
    if (code === 'c') return { text: 'Let go to remove this bond.', tone: '' };
    return refusal(code);
  }
  function hintLine(found) {
    if (found.kind === 'remove') return "This bond isn't in the molecule. Take it off.";
    if (found.kind === 'none') return 'Nothing left to work out.';
    const name = found.atom === null ? 'This atom' : board.names[found.atom];
    const need = found.atom === null ? 0 : play.remaining(found.atom);
    if (found.technique === 'fill') return name + ' needs ' + need + ', and that is all the room it has.';
    if (found.technique === 'atLeast') return name + ' needs ' + need + ". Its other neighbours can't hold them all, so this bond must exist.";
    if (found.technique === 'connect') return 'This is the only way to keep every atom in one molecule.';
    return "Leave this bond out and the board can't be finished.";
  }
  // The lesson line for the step this board is on, and the pair it points at.
  function lesson() {
    for (const step of board.lesson) {
      // A step with no pair is a line about the whole board. The export leaves those two fields out
      // rather than writing null, so this has to catch both.
      if (step.a == null || step.b == null) return play.moves.length ? null : { text: step.text, link: null };
      const link = play.graph.links.findIndex(l => l.a === Math.min(step.a, step.b) && l.b === Math.max(step.a, step.b));
      if (link < 0) continue;
      if (play.counts[link] < step.count) return { text: step.text, link };
    }
    return null;
  }

  // ---- colour, one per element, the same as in the app -----------------------------------------
  const FILL = { H: 'rock-200', C: 'sage', O: 'rust', N: 'slate', S: 'sulphur' };
  const DEEP = { H: 'ink-muted', C: 'sage-deep', O: 'rust-deep', N: 'slate-deep', S: 'sulphur-deep' };
  const fillOf = s => FILL[s] || 'plum';
  const deepOf = s => DEEP[s] || 'plum-deep';
  const inkOf = s => (s === 'H' ? 'ink' : 'on-species');

  // ---- session state ---------------------------------------------------------------------------
  let index = 0, board, play, held = null, selected = null, previewLink = null, note = null;
  let hintLink = null, hintRemoves = false, hintUntil = 0, bornLink = null, shake = null, winAt = 0;

  function load(i) {
    index = i;
    board = BOARDS[i];
    play = new Bonds.Session(board.level);
    held = selected = previewLink = note = hintLink = bornLink = shake = null;
    hintUntil = 0; winAt = 0;
    $('eyebrow').textContent = board.eyebrow + ' · ' + (i + 1) + ' of ' + BOARDS.length;
    $('name').textContent = board.title;
    $('atoms').setAttribute('aria-label', board.level.atoms.length + ' atoms. Each one opens its own bonds.');
    buildAtoms();
    resize();
    refresh();
    render();
  }

  function act(link) {
    const outcome = play.tap(link);
    if (outcome === 'd') return outcome;        // the board is finished; nothing to say
    if (outcome[0] === 'b' || outcome === 'c') {
      note = null;
      hintLink = null;
      bornLink = outcome[0] === 'b' ? { link, at: performance.now() } : null;
      if (play.status === 'solved') {
        winAt = reduceMotion ? 0 : performance.now();
        made[board.level.id] = true;
        if (!play.undoCount) clean[board.level.id] = true;
        sound('win');
      } else sound(outcome === 'c' ? 'undo' : 'bond');
    } else {
      const l = play.graph.links[link];
      const atom = outcome[0] === 'f' ? Number(outcome.slice(1)) : l.a;
      shakeAtom(atom);
      note = refusal(outcome);
    }
    animate();
    refresh();
    return outcome;
  }
  function shakeAtom(atom) {
    if (!reduceMotion) shake = { atom, at: performance.now() };
    sound('bad');
  }
  function undo() {
    if (!play.canUndo) return;
    play.undo();
    note = null; hintLink = null; winAt = 0; bornLink = null;
    sound('undo'); refresh(); render();
  }
  function restart() {
    if (!play.canUndo) return;
    play.restart();
    note = null; hintLink = null; winAt = 0; bornLink = null;
    refresh(); render();
  }
  function hint() {
    if (play.status === 'solved') return;
    const found = Bonds.hint(play.graph, play.counts);
    play.noteHint();
    note = { text: hintLine(found), tone: 'guide' };
    if (found.kind !== 'none') {
      hintLink = found.link;
      hintRemoves = found.kind === 'remove';
      hintUntil = performance.now() + GEO.hintPulse;
    }
    animate();
    refresh();
  }

  // ---- the status line -------------------------------------------------------------------------
  function statusNow() {
    if (play.status === 'solved') return { text: board.molecule.note, tone: 'win' };
    if (previewLink !== null) return preview(play.result(previewLink));
    if (note) return note;
    if (selected !== null) return { text: board.names[selected] + ' chosen. Press a neighbour to bond them.', tone: 'guide' };
    if (play.status === 'sealed') return { text: SEALED, tone: 'over' };
    const step = lesson();
    if (step) return { text: step.text, tone: 'guide' };
    if (!play.moves.length) return { text: DRAG_HELP, tone: '' };
    return { text: bondsPlural(play.bondsLeft) + ' to go.', tone: '' };
  }

  // ---- the atom layer: one focusable element per atom, with one action per neighbour ------------
  function atomReadout(i) {
    const atom = board.level.atoms[i], need = play.remaining(i);
    const x = Bonds.x(board.level, i) + 1, y = Bonds.y(board.level, i) + 1;
    const state = need === 0 ? 'full' : 'needs ' + bondsPlural(need);
    const bonded = play.graph.linksOfAtom[i].filter(l => play.counts[l] > 0).map(l => {
      const link = play.graph.links[l];
      return play.counts[l] + ' to ' + board.names[link.a === i ? link.b : link.a];
    });
    return board.names[i] + ', row ' + y + ', column ' + x + ', ' + state +
           (bonded.length ? '. Bonded: ' + bonded.join(', ') + '.' : '.');
  }
  function bondAction(l, from) {
    const link = play.graph.links[l], other = link.a === from ? link.b : link.a;
    const dx = Bonds.x(board.level, other) - Bonds.x(board.level, from);
    const dy = Bonds.y(board.level, other) - Bonds.y(board.level, from);
    const way = dx > 0 ? 'right' : dx < 0 ? 'left' : dy > 0 ? 'below' : 'above';
    const name = board.names[other], code = play.result(l);
    if (code[0] === 'b') return 'Bond to ' + name + ' ' + way + ', making ' + code.slice(1);
    if (code === 'c') return 'Remove bond to ' + name + ' ' + way;
    return name + ' ' + way + ', not available';
  }

  function buildAtoms() {
    const layer = $('atoms');
    layer.innerHTML = '';
    board.level.atoms.forEach((atom, i) => {
      const slot = document.createElement('div');
      slot.className = 'atom-slot';
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'atom';
      button.dataset.atom = i;
      const menu = document.createElement('div');
      menu.className = 'atom-menu';
      menu.hidden = true;
      menu.setAttribute('role', 'group');
      play.graph.linksOfAtom[i].forEach(l => {
        const action = document.createElement('button');
        action.type = 'button';
        action.className = 'quiet';
        action.dataset.link = l;
        action.onclick = () => {
          act(l);
          labelAtoms();
          // Stay on the action so it can be pressed again for a double, unless it is now refused.
          (action.disabled ? button : action).focus();
        };
        menu.appendChild(action);
      });
      button.onclick = () => (menu.hidden ? openMenu(i) : closeMenus());
      button.onfocus = () => { held = i; refresh(); render(); };
      slot.onfocusout = event => {
        if (!slot.contains(event.relatedTarget)) { menu.hidden = true; if (held === i) { held = null; refresh(); render(); } }
      };
      slot.onkeydown = event => { if (event.key === 'Escape') { menu.hidden = true; button.focus(); } };
      slot.appendChild(button);
      slot.appendChild(menu);
      layer.appendChild(slot);
    });
    labelAtoms();
  }
  function openMenu(i) {
    closeMenus();
    const slot = $('atoms').children[i];
    slot.querySelector('.atom-menu').hidden = false;
    labelAtoms();
  }
  function closeMenus() {
    [...$('atoms').children].forEach(slot => { slot.querySelector('.atom-menu').hidden = true; });
  }
  // Every label is rewritten after every move, so what is read out is always the board as it is now.
  function labelAtoms() {
    [...$('atoms').children].forEach((slot, i) => {
      const button = slot.querySelector('.atom'), menu = slot.querySelector('.atom-menu');
      button.setAttribute('aria-label', atomReadout(i) + ' Opens its bonds.');
      button.setAttribute('aria-expanded', String(!menu.hidden));
      menu.setAttribute('aria-label', 'Bonds for ' + board.names[i]);
      // An action that is refused stays pressable, as it does in the app: pressing it is how you hear
      // why. Only a finished board has nothing left to do.
      [...menu.children].forEach(action => {
        const l = Number(action.dataset.link);
        action.textContent = bondAction(l, i);
        action.disabled = play.status === 'solved';
      });
    });
  }

  function buildTiles() {
    const tiles = $('tiles');
    tiles.innerHTML = '';
    BOARDS.forEach((e, i) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = i + 1;
      b.onclick = () => load(i);
      tiles.appendChild(b);
    });
  }

  function refresh() {
    const line = statusNow(), el = $('status');
    el.className = 'status' + (line.tone ? ' ' + line.tone : '');
    el.textContent = line.text;
    $('undo').disabled = !play.canUndo;
    $('restart').disabled = !play.canUndo;
    $('hint').hidden = play.status === 'solved';
    $('next').hidden = !(play.status === 'solved' && index + 1 < BOARDS.length);
    $('left').textContent = play.status === 'solved'
      ? board.molecule.name + ', ' + board.molecule.formula
      : board.level.atoms.length + ' atoms · ' + bondsPlural(play.bondsLeft) + ' to go';
    labelAtoms();
    [...$('tiles').children].forEach((b, i) => {
      const id = BOARDS[i].level.id;
      b.className = 'tile' + (made[id] ? ' solved' : '') + (clean[id] ? ' clean' : '') + (i === index ? ' current' : '');
      b.setAttribute('aria-label', 'Board ' + (i + 1) + (made[id] ? ', made' : ''));
      if (i === index) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current');
    });
  }

  // ---- drawing, the same as the app's board renderer -------------------------------------------
  let cell = 72, dpr = 1, css = {};
  function readTokens() {
    const style = getComputedStyle(document.documentElement);
    css = {};
    for (const name of ['rock-100', 'rock-200', 'ink', 'ink-muted', 'moss', 'signal-over', 'on-species',
                        'sage', 'sage-deep', 'rust', 'rust-deep', 'slate', 'slate-deep',
                        'sulphur', 'sulphur-deep', 'plum', 'plum-deep']) {
      css[name] = style.getPropertyValue('--' + name).trim();
    }
    css.font = style.getPropertyValue('--font-display').trim();
  }
  const centreX = i => GEO.slabPad + (Bonds.x(board.level, i) + 0.5) * cell;
  const centreY = i => GEO.slabPad + (Bonds.y(board.level, i) + 0.5) * cell;
  const radius = () => Math.min(M.radiusMax, cell * M.radius);

  function resize() {
    const stage = $('stage'), edge = 2 * GEO.slabPad;
    // A stage with no width yet (the pane is still opening, or the section is off-screen) would give a
    // cell of one pixel, so fall back to a sensible column until a resize gives the real one.
    const room = stage.clientWidth > edge ? stage.clientWidth : 360;
    // Boards here are between one and three rows deep. Fitting the cell to a height as well as a width
    // keeps the tall ones from towering over the short ones, so the stage reserves less empty space.
    const fit = level => Math.max(GEO.cellMin, Math.min(GEO.cellMax, Math.floor((room - edge) / level.width),
                                                        Math.floor((TALLEST - edge) / level.height)));
    cell = fit(board.level);
    stage.style.minHeight = Math.max(...BOARDS.map(e => fit(e.level) * e.level.height)) + edge + 'px';
    const w = cell * board.level.width + edge, h = cell * board.level.height + edge;
    dpr = window.devicePixelRatio || 1;
    const holder = $('board');
    holder.style.width = w + 'px';
    holder.style.height = h + 'px';
    canvas.style.width = w + 'px';
    canvas.style.height = h + 'px';
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    [...$('atoms').children].forEach((slot, i) => {
      slot.style.left = centreX(i) + 'px';
      slot.style.top = centreY(i) + 'px';
      const size = Math.max(cell * 0.9, 44);
      slot.style.setProperty('--atom', size + 'px');
    });
  }

  function line(a, b, colour, width, dash, share) {
    ctx.strokeStyle = colour;
    ctx.lineWidth = width;
    ctx.lineCap = 'round';
    ctx.setLineDash(dash || []);
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(a.x + (b.x - a.x) * (share === undefined ? 1 : share), a.y + (b.y - a.y) * (share === undefined ? 1 : share));
    ctx.stroke();
    ctx.setLineDash([]);
  }
  // A single, double or triple bond: parallel lines either side of the line between the two atoms.
  function strokeBond(l, count, newest, colour) {
    const link = play.graph.links[l], r = radius(), gap = r * M.bondGap;
    const nx = link.horizontal ? 0 : 1, ny = link.horizontal ? 1 : 0;
    const width = Math.max(M.bondWidth, cell * M.bondWidthShare);
    for (let i = 0; i < count; i++) {
      const off = (i - (count - 1) / 2) * gap;
      line({ x: centreX(link.a) + nx * off, y: centreY(link.a) + ny * off },
           { x: centreX(link.b) + nx * off, y: centreY(link.b) + ny * off },
           colour, width, [], i === count - 1 ? newest : 1);
    }
  }

  function render(now) {
    now = now === undefined ? performance.now() : now;
    readTokens();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    let busy = false;

    // Where a bond could still go. These thin out as the board is worked out.
    play.graph.links.forEach((link, l) => {
      if (play.counts[l] !== 0 || !play.canBond(l)) return;
      ctx.globalAlpha = M.openPairOpacity;
      line({ x: centreX(link.a), y: centreY(link.a) }, { x: centreX(link.b), y: centreY(link.b) },
           css['ink-muted'], M.openPairWidth, [0.5, M.openPairGap]);
      ctx.globalAlpha = 1;
    });

    // Bonds. A bond the board came with is drawn in moss, so it reads as fixed.
    play.graph.links.forEach((link, l) => {
      if (play.counts[l] <= 0) return;
      let share = 1;
      if (bornLink && bornLink.link === l && !reduceMotion) {
        share = Math.min(1, Math.max(0, (now - bornLink.at) / GEO.growPop));
        if (share < 1) busy = true;
      }
      strokeBond(l, play.counts[l], share, play.graph.start[l] > 0 ? css.moss : css.ink);
    });

    // A finger on a pair, or the keyboard on one: what letting go would do.
    if (previewLink !== null) {
      const code = play.result(previewLink), link = play.graph.links[previewLink];
      if (code[0] === 'b') strokeBond(previewLink, Number(code.slice(1)), 1, css.moss);
      else if (code === 'c') strokeBond(previewLink, play.counts[previewLink], 1, css['signal-over']);
      else line({ x: centreX(link.a), y: centreY(link.a) }, { x: centreX(link.b), y: centreY(link.b) },
                css['signal-over'], M.bondWidth, [4, 6]);
    }

    // A hint pulses on the pair it means.
    if (hintLink !== null && now < hintUntil) {
      const link = play.graph.links[hintLink];
      const wave = reduceMotion ? 1 : 0.55 + 0.45 * Math.sin(now / 1000 * M.pulseRate);
      ctx.globalAlpha = wave;
      line({ x: centreX(link.a), y: centreY(link.a) }, { x: centreX(link.b), y: centreY(link.b) },
           hintRemoves ? css['signal-over'] : css.moss, M.bondWidth * 2.4);
      ctx.globalAlpha = 1;
      if (!reduceMotion) busy = true;
    } else if (hintLink !== null && now >= hintUntil) hintLink = null;

    // The lesson points at the pair it is asking for.
    const step = previewLink === null && play.status !== 'solved' ? lesson() : null;
    if (step && step.link !== null && step.link !== undefined) {
      const link = play.graph.links[step.link];
      ctx.globalAlpha = 0.45;
      line({ x: centreX(link.a), y: centreY(link.a) }, { x: centreX(link.b), y: centreY(link.b) }, css.moss, M.bondWidth);
      ctx.globalAlpha = 1;
    }

    // Atoms, on top of their bonds.
    const sealed = new Set(play.sealedAtoms);
    const r = radius();
    board.level.atoms.forEach((atom, i) => {
      let cx = centreX(i), cy = centreY(i), scale = 1;
      if (shake && shake.atom === i && !reduceMotion) {
        const t = (now - shake.at) / GEO.refuseShake;
        if (t >= 0 && t < 1) { cx += Math.sin(t * Math.PI * 2 * M.shakeCycles) * cell * M.shakeAmount * (1 - t); busy = true; }
        else shake = null;
      }
      if (winAt && !reduceMotion) {
        const t = (now - winAt - i * GEO.growStagger * 1.6) / GEO.winWave;
        if (t > 0 && t < 1) scale += M.winLift * Math.sin(t * Math.PI);
        if (now - winAt < 1500) busy = true;
      }
      if (held === i || selected === i) scale += M.winLift / 2;
      const rad = r * scale, need = play.remaining(i);
      ctx.fillStyle = css[fillOf(atom.symbol)];
      ctx.beginPath();
      ctx.arc(cx, cy, rad, 0, 7);
      ctx.fill();
      ctx.strokeStyle = sealed.has(i) ? css['signal-over'] : css[deepOf(atom.symbol)];
      ctx.lineWidth = sealed.has(i) ? 3 : need === 0 ? 2.5 : M.hairline;
      ctx.beginPath();
      ctx.arc(cx, cy, Math.max(0, rad - 1), 0, 7);
      ctx.stroke();
      if (held === i || selected === i) {
        ctx.strokeStyle = css.moss;
        ctx.lineWidth = M.focusRing;
        ctx.beginPath();
        ctx.arc(cx, cy, rad + M.focusOffset + M.focusRing / 2, 0, 7);
        ctx.stroke();
      }
      const label = board.labels[i];
      ctx.fillStyle = css[inkOf(atom.symbol)];
      if (need > 0) {
        ctx.font = '700 ' + (rad * 0.48) + 'px ' + css.font;
        ctx.fillText(label, cx, cy - rad * 0.47);
        ctx.font = '400 ' + (rad * 1.02) + 'px ' + css.font;
        ctx.fillText(String(need), cx, cy + rad * 0.2);
      } else {
        const done = play.status === 'solved';
        const size = rad * (label.length > 2 ? (done ? 0.72 : 0.62) : (done ? 0.96 : 0.8));
        ctx.font = '700 ' + size + 'px ' + css.font;
        ctx.fillText(label, cx, done ? cy : cy - rad * 0.14);
        if (!done) {
          const s = rad * 0.2, ty = cy + rad * 0.56;
          ctx.strokeStyle = css[deepOf(atom.symbol)];
          ctx.lineWidth = Math.max(2, rad * 0.09);
          ctx.lineCap = 'round';
          ctx.lineJoin = 'round';
          ctx.beginPath();
          ctx.moveTo(cx - s, ty);
          ctx.lineTo(cx - s * 0.2, ty + s * 0.7);
          ctx.lineTo(cx + s * 1.1, ty - s * 0.7);
          ctx.stroke();
        }
      }
    });
    return busy;
  }
  let raf = 0;
  function animate() {
    cancelAnimationFrame(raf);
    const frame = t => { if (render(t)) raf = requestAnimationFrame(frame); };
    raf = requestAnimationFrame(frame);
  }

  // ---- pointer: drag from an atom toward a neighbour, or press the line between two -------------
  let dragging = false, movedFar = false;
  function at(event) {
    const box = canvas.getBoundingClientRect();
    return { x: event.clientX - box.left, y: event.clientY - box.top };
  }
  function atomNear(point) {
    const reach = Math.max(radius() * 1.2, 22);
    let best = null, gap = Infinity;
    board.level.atoms.forEach((atom, i) => {
      const d = Math.hypot(point.x - centreX(i), point.y - centreY(i));
      if (d < gap) { gap = d; best = i; }
    });
    return gap <= reach ? best : null;
  }
  // The pair whose line runs closest to the point, if it is close enough to mean it.
  function linkNear(point) {
    let best = null, gap = Infinity;
    play.graph.links.forEach((link, l) => {
      if (play.counts[l] <= 0 && !play.canBond(l)) return;
      const ax = centreX(link.a), ay = centreY(link.a), bx = centreX(link.b), by = centreY(link.b);
      const inside = link.horizontal
        ? point.x >= Math.min(ax, bx) && point.x <= Math.max(ax, bx)
        : point.y >= Math.min(ay, by) && point.y <= Math.max(ay, by);
      if (!inside) return;
      const d = link.horizontal ? Math.abs(point.y - ay) : Math.abs(point.x - ax);
      if (d < Math.max(cell * 0.32, 22) && d < gap) { gap = d; best = l; }
    });
    return best;
  }
  // While dragging from an atom, the neighbour in the direction of the finger.
  function aim(from, point) {
    const dx = point.x - centreX(from), dy = point.y - centreY(from);
    if (Math.hypot(dx, dy) <= radius() * 0.75) return null;
    const horizontal = Math.abs(dx) > Math.abs(dy);
    const found = play.graph.linksOfAtom[from].find(l => {
      const link = play.graph.links[l];
      if (link.horizontal !== horizontal) return false;
      const other = link.a === from ? link.b : link.a;
      return horizontal
        ? (Bonds.x(board.level, other) > Bonds.x(board.level, from)) === (dx > 0)
        : (Bonds.y(board.level, other) > Bonds.y(board.level, from)) === (dy > 0);
    });
    return found === undefined ? null : found;
  }
  function linkBetween(a, b) {
    const found = play.graph.links.findIndex(l => l.a === Math.min(a, b) && l.b === Math.max(a, b));
    return found < 0 ? null : found;
  }

  canvas.addEventListener('pointerdown', event => {
    if (play.status === 'solved') return;
    const point = at(event);
    try { canvas.setPointerCapture(event.pointerId); } catch (e) { /* a mouse without capture still works */ }
    dragging = true;
    movedFar = false;
    const atom = atomNear(point);
    if (atom !== null) {
      if (selected !== null && selected !== atom) {
        const between = linkBetween(selected, atom);
        if (between !== null) { previewLink = between; selected = null; refresh(); render(); return; }
      }
      if (selected !== atom) selected = null;
      held = atom;
    } else {
      const l = linkNear(point);
      if (l === null) { dragging = false; return; }
      selected = null;
      previewLink = l;
    }
    refresh();
    render();
  });
  canvas.addEventListener('pointermove', event => {
    if (!dragging) return;
    const point = at(event);
    if (held !== null) {
      if (Math.hypot(point.x - centreX(held), point.y - centreY(held)) > cell * 0.18) movedFar = true;
      if (movedFar) {
        const next = aim(held, point);
        if (next !== previewLink) { previewLink = next; refresh(); render(); }
      }
    }
  });
  const release = event => {
    if (!dragging) return;
    dragging = false;
    const link = previewLink, atom = held;
    previewLink = null;
    held = null;
    if (link !== null && event.type === 'pointerup') { selected = null; act(link); }
    else if (atom !== null && !movedFar && event.type === 'pointerup') { selected = selected === atom ? null : atom; refresh(); render(); }
    else { refresh(); render(); }
  };
  canvas.addEventListener('pointerup', release);
  canvas.addEventListener('pointercancel', release);

  // ---- sound: short plucks made on the spot, off until the visitor turns it on ------------------
  let audio = null, soundOn = false;
  function sound(kind) {
    if (!soundOn) return;
    try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { return; }
    const t0 = audio.currentTime;
    const notes = kind === 'win' ? [392, 523.3, 659.3, 784] : kind === 'bond' ? [392] : kind === 'undo' ? [220] : [130.8];
    notes.forEach((f, i) => {
      const o = audio.createOscillator(), g = audio.createGain();
      o.type = kind === 'bad' ? 'sawtooth' : 'triangle';
      o.frequency.value = f;
      const t = t0 + i * 0.09;
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(kind === 'bad' ? 0.05 : 0.12, t + 0.012);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.32);
      o.connect(g).connect(audio.destination);
      o.start(t);
      o.stop(t + 0.34);
    });
  }

  $('undo').onclick = undo;
  $('restart').onclick = restart;
  $('hint').onclick = hint;
  $('next').onclick = () => load(index + 1);
  $('sound').onclick = () => {
    soundOn = !soundOn;
    $('sound').textContent = soundOn ? 'Sound on' : 'Sound off';
    $('sound').setAttribute('aria-pressed', String(soundOn));
  };
  addEventListener('resize', () => { resize(); render(); });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => render());
  if (document.fonts) {
    document.fonts.load('700 20px "Bricolage Grotesque"').then(() => render(), () => {});
    document.fonts.ready.then(() => render());
  }

  buildTiles();
  load(0);
  // Read-only hooks for the site's own checks. They do not play the board.
  window.lichenDemo = {
    state: () => ({ id: board.level.id, index, status: play.status, moves: play.moves.slice(),
                    counts: play.counts.slice(), hash: play.hash, left: play.bondsLeft, cell }),
    settle: () => { bornLink = null; winAt = 0; shake = null; hintUntil = 0; render(); },
    press: l => { const outcome = act(l); render(); return outcome; },
    go: i => load(i)
  };
})();
