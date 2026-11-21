"""Still pictures of Bonds boards for the site: a small Python mirror of the rules and an SVG renderer.

The rules mirror src/demo/engine.js (itself a twin of LichenKit, checked against it by
tools/test-parity.js). They are used here only to draw still pictures, and `self_check()` replays
each board's reference solution and compares the solved-state hash with the one the Swift engine
exported, so a drawing can never show a board the game could not reach.

Every board is a real molecule. Each atom shows how many bonds it needs; bonds run along a row or a
column, cannot cross, and every atom must end up in one molecule.

Geometry comes from design/tokens.json (`board`), colours are CSS custom properties, so one SVG
serves both themes. The drawing numbers mirror BondRenderer.Metrics in the app.
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

# BondRenderer.Metrics, and the three Theme numbers the board uses.
METRICS = {
    'radius': .39, 'radiusMax': 68.0, 'bondWidth': 3.5, 'bondWidthShare': .034,
    'openPairWidth': 3.0, 'openPairGap': 8.0, 'openPairOpacity': .5, 'bondGap': .3,
    'winLift': .14, 'shakeCycles': 3.0, 'shakeAmount': .08, 'pulseRate': 6.25,
    'hairline': 1.5, 'focusRing': 3.0, 'focusOffset': 2.0,
}
# One colour per element, everywhere in the game. Anything heavier falls back to the last pair.
FILL = {'H': 'rock-200', 'C': 'sage', 'O': 'rust', 'N': 'slate', 'S': 'sulphur'}
DEEP = {'H': 'ink-muted', 'C': 'sage-deep', 'O': 'rust-deep', 'N': 'slate-deep', 'S': 'sulphur-deep'}


def fill_of(symbol):
    return FILL.get(symbol, 'plum')


def deep_of(symbol):
    return DEEP.get(symbol, 'plum-deep')


def ink_of(symbol):
    return 'ink' if symbol == 'H' else 'on-species'


# ---- tokens ---------------------------------------------------------------------------------

def load_tokens():
    return json.loads((ROOT / 'design' / 'tokens.json').read_text())


def _named(tokens, group):
    return {t['name']: t['value'] for t in tokens[group]['tokens']}


def geometry(tokens=None):
    """Board geometry and timing as plain numbers (shares of a cell, px, ms)."""
    tokens = tokens or load_tokens()
    board, timing = _named(tokens, 'board'), _named(tokens, 'timing')
    spacing, radius = _named(tokens, 'spacing'), _named(tokens, 'radius')
    pct = lambda v: float(v.rstrip('%')) / 100
    num = lambda v: float(v.rstrip('pxms'))
    return {
        'inset': pct(board['cell-inset']), 'radius': pct(board['cell-radius']),
        'cellMax': num(board['cell-max']), 'cellMin': num(board['cell-min']),
        'slabPad': num(spacing['space-2']), 'slabRadius': num(radius['radius-lg']),
        'growPop': num(timing['grow-pop']), 'growStagger': num(timing['grow-stagger']),
        'refuseShake': num(timing['refuse-shake']), 'winWave': num(timing['win-wave']),
        'hintPulse': num(timing['hint-pulse']),
    }


def colours(tokens=None, theme='light'):
    tokens = tokens or load_tokens()
    return {t['name']: t['value'][theme] for t in tokens['color']['tokens']}


# ---- rules ----------------------------------------------------------------------------------

def x_of(level, atom):
    return level['atoms'][atom]['cell'] % level['width']


def y_of(level, atom):
    return level['atoms'][atom]['cell'] // level['width']


def graph(level):
    """Every pair that could bond, and which pairs would cross. A mirror of BondGraph."""
    need = [0] * len(level['atoms'])
    for bond in level['bonds']:
        need[bond['a']] += bond['order']
        need[bond['b']] += bond['order']

    at = {atom['cell']: i for i, atom in enumerate(level['atoms'])}
    links = []
    for index, atom in enumerate(level['atoms']):
        ax, ay = atom['cell'] % level['width'], atom['cell'] // level['width']
        for nx in range(ax + 1, level['width']):
            other = at.get(ay * level['width'] + nx)
            if other is not None:
                links.append({'a': min(index, other), 'b': max(index, other),
                              'cap': min(need[index], need[other], 3), 'horizontal': True})
                break
        for ny in range(ay + 1, level['height']):
            other = at.get(ny * level['width'] + ax)
            if other is not None:
                links.append({'a': min(index, other), 'b': max(index, other),
                              'cap': min(need[index], need[other], 3), 'horizontal': False})
                break
    links.sort(key=lambda l: (l['a'], l['b']))

    of_atom = [[] for _ in level['atoms']]
    for i, link in enumerate(links):
        of_atom[link['a']].append(i)
        of_atom[link['b']].append(i)

    crossing = [[] for _ in links]
    for i, p in enumerate(links):
        if not p['horizontal']:
            continue
        py = y_of(level, p['a'])
        x0, x1 = sorted((x_of(level, p['a']), x_of(level, p['b'])))
        for j, q in enumerate(links):
            if q['horizontal']:
                continue
            qx = x_of(level, q['a'])
            y0, y1 = sorted((y_of(level, q['a']), y_of(level, q['b'])))
            if x0 < qx < x1 and y0 < py < y1:
                crossing[i].append(j)
                crossing[j].append(i)

    solution, start = [0] * len(links), [0] * len(links)
    for index, bond in enumerate(level['bonds']):
        a, b = min(bond['a'], bond['b']), max(bond['a'], bond['b'])
        for l, link in enumerate(links):
            if link['a'] == a and link['b'] == b:
                solution[l] = bond['order']
                if index in level.get('given', []):
                    start[l] = bond['order']
                break
    return {'need': need, 'links': links, 'linksOfAtom': of_atom, 'crossing': crossing,
            'solution': solution, 'start': start}


def remaining(g, counts, atom):
    return g['need'][atom] - sum(counts[l] for l in g['linksOfAtom'][atom])


def blocker(g, counts, link):
    return next((l for l in g['crossing'][link] if counts[l] > 0), None)


def can_bond(g, counts, link):
    l = g['links'][link]
    return (g['start'][link] == 0 and counts[link] < l['cap']
            and remaining(g, counts, l['a']) > 0 and remaining(g, counts, l['b']) > 0
            and blocker(g, counts, link) is None)


def groups(g, counts):
    group = list(range(len(g['need'])))
    changed = True
    while changed:
        changed = False
        for l, link in enumerate(g['links']):
            if counts[l] <= 0:
                continue
            m = min(group[link['a']], group[link['b']])
            if group[link['a']] != m or group[link['b']] != m:
                group[link['a']] = group[link['b']] = m
                changed = True
    return group


def sealed_atoms(g, counts):
    group = groups(g, counts)
    if len(set(group)) <= 1:
        return set()
    out = set()
    for name in set(group):
        members = [i for i, n in enumerate(group) if n == name]
        if members and all(remaining(g, counts, i) == 0 for i in members):
            out.update(members)
    return out


def status(g, counts):
    if sealed_atoms(g, counts):
        return 'sealed'
    full = all(remaining(g, counts, atom) == 0 for atom in range(len(g['need'])))
    return 'solved' if full and len(set(groups(g, counts))) == 1 else 'playing'


def play(level, moves):
    """Replays taps from the start. Raises if one of them would be refused."""
    g = graph(level)
    counts = list(g['start'])
    for link in moves:
        if status(g, counts) == 'solved':
            raise ValueError('the board is already finished')
        if can_bond(g, counts, link):
            counts[link] += 1
        elif counts[link] > 0:
            counts[link] = g['start'][link]
        else:
            raise ValueError(f'link {link} cannot take a bond')
    return counts


def state_hash(counts):
    h = 0xCBF29CE484222325
    for c in counts:
        h ^= c & 0xFF
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return format(h, 'x')


def self_check(boards):
    for board in boards:
        counts = play(board['level'], board['solutionMoves'])
        got = state_hash(counts)
        if got != board['hash']:
            raise SystemExit(f"board {board['level']['id']}: solved hash {got} != exported {board['hash']}")
        if status(graph(board['level']), counts) != 'solved':
            raise SystemExit(f"board {board['level']['id']}: the reference solution does not finish it")


def status_line(board, counts):
    """The line the game shows under the board in this state."""
    g = graph(board['level'])
    state = status(g, counts)
    if state == 'solved':
        return board['molecule']['note'], 'win'
    if state == 'sealed':
        return 'These atoms are full but cut off. Every atom must join one molecule.', 'over'
    left = sum(remaining(g, counts, atom) for atom in range(len(g['need']))) // 2
    if counts == g['start']:
        return 'Drag between atoms to bond them.', ''
    return f"{left} bond{'' if left == 1 else 's'} to go.", ''


def made_line(board):
    """The line when the molecule is made by its reference solution."""
    return board['molecule']['note']


# ---- SVG ------------------------------------------------------------------------------------

def _n(v):
    return f'{v:.2f}'.rstrip('0').rstrip('.')


def board_svg(board, counts, preview=None, cell=64, label='', cls='slab', geo=None):
    """One board as inline SVG, drawn the way the app's board renderer draws it.

    `counts` is the bonds drawn so far, one per link. `preview` is a link to show as the pair a
    finger is on: what letting go would do.
    """
    g = geo or geometry()
    level = board['level']
    grid = graph(level)
    off = g['slabPad']
    width = level['width'] * cell + 2 * off
    height = level['height'] * cell + 2 * off
    r = min(METRICS['radiusMax'], cell * METRICS['radius'])
    bond_width = max(METRICS['bondWidth'], cell * METRICS['bondWidthShare'])
    cx = lambda i: off + (x_of(level, i) + .5) * cell
    cy = lambda i: off + (y_of(level, i) + .5) * cell

    out = [f'<svg class="{cls}" viewBox="0 0 {_n(width)} {_n(height)}" width="{_n(width)}" height="{_n(height)}" '
           f'role="img" aria-label="{label}" xmlns="http://www.w3.org/2000/svg">',
           f'<rect class="f-rock-100" width="{_n(width)}" height="{_n(height)}" rx="{_n(g["slabRadius"])}"/>']

    def stroke(x1, y1, x2, y2, token, w, dash='', opacity=None):
        extra = f' stroke-dasharray="{dash}"' if dash else ''
        extra += f' opacity="{_n(opacity)}"' if opacity is not None else ''
        out.append(f'<line class="s-{token}" x1="{_n(x1)}" y1="{_n(y1)}" x2="{_n(x2)}" y2="{_n(y2)}" '
                   f'stroke-width="{_n(w)}" stroke-linecap="round"{extra}/>')

    def bond(link_index, count, token):
        link = grid['links'][link_index]
        gap = r * METRICS['bondGap']
        nx, ny = (0, 1) if link['horizontal'] else (1, 0)
        for i in range(count):
            d = (i - (count - 1) / 2) * gap
            stroke(cx(link['a']) + nx * d, cy(link['a']) + ny * d,
                   cx(link['b']) + nx * d, cy(link['b']) + ny * d, token, bond_width)

    # Where a bond could still go.
    for l, link in enumerate(grid['links']):
        if counts[l] == 0 and can_bond(grid, counts, l):
            stroke(cx(link['a']), cy(link['a']), cx(link['b']), cy(link['b']), 'ink-muted',
                   METRICS['openPairWidth'], dash=f"0.5 {_n(METRICS['openPairGap'])}",
                   opacity=METRICS['openPairOpacity'])

    # Bonds. One the board came with is drawn in moss, so it reads as fixed.
    for l in range(len(grid['links'])):
        if counts[l] > 0:
            bond(l, counts[l], 'moss' if grid['start'][l] > 0 else 'ink')

    # The pair a finger is on.
    if preview is not None:
        link = grid['links'][preview]
        if grid['start'][preview] > 0:
            stroke(cx(link['a']), cy(link['a']), cx(link['b']), cy(link['b']), 'signal-over', METRICS['bondWidth'], dash='4 6')
        elif can_bond(grid, counts, preview):
            bond(preview, counts[preview] + 1, 'moss')
        elif counts[preview] > 0:
            bond(preview, counts[preview], 'signal-over')
        else:
            stroke(cx(link['a']), cy(link['a']), cx(link['b']), cy(link['b']), 'signal-over', METRICS['bondWidth'], dash='4 6')

    # Atoms, on top of their bonds.
    sealed = sealed_atoms(grid, counts)
    done = status(grid, counts) == 'solved'
    for i, atom in enumerate(level['atoms']):
        need = remaining(grid, counts, i)
        edge = 'signal-over' if i in sealed else deep_of(atom['symbol'])
        edge_width = 3 if i in sealed else 2.5 if need == 0 else METRICS['hairline']
        out.append(f'<circle class="f-{fill_of(atom["symbol"])}" cx="{_n(cx(i))}" cy="{_n(cy(i))}" r="{_n(r)}"/>')
        out.append(f'<circle class="s-{edge}" fill="none" cx="{_n(cx(i))}" cy="{_n(cy(i))}" r="{_n(r - 1)}" '
                   f'stroke-width="{_n(edge_width)}"/>')
        label_text = board['labels'][i]
        ink = ink_of(atom['symbol'])
        if need > 0:
            size = r * .48
            out.append(f'<text class="f-{ink} numeral" x="{_n(cx(i))}" y="{_n(cy(i) - r * .47 + size * .35)}" '
                       f'font-size="{_n(size)}" text-anchor="middle">{label_text}</text>')
            size = r * 1.02
            out.append(f'<text class="f-{ink} numeral" x="{_n(cx(i))}" y="{_n(cy(i) + r * .2 + size * .35)}" '
                       f'font-size="{_n(size)}" font-weight="400" text-anchor="middle">{need}</text>')
        else:
            size = r * ((.72 if done else .62) if len(label_text) > 2 else (.96 if done else .8))
            y = cy(i) if done else cy(i) - r * .14
            out.append(f'<text class="f-{ink} numeral" x="{_n(cx(i))}" y="{_n(y + size * .35)}" '
                       f'font-size="{_n(size)}" text-anchor="middle">{label_text}</text>')
            if not done:
                s, ty = r * .2, cy(i) + r * .56
                out.append(f'<path class="s-{deep_of(atom["symbol"])}" fill="none" stroke-linecap="round" '
                           f'stroke-linejoin="round" stroke-width="{_n(max(2, r * .09))}" '
                           f'd="M{_n(cx(i) - s)} {_n(ty)}L{_n(cx(i) - s * .2)} {_n(ty + s * .7)}'
                           f'L{_n(cx(i) + s * 1.1)} {_n(ty - s * .7)}"/>')
    out.append('</svg>')
    return ''.join(out)
