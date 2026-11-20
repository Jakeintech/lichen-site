"""Static rocks for the site: a small Python mirror of the Lichen rules and an SVG slab renderer.

The rules mirror src/demo/engine.js (itself a mirror of LichenKit). They are used only to draw
still pictures, and `self_check()` replays each rock's reference solution and compares the
solved-board hash with the one exported by the Swift harness, so a drawing can never show a
board the game could not reach.

Geometry comes from design/tokens.json (`board`), colours are CSS custom properties, so one SVG
serves both themes.
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
FREE, WALL = -1, -2
SPECIES = ['sulphur', 'rust', 'sage', 'slate', 'rose', 'plum', 'sulphur', 'rust']
NAMES = ['Sulphur', 'Rust', 'Sage', 'Slate', 'Rose', 'Plum', 'Sulphur', 'Rust']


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
        'badge': pct(board['badge-radius']), 'glyph': pct(board['glyph-radius']),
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

def neighbours(level, cell, reach):
    w, h = level['width'], level['height']
    x, y = cell % w, cell // w
    d = [(1, 0), (-1, 0), (0, 1), (0, -1)]
    if reach != 'edge':
        d += [(1, 1), (1, -1), (-1, 1), (-1, -1)]
    return [(y + dy) * w + x + dx for dx, dy in d if 0 <= x + dx < w and 0 <= y + dy < h]


def board(level):
    owner = [FREE] * (level['width'] * level['height'])
    for i in level['walls']:
        owner[i] = WALL
    for k, c in enumerate(level['colonies']):
        for i in c['seeds']:
            owner[i] = k
    return owner


def sizes(level, owner):
    return [sum(1 for o in owner if o == k) for k in range(len(level['colonies']))]


def frontier(level, owner, k):
    reach = level['colonies'][k]['reach']
    seen = set()
    for i, o in enumerate(owner):
        if o == k:
            seen.update(n for n in neighbours(level, i, reach) if owner[n] == FREE)
    return sorted(seen)


def remaining(level, owner, k):
    return level['colonies'][k]['target'] - sizes(level, owner)[k]


def grow(level, owner, k):
    f = frontier(level, owner, k)
    if remaining(level, owner, k) <= 0 or not f:
        raise ValueError(f'colony {k} cannot grow')
    nxt = owner[:]
    for i in f:
        nxt[i] = k
    return nxt


def play(level, moves):
    owner = board(level)
    for k in moves:
        owner = grow(level, owner, k)
    return owner


def state_hash(owner):
    h = 0xCBF29CE484222325
    for o in owner:
        h ^= o & 0xFF
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return format(h, 'x')


def preview_line(level, owner, k):
    """The status line the game shows while colony k is pressed."""
    n, r = len(frontier(level, owner, k)), remaining(level, owner, k)
    if n > r:
        return f'{NAMES[k]} would take {n} but needs only {r}.', True
    return f'{NAMES[k]} takes {n} of the {r} it needs.', False


def self_check(entries):
    for e in entries:
        got = state_hash(play(e['level'], e['solution']))
        if got != e['hash']:
            raise SystemExit(f"rock {e['level']['id']}: solved hash {got} != exported {e['hash']}")


# ---- SVG ------------------------------------------------------------------------------------

def _n(v):
    return f'{v:.2f}'.rstrip('0').rstrip('.')


def _glyph(k, cx, cy, r, cls):
    k %= 6
    if k == 0:
        return f'<circle class="f-{cls}" cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r * .8)}"/>'
    if k == 1:
        return (f'<circle class="s-{cls}" fill="none" stroke-width="{_n(r * .55)}" '
                f'cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r * .8)}"/>')
    if k == 2:
        return (f'<path class="f-{cls}" d="M{_n(cx)} {_n(cy - r)}L{_n(cx + r)} {_n(cy + r * .85)}'
                f'L{_n(cx - r)} {_n(cy + r * .85)}Z"/>')
    if k == 3:
        return (f'<rect class="f-{cls}" x="{_n(cx - r * .8)}" y="{_n(cy - r * .8)}" '
                f'width="{_n(r * 1.6)}" height="{_n(r * 1.6)}"/>')
    if k == 4:
        q = r * 1.1
        return (f'<path class="f-{cls}" d="M{_n(cx)} {_n(cy - q)}L{_n(cx + q)} {_n(cy)}'
                f'L{_n(cx)} {_n(cy + q)}L{_n(cx - q)} {_n(cy)}Z"/>')
    return (f'<path class="s-{cls}" fill="none" stroke-width="{_n(r * .55)}" '
            f'd="M{_n(cx)} {_n(cy - r)}V{_n(cy + r)}M{_n(cx - r)} {_n(cy)}H{_n(cx + r)}"/>')


def slab_svg(level, owner, preview=None, cell=64, label='', cls='slab', geo=None):
    """One rock as inline SVG, drawn the way the game's board renderer draws it."""
    g = geo or geometry()
    W, H = level['width'], level['height']
    off, pad, rad = g['slabPad'], cell * g['inset'], cell * g['radius']
    tile = cell - 2 * pad
    X = lambda i: off + (i % W) * cell
    Y = lambda i: off + (i // W) * cell
    width, height = W * cell + 2 * off, H * cell + 2 * off
    s = sizes(level, owner)
    out = [f'<svg class="{cls}" viewBox="0 0 {_n(width)} {_n(height)}" width="{_n(width)}" height="{_n(height)}" '
           f'role="img" aria-label="{label}" xmlns="http://www.w3.org/2000/svg">',
           f'<rect class="f-rock-100" width="{_n(width)}" height="{_n(height)}" rx="{_n(g["slabRadius"])}"/>']
    rect = lambda c, x, y, w, h, r=0, extra='': (
        f'<rect class="{c}" x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}"'
        + (f' rx="{_n(r)}"' if r else '') + extra + '/>')

    # rock and bare patches
    for i, o in enumerate(owner):
        if o == WALL:
            out.append(rect('f-rock-300', X(i) + pad, Y(i) + pad, tile, tile, rad))
            for a, b in ((.3, .34), (.62, .28), (.44, .62), (.7, .66)):
                out.append(f'<circle class="f-rock-100" opacity=".28" cx="{_n(X(i) + cell * a)}" '
                           f'cy="{_n(Y(i) + cell * b)}" r="{_n(cell * .045)}"/>')
        else:
            out.append(rect('f-rock-200', X(i) + pad, Y(i) + pad, tile, tile, rad))

    # colony bodies: bridges first, then cells, so a seam never shows inside a colony
    for i, k in enumerate(owner):
        if k < 0:
            continue
        c, x, y = f'f-{SPECIES[k]}', i % W, i // W
        corner = level['colonies'][k]['reach'] == 'corner'
        if x + 1 < W and owner[i + 1] == k:
            out.append(rect(c, X(i) + cell - pad - rad, Y(i) + pad, 2 * (pad + rad), tile))
        if y + 1 < H and owner[i + W] == k:
            out.append(rect(c, X(i) + pad, Y(i) + cell - pad - rad, tile, 2 * (pad + rad)))
        if x + 1 < W and y + 1 < H:
            a, b, d = owner[i + 1], owner[i + W], owner[i + W + 1]
            if a == k and b == k and d == k:
                out.append(rect(c, X(i) + cell - pad - rad, Y(i) + cell - pad - rad, 2 * (pad + rad), 2 * (pad + rad)))
            elif d == k and corner:
                out.append(f'<circle class="{c}" cx="{_n(X(i) + cell)}" cy="{_n(Y(i) + cell)}" r="{_n(cell * .17)}"/>')
        if x > 0 and y + 1 < H and owner[i + W - 1] == k and corner and not (owner[i - 1] == k and owner[i + W] == k):
            out.append(f'<circle class="{c}" cx="{_n(X(i))}" cy="{_n(Y(i) + cell)}" r="{_n(cell * .17)}"/>')
    for i, k in enumerate(owner):
        if k < 0:
            continue
        out.append(rect(f'f-{SPECIES[k]}', X(i) + pad, Y(i) + pad, tile, tile, rad))
        if i not in level['colonies'][k]['seeds']:
            out.append(_glyph(k, X(i) + cell / 2, Y(i) + cell / 2, cell * g['glyph'], f'{SPECIES[k]}-deep'))

    # next-ring preview
    if preview is not None:
        f = frontier(level, owner, preview)
        over = len(f) > level['colonies'][preview]['target'] - s[preview]
        fill = 'signal-over' if over else SPECIES[preview]
        line = 'signal-over' if over else f'{SPECIES[preview]}-deep'
        for i in f:
            out.append(rect(f'f-{fill}', X(i) + pad, Y(i) + pad, tile, tile, rad, ' opacity=".34"'))
            out.append(rect(f's-{line}', X(i) + pad + 2, Y(i) + pad + 2, tile - 4, tile - 4, rad - 2,
                            f' fill="none" stroke-width="2.5" stroke-dasharray="{_n(cell * .11)} {_n(cell * .09)}"'))

    # seed badges
    for k, col in enumerate(level['colonies']):
        r = col['target'] - s[k]
        fill = 'signal-over' if r < 0 else f'{SPECIES[k]}-deep' if r == 0 else 'ink'
        for i in col['seeds']:
            cx, cy, R = X(i) + cell / 2, Y(i) + cell / 2, cell * g['badge']
            if col['reach'] == 'corner':
                out.append(f'<rect class="f-{fill}" x="{_n(cx - R * .86)}" y="{_n(cy - R * .86)}" width="{_n(R * 1.72)}" '
                           f'height="{_n(R * 1.72)}" rx="{_n(R * .28)}" transform="rotate(45 {_n(cx)} {_n(cy)})"/>')
            else:
                out.append(f'<circle class="f-{fill}" cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(R)}"/>')
            if r == 0:
                out.append(f'<path class="s-on-deep" fill="none" stroke-width="{_n(cell * .055)}" stroke-linecap="round" '
                           f'stroke-linejoin="round" d="M{_n(cx - R * .42)} {_n(cy + R * .02)}L{_n(cx - R * .1)} '
                           f'{_n(cy + R * .34)}L{_n(cx + R * .46)} {_n(cy - R * .3)}"/>')
            else:
                text = f'+{-r}' if r < 0 else str(r)
                size = cell * (.3 if len(text) > 1 else .36)
                out.append(f'<text class="f-rock-100 numeral" x="{_n(cx)}" y="{_n(cy + size * .35)}" '
                           f'font-size="{_n(size)}" text-anchor="middle">{text}</text>')
    out.append('</svg>')
    return ''.join(out)
