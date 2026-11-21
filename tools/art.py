#!/usr/bin/env python3
"""Draws the site's PNGs with Pillow, in the design system's colours (design/tokens.json, Dry rock theme):

    assets/og-card.png           1200 x 630 share card: the wordmark beside a drawn board
    assets/favicon-32.png        32 px favicon
    assets/apple-touch-icon.png  180 px touch icon

The board is drawn the way tools/board.py draws it in SVG and the app draws it on screen. The icon is
the app's mark as it is on the App Store today (three bridged cells in an L, one beside it, an ink
badge with a 1). Replace the two icon PNGs and assets/favicon.svg when the icon is redrawn.
Everything is drawn large and scaled down, so edges are smooth.

    python3 tools/art.py
"""
import json
import math
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board  # noqa: E402

ROOT = board.ROOT
SS = 3  # supersampling
BOLD = str(ROOT / 'assets/fonts/BricolageGrotesque-Bold.ttf')
XBOLD = str(ROOT / 'assets/fonts/BricolageGrotesque-ExtraBold.ttf')


def rgb(hex_):
    return tuple(int(hex_[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def dotted_line(d, x0, y0, x1, y1, width, fill, gap):
    """Pillow has no dashed strokes: the open-pair line is a row of dots, as it is in the app."""
    length = math.hypot(x1 - x0, y1 - y0)
    n = max(1, int(length / gap))
    for i in range(1, n):
        px, py = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
        d.ellipse([px - width / 2, py - width / 2, px + width / 2, py + width / 2], fill=fill)


def draw_board(img, entry, counts, x0, y0, cell, col, geo, px=1):
    """The same drawing as board.board_svg, in pixels. `px` is how many pixels here stand for one pixel
    of the finished image, so the values the app keeps absolute (padding, bond and outline widths, the
    dotted open pairs) stay absolute however large the board is drawn."""
    d = ImageDraw.Draw(img)
    level = entry['level']
    g = board.graph(level)
    W, H = level['width'], level['height']
    off = geo['slabPad'] * px
    c = {n: rgb(v) for n, v in col.items()}
    r = min(board.METRICS['radiusMax'] * px, cell * board.METRICS['radius'])
    bond_width = max(board.METRICS['bondWidth'] * px, cell * board.METRICS['bondWidthShare'])
    cx = lambda i: x0 + off + (board.x_of(level, i) + .5) * cell
    cy = lambda i: y0 + off + (board.y_of(level, i) + .5) * cell
    d.rounded_rectangle([x0, y0, x0 + W * cell + 2 * off, y0 + H * cell + 2 * off],
                        radius=geo['slabRadius'] * px, fill=c['rock-100'])

    for l, link in enumerate(g['links']):
        if counts[l] == 0 and board.can_bond(g, counts, l):
            faded = mix(c['rock-100'], c['ink-muted'], board.METRICS['openPairOpacity'])
            dotted_line(d, cx(link['a']), cy(link['a']), cx(link['b']), cy(link['b']),
                        board.METRICS['openPairWidth'] * px, faded, board.METRICS['openPairGap'] * px)

    for l, link in enumerate(g['links']):
        if counts[l] <= 0:
            continue
        fill = c['moss'] if g['start'][l] > 0 else c['ink']
        gap = r * board.METRICS['bondGap']
        nx, ny = (0, 1) if link['horizontal'] else (1, 0)
        for i in range(counts[l]):
            off_i = (i - (counts[l] - 1) / 2) * gap
            d.line([(cx(link['a']) + nx * off_i, cy(link['a']) + ny * off_i),
                    (cx(link['b']) + nx * off_i, cy(link['b']) + ny * off_i)], fill=fill, width=round(bond_width))

    sealed = board.sealed_atoms(g, counts)
    done = board.status(g, counts) == 'solved'
    for i, atom in enumerate(level['atoms']):
        need = board.remaining(g, counts, i)
        body = c[board.fill_of(atom['symbol'])]
        deep = c['signal-over'] if i in sealed else c[board.deep_of(atom['symbol'])]
        edge = (3 if i in sealed else 2.5 if need == 0 else board.METRICS['hairline']) * px
        d.ellipse([cx(i) - r, cy(i) - r, cx(i) + r, cy(i) + r], fill=body, outline=deep, width=round(max(1, edge)))
        label, ink = entry['labels'][i], c[board.ink_of(atom['symbol'])]
        if need > 0:
            d.text((cx(i), cy(i) - r * .47), label, font=ImageFont.truetype(BOLD, round(r * .48)), fill=ink, anchor='mm')
            d.text((cx(i), cy(i) + r * .2), str(need), font=ImageFont.truetype(BOLD, round(r * 1.02)), fill=ink, anchor='mm')
        else:
            size = r * ((.72 if done else .62) if len(label) > 2 else (.96 if done else .8))
            d.text((cx(i), cy(i) if done else cy(i) - r * .14), label,
                   font=ImageFont.truetype(BOLD, round(size)), fill=ink, anchor='mm')
            if not done:
                s, ty, w = r * .2, cy(i) + r * .56, round(max(2 * px, r * .09))
                pts = [(cx(i) - s, ty), (cx(i) - s * .2, ty + s * .7), (cx(i) + s * 1.1, ty - s * .7)]
                d.line(pts, fill=c[board.deep_of(atom['symbol'])], width=w, joint='curve')
                for tx, tyy in pts:          # round the ends; not `px`, which is this drawing's scale
                    d.ellipse([tx - w / 2, tyy - w / 2, tx + w / 2, tyy + w / 2], fill=c[board.deep_of(atom['symbol'])])
    return W * cell + 2 * off, H * cell + 2 * off


def icon(size, col, geo, rounded=False):
    """Two by two cells on the rock-000 ground, the app's mark: an L with its badge on the corner cell."""
    big = size * SS if size >= 128 else 512
    img = Image.new('RGBA', (big, big), rgb(col['rock-000']) + (255,))
    d = ImageDraw.Draw(img)
    c = {n: rgb(v) for n, v in col.items()}
    cell, m = big * 26 / 64, big * 6 / 64            # the same layout as build.py's icon_svg
    pad, rad = cell * geo['inset'], cell * geo['radius']
    tile = cell - 2 * pad
    X = lambda n: m + n * cell
    rr = lambda x, y, w, h, r, fill: d.rounded_rectangle([x, y, x + w, y + h], radius=r, fill=fill)
    d.rectangle([X(0) + pad, X(0) + cell - pad - rad, X(0) + pad + tile, X(0) + cell + pad + rad], fill=c['sulphur'])
    d.rectangle([X(0) + cell - pad - rad, X(1) + pad, X(0) + cell + pad + rad, X(1) + pad + tile], fill=c['sulphur'])
    for cx, cy in ((0, 0), (0, 1), (1, 1)):
        rr(X(cx) + pad, X(cy) + pad, tile, tile, rad, c['sulphur'])
    rr(X(1) + pad, X(0) + pad, tile, tile, rad, c['rust'])
    bx, by, R = X(0) + cell / 2, X(1) + cell / 2, cell * .31
    d.ellipse([bx - R, by - R, bx + R, by + R], fill=c['ink'])
    d.text((bx, by + cell * .015), '1', font=ImageFont.truetype(BOLD, round(cell * .36)), fill=c['rock-100'], anchor='mm')
    if rounded:
        mask = Image.new('L', (big, big), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, big - 1, big - 1], radius=big * 14 / 64, fill=255)
        img.putalpha(mask)
    return img.resize((size, size), Image.LANCZOS)


def og_card(col, geo, pack, hero, tagline):
    W, H = 1200, 630
    img = Image.new('RGB', (W * SS, H * SS), rgb(col['rock-000']))
    d = ImageDraw.Draw(img)
    entry = pack[hero['board']]
    counts = board.play(entry['level'], entry['solutionMoves'][:hero['taps']])
    cell = 104 * SS
    edge = 2 * geo['slabPad'] * SS
    wide, high = entry['level']['width'] * cell + edge, entry['level']['height'] * cell + edge
    sx, sy = W * SS - wide - 72 * SS, (H * SS - high) / 2 + 30 * SS
    ink, muted = rgb(col['ink']), rgb(col['ink-muted'])
    # above the board, as in the game: the formula as written, then what the board is called
    d.text((sx + 4 * SS, sy - 58 * SS), entry['eyebrow'], font=ImageFont.truetype(BOLD, 22 * SS), fill=muted, anchor='ls')
    d.text((sx + 2 * SS, sy - 14 * SS), entry['title'], font=ImageFont.truetype(XBOLD, 42 * SS), fill=ink, anchor='ls')
    draw_board(img, entry, counts, sx, sy, cell, col, geo, px=SS)
    x = 76 * SS
    d.text((x, 170 * SS), 'A LOGIC PUZZLE FOR IPHONE AND IPAD', font=ImageFont.truetype(BOLD, 21 * SS), fill=muted, anchor='ls')
    d.text((x - 6 * SS, 318 * SS), 'Lichen', font=ImageFont.truetype(XBOLD, 164 * SS), fill=ink, anchor='ls')
    first, second = tagline.split('. ', 1)
    d.text((x, 404 * SS), first + '.', font=ImageFont.truetype(BOLD, 46 * SS), fill=ink, anchor='ls')
    d.text((x, 462 * SS), second, font=ImageFont.truetype(BOLD, 46 * SS), fill=ink, anchor='ls')
    return img.resize((W, H), Image.LANCZOS)


def main():
    sys.path.insert(0, str(ROOT))
    import build                     # the hero board and how many taps are defined once, in build.py
    tokens = board.load_tokens()
    col, geo = board.colours(tokens, 'light'), board.geometry(tokens)
    pack = json.loads((ROOT / 'src/bonds.json').read_text())
    board.self_check(pack)
    cfg = json.loads((ROOT / 'site.json').read_text())
    og_card(col, geo, pack, build.HERO, cfg['tagline']).save(ROOT / 'assets/og-card.png', optimize=True)
    icon(180, col, geo).convert('RGB').save(ROOT / 'assets/apple-touch-icon.png', optimize=True)
    icon(32, col, geo, rounded=True).save(ROOT / 'assets/favicon-32.png', optimize=True)
    print('drew og-card.png, apple-touch-icon.png, favicon-32.png')


if __name__ == '__main__':
    main()
