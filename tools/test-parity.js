// Checks the JavaScript rules in src/demo/engine.js against the Swift engine, board by board and
// move by move. Run it with plain node, from the repo root:
//
//     node tools/test-parity.js
//
// src/bonds.json is written by `lichen-harness export-bonds` in the app repo and vendored here by
// `python3 build.py --sync`. For every board it carries what the Swift engine worked out from the
// level — the links the atom positions allow, which of them cross, the bonds the board starts with,
// the answer and the hash of the solved state — and a probe: a fixed walk of taps, undos and
// restarts in which, at every step, the Swift engine wrote down the outcome of *every* link, the
// status, the remaining count of every atom and the state hash, ending with the answer played out.
//
// So this proves the twin agrees on the same legal moves, on each kind of refusal (an atom that is
// already full, a bond that would cross another, a bond the board came with) and on solved
// detection. The demo does not ship unless this passes.
'use strict';

const Bonds = require('../src/demo/engine.js');
const boards = require('../src/bonds.json');

let checks = 0, bad = 0;
const same = (what, got, want, where) => {
  checks++;
  const a = JSON.stringify(got), b = JSON.stringify(want);
  if (a !== b) { bad++; console.log(`MISMATCH ${where} ${what}\n  twin:  ${a}\n  swift: ${b}`); }
};

for (const board of boards) {
  const level = board.level, where = level.id;

  // 1. What the twin works out from the atom positions alone must be what Swift worked out.
  const g = Bonds.graph(level);
  same('need', g.need, board.need, where);
  same('links', g.links, board.links, where);
  same('crossing', g.crossing, board.crossing, where);
  same('start', g.start, board.start, where);
  same('solution', g.solution, board.solution, where);

  // 2. The answer replays, ends solved, and lands on the same state hash.
  const run = new Bonds.Session(level);
  same('solutionMoves', run.solutionMoves, board.solutionMoves, where);
  same('answer replays', run.replay(board.solutionMoves), true, where);
  same('answer is solved', run.status, 'solved', where);
  same('solved hash', run.hash, board.hash, where);

  // 3. The probe: every frame of the Swift walk, compared before the step is taken.
  const play = new Bonds.Session(level);
  board.probe.forEach((frame, i) => {
    const at = `${where} frame ${i} (${frame.action}${frame.link === undefined ? '' : ' ' + frame.link})`;
    same('status', play.status, frame.status, at);
    same('hash', play.hash, frame.hash, at);
    same('bonds left', play.bondsLeft, frame.left, at);
    same('counts', play.counts, frame.counts, at);
    same('remaining', level.atoms.map((_, a) => play.remaining(a)), frame.remaining, at);
    same('sealed atoms', play.sealedAtoms, frame.sealed, at);
    same('every outcome', g.links.map((_, l) => play.result(l)).join(' '), frame.out, at);
    if (frame.action === 'tap') play.tap(frame.link);
    else if (frame.action === 'undo') play.undo();
    else if (frame.action === 'restart') play.restart();
  });

  // 4. The twin's own reasoning must walk the board to a solved state with no answer to copy from.
  const alone = new Bonds.Session(level);
  let guard = 400;
  while (alone.status !== 'solved' && guard-- > 0) {
    const next = Bonds.hint(g, alone.counts);
    if (next.kind === 'none') break;
    if (next.kind === 'remove') { alone.counts[next.link] = g.start[next.link]; continue; }
    if (alone.tap(next.link)[0] !== 'b') break;
  }
  same('reasoned out on its own', alone.status, 'solved', where);
}

const frames = boards.reduce((n, b) => n + b.probe.length, 0);
console.log(`parity: ${boards.length} boards, ${frames} recorded frames, ${checks} checks, ${bad} mismatches`);
process.exit(bad ? 1 : 0);
