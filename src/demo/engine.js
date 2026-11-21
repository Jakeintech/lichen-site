// The Bonds rules in JavaScript, mirrored from LichenKit (Swift): BondLevel, BondGraph, BondSession
// and the part of BondLogic that writes hints. The Swift package is the source of truth; this file is
// a twin of it, and tools/test-parity.js checks the two against each other on every board the Swift
// harness exports (`lichen-harness export-bonds`), move for move.
//
// The rules, all of them:
//   1. Every atom needs an exact number of bonds, shown on it.
//   2. Bonds run straight, along a row or column, to the next atom in that line.
//   3. Bonds cannot cross.
//   4. Every atom must end up joined into one molecule.
//
// An outcome is a short code, the same one the Swift export writes down:
//   b1 b2 b3  one more bond on this pair, making that many
//   c         this pair is cleared back to what the board started with
//   fN        refused: atom N already has all the bonds it needs
//   xL        refused: link L is in the way, and bonds cannot cross
//   g         refused: this bond came with the puzzle
//   d         the board is finished, so nothing happens
'use strict';

// FNV-1a over the bond counts, as hex. The Swift engine hashes the same bytes.
function hash(counts) {
  let h = 0xCBF29CE484222325n;
  for (const c of counts) {
    h ^= BigInt(c & 0xFF);
    h = (h * 0x100000001B3n) & 0xFFFFFFFFFFFFFFFFn;
  }
  return h.toString(16);
}

const x = (level, atom) => level.atoms[atom].cell % level.width;
const y = (level, atom) => Math.floor(level.atoms[atom].cell / level.width);

// What the positions of the atoms allow: every pair that could bond, and which pairs would cross.
function graph(level) {
  const need = level.atoms.map(() => 0);
  for (const bond of level.bonds) { need[bond.a] += bond.order; need[bond.b] += bond.order; }

  const atomAt = new Map();
  level.atoms.forEach((atom, i) => atomAt.set(atom.cell, i));
  const links = [];
  level.atoms.forEach((atom, index) => {
    const ax = atom.cell % level.width, ay = Math.floor(atom.cell / level.width);
    for (let nx = ax + 1; nx < level.width; nx++) {
      const other = atomAt.get(ay * level.width + nx);
      if (other !== undefined) {
        links.push({ a: Math.min(index, other), b: Math.max(index, other),
                     cap: Math.min(need[index], need[other], 3), horizontal: true });
        break;
      }
    }
    for (let ny = ay + 1; ny < level.height; ny++) {
      const other = atomAt.get(ny * level.width + ax);
      if (other !== undefined) {
        links.push({ a: Math.min(index, other), b: Math.max(index, other),
                     cap: Math.min(need[index], need[other], 3), horizontal: false });
        break;
      }
    }
  });
  links.sort((p, q) => p.a - q.a || p.b - q.b);

  const linksOfAtom = level.atoms.map(() => []);
  links.forEach((link, i) => { linksOfAtom[link.a].push(i); linksOfAtom[link.b].push(i); });

  const crossing = links.map(() => []);
  links.forEach((p, i) => {
    if (!p.horizontal) return;
    const py = y(level, p.a), x0 = Math.min(x(level, p.a), x(level, p.b)), x1 = Math.max(x(level, p.a), x(level, p.b));
    links.forEach((q, j) => {
      if (q.horizontal) return;
      const qx = x(level, q.a), y0 = Math.min(y(level, q.a), y(level, q.b)), y1 = Math.max(y(level, q.a), y(level, q.b));
      if (x0 < qx && qx < x1 && y0 < py && py < y1) { crossing[i].push(j); crossing[j].push(i); }
    });
  });

  const solution = links.map(() => 0), start = links.map(() => 0);
  level.bonds.forEach((bond, index) => {
    const a = Math.min(bond.a, bond.b), b = Math.max(bond.a, bond.b);
    const l = links.findIndex(link => link.a === a && link.b === b);
    if (l < 0) return;
    solution[l] = bond.order;
    if ((level.given || []).includes(index)) start[l] = bond.order;
  });

  return { need, links, linksOfAtom, crossing, solution, start };
}

// A board being played. Every rule is checked here.
class Session {
  constructor(level) {
    this.level = level;
    this.graph = graph(level);
    this.counts = this.graph.start.slice();
    this.moves = [];
    this.undoCount = 0;
  }

  remaining(atom) {
    return this.graph.need[atom] - this.graph.linksOfAtom[atom].reduce((n, l) => n + this.counts[l], 0);
  }

  get canUndo() { return this.moves.length > 0; }

  // How many bonds are still to be drawn.
  get bondsLeft() {
    const open = this.graph.need.reduce((n, _, atom) => n + this.remaining(atom), 0);
    return Math.floor(open / 2);
  }

  blocker(link) {
    const found = this.graph.crossing[link].find(l => this.counts[l] > 0);
    return found === undefined ? null : found;
  }

  // True when one more bond can go on this pair.
  canBond(link) {
    const l = this.graph.links[link];
    return this.graph.start[link] === 0 && this.counts[link] < l.cap &&
           this.remaining(l.a) > 0 && this.remaining(l.b) > 0 && this.blocker(link) === null;
  }

  // Which atoms are joined to each other: one group number per atom.
  get groups() {
    const group = this.graph.need.map((_, i) => i);
    let changed = true;
    while (changed) {
      changed = false;
      this.graph.links.forEach((link, l) => {
        if (this.counts[l] <= 0) return;
        const m = Math.min(group[link.a], group[link.b]);
        if (group[link.a] !== m || group[link.b] !== m) { group[link.a] = m; group[link.b] = m; changed = true; }
      });
    }
    return group;
  }

  // Atoms in a finished group that is cut off from the others.
  get sealedAtoms() {
    const group = this.groups, names = new Set(group);
    if (names.size <= 1) return [];
    const out = new Set();
    for (const name of names) {
      const members = group.map((g, i) => (g === name ? i : -1)).filter(i => i >= 0);
      if (members.length > 0 && members.every(i => this.remaining(i) === 0)) members.forEach(i => out.add(i));
    }
    return [...out].sort((a, b) => a - b);
  }

  // 'playing' | 'sealed' | 'solved'
  get status() {
    if (this.sealedAtoms.length) return 'sealed';
    const full = this.graph.need.every((_, atom) => this.remaining(atom) === 0);
    return full && new Set(this.groups).size === 1 ? 'solved' : 'playing';
  }

  get hash() { return hash(this.counts); }

  // What a tap would do, without doing it.
  result(link) {
    if (!(link >= 0 && link < this.graph.links.length)) return 'd';
    if (this.graph.start[link] > 0) return 'g';
    if (this.canBond(link)) return 'b' + (this.counts[link] + 1);
    if (this.counts[link] > 0) return 'c';
    const blocker = this.blocker(link);
    if (blocker !== null) return 'x' + blocker;
    const l = this.graph.links[link];
    return 'f' + (this.remaining(l.a) === 0 ? l.a : l.b);
  }

  // One more bond on this pair; on a pair that cannot take more, clears it.
  tap(link) {
    if (!(link >= 0 && link < this.graph.links.length) || this.status === 'solved') return 'd';
    const outcome = this.result(link);
    if (outcome[0] === 'b') { this.counts[link] = Number(outcome.slice(1)); this.moves.push(link); }
    else if (outcome === 'c') { this.counts[link] = this.graph.start[link]; this.moves.push(link); }
    return outcome;
  }

  undo() {
    if (!this.moves.length) return false;
    const kept = this.moves.slice(0, -1);
    this.counts = this.graph.start.slice();
    this.moves = [];
    for (const link of kept) this.tap(link);
    this.undoCount++;
    return true;
  }

  restart() {
    if (this.moves.length) this.undoCount++;
    this.counts = this.graph.start.slice();
    this.moves = [];
  }

  // Asking for a hint counts against a clean solve.
  noteHint() { this.undoCount++; }

  // Plays a sequence from the start. False if a tap in it was refused.
  replay(sequence) {
    const undos = this.undoCount;
    this.counts = this.graph.start.slice();
    this.moves = [];
    for (const link of sequence) {
      const outcome = this.tap(link);
      if (outcome[0] !== 'b' && outcome !== 'c') { this.undoCount = undos; return false; }
    }
    this.undoCount = undos;
    return true;
  }

  // The taps that draw the answer from the start.
  get solutionMoves() {
    const out = [];
    this.graph.solution.forEach((count, l) => {
      for (let i = 0; i < Math.max(0, count - this.graph.start[l]); i++) out.push(l);
    });
    return out;
  }
}

// ---- working a board out, one named deduction at a time ---------------------------------------
// A twin of BondLogic: the same steps grade a board, prove it needs no guessing, and write the hints.
// 'fill'      an atom has exactly as much room as it needs, so every place it can reach is used
// 'atLeast'   the other neighbours cannot hold everything, so this bond must exist
// 'connect'   everything must join: this is a group's only way out, or this bond would seal one off
// 'lookahead' trying this value leads straight to a contradiction

function startBounds(g) {
  return { low: g.start.slice(), high: g.links.map((link, l) => Math.max(link.cap, g.start[l])) };
}

// The plain consequences of the rules. False means the position is impossible.
function tidy(g, b) {
  let changed = true;
  while (changed) {
    changed = false;
    const used = g.need.map(() => 0), room = g.need.map(() => 0);
    g.links.forEach((link, l) => {
      used[link.a] += b.low[l]; used[link.b] += b.low[l];
      room[link.a] += b.high[l]; room[link.b] += b.high[l];
    });
    for (let atom = 0; atom < g.need.length; atom++) {
      if (used[atom] > g.need[atom] || room[atom] < g.need[atom]) return false;
    }
    for (let l = 0; l < g.links.length; l++) {
      const link = g.links[l];
      const limit = b.low[l] + Math.min(g.need[link.a] - used[link.a], g.need[link.b] - used[link.b]);
      if (b.high[l] > limit) { b.high[l] = limit; changed = true; }
      if (b.low[l] > 0) {
        for (const cross of g.crossing[l]) {
          if (b.low[cross] > 0) return false;
          if (b.high[cross] > 0) { b.high[cross] = 0; changed = true; }
        }
      }
      if (b.low[l] > b.high[l]) return false;
    }
  }
  return true;
}

function boundGroups(g, b) {
  const parent = g.need.map((_, i) => i);
  const find = i => { while (parent[i] !== i) { parent[i] = parent[parent[i]]; i = parent[i]; } return i; };
  g.links.forEach((link, l) => { if (b.low[l] > 0) parent[find(link.a)] = find(link.b); });
  return g.need.map((_, i) => find(i));
}

const copyBounds = b => ({ low: b.low.slice(), high: b.high.slice() });

// The next deduction, easiest kind first, applied to b. Returns null when there is nothing to deduce,
// or 'impossible'.
function step(g, b) {
  if (!tidy(g, b)) return 'impossible';

  for (let atom = 0; atom < g.need.length; atom++) {
    const mine = g.linksOfAtom[atom];
    const room = mine.reduce((n, l) => n + b.high[l], 0);
    for (const l of mine) {
      if (b.low[l] >= b.high[l]) continue;
      const floor = g.need[atom] - (room - b.high[l]);
      if (floor > b.low[l]) {
        b.low[l] = floor;
        return { technique: room === g.need[atom] ? 'fill' : 'atLeast', atom, link: l, raises: true };
      }
    }
  }

  const group = boundGroups(g, b), names = [...new Set(group)];
  if (names.length > 1) {
    const open = new Map();
    for (let atom = 0; atom < g.need.length; atom++) {
      const used = g.linksOfAtom[atom].reduce((n, l) => n + b.low[l], 0);
      open.set(group[atom], (open.get(group[atom]) || 0) + g.need[atom] - used);
    }
    for (const name of names) {
      if ((open.get(name) || 0) === 0) return 'impossible';
      const exits = [];
      g.links.forEach((link, l) => {
        const p = group[link.a], q = group[link.b];
        if (p !== q && (p === name || q === name) && b.high[l] > 0) exits.push(l);
      });
      if (!exits.length) return 'impossible';
      if (exits.length === 1 && b.low[exits[0]] === 0) {
        b.low[exits[0]] = 1;
        return { technique: 'connect', atom: null, link: exits[0], raises: true };
      }
    }
    for (let l = 0; l < g.links.length; l++) {
      if (b.low[l] >= b.high[l]) continue;
      const link = g.links[l], p = group[link.a], q = group[link.b];
      let spare;
      if (p === q) {
        spare = Math.floor(((open.get(p) || 0) - 1) / 2);
      } else {
        const members = group.filter(n => n === p || n === q).length;
        if (members === group.length) continue;
        spare = Math.floor(((open.get(p) || 0) + (open.get(q) || 0) - 1) / 2);
      }
      if (b.high[l] > b.low[l] + spare) {
        b.high[l] = b.low[l] + spare;
        return { technique: 'connect', atom: null, link: l, raises: false };
      }
    }
  }
  return null;
}

// Every deduction short of trying things. False means the position is impossible.
function settle(g, b) {
  for (;;) {
    const made = step(g, b);
    if (made === null) return true;
    if (made === 'impossible') return false;
  }
}

// One level of "if this were so, it would break": the hardest reasoning the game ever asks for.
function lookahead(g, b) {
  for (let l = 0; l < g.links.length; l++) {
    if (b.low[l] >= b.high[l]) continue;
    const tryLow = copyBounds(b);
    tryLow.high[l] = tryLow.low[l];
    if (!settle(g, tryLow)) { b.low[l] += 1; return { technique: 'lookahead', atom: null, link: l, raises: true }; }
    const tryHigh = copyBounds(b);
    tryHigh.low[l] = tryHigh.high[l];
    if (!settle(g, tryHigh)) { b.high[l] -= 1; return { technique: 'lookahead', atom: null, link: l, raises: false }; }
  }
  return null;
}

// The next thing a person could work out from `counts`.
// {kind:'remove', link} | {kind:'add', link, technique, atom} | {kind:'none'}
function hint(g, counts) {
  const wrong = counts.findIndex((n, l) => n > g.solution[l]);
  if (wrong >= 0) return { kind: 'remove', link: wrong };
  const fallback = () => {
    const l = counts.findIndex((n, i) => n < g.solution[i]);
    return l < 0 ? { kind: 'none' } : { kind: 'add', link: l, technique: 'lookahead', atom: null };
  };
  const b = startBounds(g);
  b.low = counts.slice();
  for (;;) {
    const made = step(g, b);
    if (made === 'impossible') return fallback();
    if (made === null) {
      if (String(b.low) === String(b.high)) return fallback();
      const deeper = lookahead(g, b);
      if (!deeper) return fallback();
      if (deeper.raises && b.low[deeper.link] > counts[deeper.link]) {
        return { kind: 'add', link: deeper.link, technique: 'lookahead', atom: null };
      }
    } else if (made.raises && b.low[made.link] > counts[made.link]) {
      return { kind: 'add', link: made.link, technique: made.technique, atom: made.atom };
    }
  }
}

const Bonds = { hash, graph, Session, hint, startBounds, settle, lookahead, x, y };
if (typeof module !== 'undefined') module.exports = Bonds;
