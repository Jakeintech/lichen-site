// Lichen rules, mirrored from LichenKit (Swift). The Swift package is the source of truth;
// web/test-parity.js checks this file against solutions and hashes exported by the Swift harness.
const FREE = -1, WALL = -2;
const Engine = {
  FREE, WALL,
  neighbours(level, cell, reach) {
    const w = level.width, h = level.height, x = cell % w, y = (cell / w) | 0, out = [];
    const d = reach === 'edge' ? [[1,0],[-1,0],[0,1],[0,-1]] : [[1,0],[-1,0],[0,1],[0,-1],[1,1],[1,-1],[-1,1],[-1,-1]];
    for (const [dx, dy] of d) { const a = x + dx, b = y + dy; if (a >= 0 && b >= 0 && a < w && b < h) out.push(b * w + a); }
    return out;
  },
  board(level) {
    const owner = new Array(level.width * level.height).fill(FREE);
    for (const i of level.walls) owner[i] = WALL;
    level.colonies.forEach((c, k) => c.seeds.forEach(i => owner[i] = k));
    return owner;
  },
  sizes(level, owner) { const s = level.colonies.map(() => 0); for (const o of owner) if (o >= 0) s[o]++; return s; },
  frontier(level, owner, k) {
    const seen = new Set(), reach = level.colonies[k].reach;
    for (let i = 0; i < owner.length; i++) if (owner[i] === k)
      for (const n of Engine.neighbours(level, i, reach)) if (owner[n] === FREE) seen.add(n);
    return [...seen].sort((a, b) => a - b);
  },
  remaining(level, owner, k) { return level.colonies[k].target - Engine.sizes(level, owner)[k]; },
  legalMoves(level, owner) {
    const s = Engine.sizes(level, owner), out = [];
    level.colonies.forEach((c, k) => { if (s[k] < c.target && Engine.frontier(level, owner, k).length) out.push(k); });
    return out;
  },
  // 'playing' | 'solved' | 'stuck' | {overgrown: k}
  status(level, owner) {
    const s = Engine.sizes(level, owner); let exact = true;
    for (let k = 0; k < s.length; k++) { const r = level.colonies[k].target - s[k]; if (r < 0) return { overgrown: k }; if (r !== 0) exact = false; }
    if (exact) return 'solved';
    return Engine.legalMoves(level, owner).length ? 'playing' : 'stuck';
  },
  grow(level, owner, k) {
    if (Engine.status(level, owner) !== 'playing') return null;
    if (Engine.remaining(level, owner, k) <= 0) return null;
    const f = Engine.frontier(level, owner, k); if (!f.length) return null;
    const next = owner.slice(); for (const i of f) next[i] = k; return next;
  },
  hash(owner) { // FNV-1a 64 over signed bytes, as hex
    let h = 0xCBF29CE484222325n;
    for (const o of owner) { h ^= BigInt(o & 0xFF); h = (h * 0x100000001B3n) & 0xFFFFFFFFFFFFFFFFn; }
    return h.toString(16);
  },
  // Memoised "can this board still be finished?" for hints.
  solver(level) {
    const memo = new Map();
    const canWin = owner => {
      const key = owner.join(','); if (memo.has(key)) return memo.get(key);
      const st = Engine.status(level, owner); let res = false;
      if (st === 'solved') res = true;
      else if (st === 'playing') for (const k of Engine.legalMoves(level, owner)) { if (canWin(Engine.grow(level, owner, k))) { res = true; break; } }
      memo.set(key, res); return res;
    };
    return {
      canWin,
      winningMove(owner) {
        if (Engine.status(level, owner) !== 'playing') return null;
        for (const k of Engine.legalMoves(level, owner)) if (canWin(Engine.grow(level, owner, k))) return k;
        return null;
      }
    };
  }
};
if (typeof module !== 'undefined') module.exports = Engine;
