#!/usr/bin/env python3
"""Draws the site's PNGs with Pillow, in the design system's colours (design/tokens.json, Dry rock theme):

    assets/og-card.png           1200 x 630 share card: the wordmark beside a drawn slab
    assets/favicon-32.png        32 px favicon
    assets/apple-touch-icon.png  180 px touch icon

The icon is a stand-in that follows the icon concept (three bridged sulphur cells in an L, a rust cell
beside it, an ink badge with a 1 on the corner cell). Replace the two icon PNGs and assets/favicon.svg
when the real icon exists. Everything is drawn large and scaled down, so edges are smooth.

    python3 tools/art.py
"""
import json
import math
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rock  # noqa: E402

ROOT = rock.ROOT
SS = 3  # supersampling
BOLD = str(ROOT / 'assets/fonts/BricolageGrotesque-Bold.ttf')
XBOLD = str(ROOT / 'assets/fonts/BricolageGrotesque-ExtraBold.ttf')


def rgb(hex_):
    return tuple(int(hex_[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def dashed_round_rect(d, x, y, w, h, r, dash, gap, width, fill):
    """Pillow has no dashed strokes: walk the outline and draw every other stretch."""
    pts, step = [], max(1.0, width / 3)
    def line(x0, y0, x1, y1):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step))
        pts.extend((x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n))
    def arc(cx, cy, a0):
        n = max(2, int(r * math.pi / 2 / step))
        pts.extend((cx + r * math.cos(a0 + math.pi / 2 * i / n), cy + r * math.sin(a0 + math.pi / 2 * i / n)) for i in range(n))
    line(x + r, y, x + w - r, y); arc(x + w - r, y + r, -math.pi / 2)
    line(x + w, y + r, x + w, y + h - r); arc(x + w - r, y + h - r, 0)
    line(x + w - r, y + h, x + r, y + h); arc(x + r, y + h - r, math.pi / 2)
    line(x, y + h - r, x, y + r); arc(x + r, y + r, math.pi)
    run, on, start = 0.0, True, 0
    for i in range(1, len(pts)):
        run += math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
        if run >= (dash if on else gap):
            if on:
                d.line(pts[start:i + 1], fill=fill, width=round(width), joint='curve')
            run, on, start = 0.0, not on, i
    if on:
        d.line(pts[start:] + pts[:1], fill=fill, width=round(width), joint='curve')


def glyph(d, k, cx, cy, r, fill):
    k %= 6
    if k == 0:
        d.ellipse([cx - r * .8, cy - r * .8, cx + r * .8, cy + r * .8], fill=fill)
    elif k == 1:
        w, R = r * .55, r * .8
        d.ellipse([cx - R - w / 2, cy - R - w / 2, cx + R + w / 2, cy + R + w / 2], outline=fill, width=round(w))
    elif k == 2:
        d.polygon([(cx, cy - r), (cx + r, cy + r * .85), (cx - r, cy + r * .85)], fill=fill)
    elif k == 3:
        d.rectangle([cx - r * .8, cy - r * .8, cx + r * .8, cy + r * .8], fill=fill)
    elif k == 4:
        q = r * 1.1
        d.polygon([(cx, cy - q), (cx + q, cy), (cx, cy + q), (cx - q, cy)], fill=fill)
    else:
        w = round(r * .55)
        d.line([(cx, cy - r), (cx, cy + r)], fill=fill, width=w)
        d.line([(cx - r, cy), (cx + r, cy)], fill=fill, width=w)


def draw_slab(img, level, owner, x0, y0, cell, col, geo, preview=None, slab_pad=None, slab_radius=None):
    """The same drawing as rock.slab_svg, in pixels. Scale-dependent values (slab padding and radius, stroke
    widths) follow the cell so the picture keeps its proportions at any size."""
    d = ImageDraw.Draw(img)
    k64 = cell / 64
    W, H = level['width'], level['height']
    off = geo['slabPad'] * k64 if slab_pad is None else slab_pad
    pad, rad = cell * geo['inset'], cell * geo['radius']
    tile = cell - 2 * pad
    X = lambda i: x0 + off + (i % W) * cell
    Y = lambda i: y0 + off + (i // W) * cell
    c = {n: rgb(v) for n, v in col.items()}
    s = rock.sizes(level, owner)
    rr = lambda x, y, w, h, r, fill: d.rounded_rectangle([x, y, x + w, y + h], radius=r, fill=fill)
    rr(x0, y0, W * cell + 2 * off, H * cell + 2 * off, geo['slabRadius'] * k64 if slab_radius is None else slab_radius, c['rock-100'])

    for i, o in enumerate(owner):
        if o == rock.WALL:
            rr(X(i) + pad, Y(i) + pad, tile, tile, rad, c['rock-300'])
            dot = mix(c['rock-300'], c['rock-100'], .28)
            for a, b in ((.3, .34), (.62, .28), (.44, .62), (.7, .66)):
                px, py, pr = X(i) + cell * a, Y(i) + cell * b, cell * .045
                d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=dot)
        else:
            rr(X(i) + pad, Y(i) + pad, tile, tile, rad, c['rock-200'])

    for i, k in enumerate(owner):
        if k < 0:
            continue
        fill, x, y = c[rock.SPECIES[k]], i % W, i // W
        corner = level['colonies'][k]['reach'] == 'corner'
        disc = lambda px, py: d.ellipse([px - cell * .17, py - cell * .17, px + cell * .17, py + cell * .17], fill=fill)
        if x + 1 < W and owner[i + 1] == k:
            d.rectangle([X(i) + cell - pad - rad, Y(i) + pad, X(i) + cell + pad + rad, Y(i) + cell - pad], fill=fill)
        if y + 1 < H and owner[i + W] == k:
            d.rectangle([X(i) + pad, Y(i) + cell - pad - rad, X(i) + cell - pad, Y(i) + cell + pad + rad], fill=fill)
        if x + 1 < W and y + 1 < H:
            a, b, e = owner[i + 1], owner[i + W], owner[i + W + 1]
            if a == k and b == k and e == k:
                d.rectangle([X(i) + cell - pad - rad, Y(i) + cell - pad - rad, X(i) + cell + pad + rad, Y(i) + cell + pad + rad], fill=fill)
            elif e == k and corner:
                disc(X(i) + cell, Y(i) + cell)
        if x > 0 and y + 1 < H and owner[i + W - 1] == k and corner and not (owner[i - 1] == k and owner[i + W] == k):
            disc(X(i), Y(i) + cell)
    for i, k in enumerate(owner):
        if k < 0:
            continue
        rr(X(i) + pad, Y(i) + pad, tile, tile, rad, c[rock.SPECIES[k]])
        if i not in level['colonies'][k]['seeds']:
            glyph(d, k, X(i) + cell / 2, Y(i) + cell / 2, cell * geo['glyph'], c[rock.SPECIES[k] + '-deep'])

    if preview is not None:
        f = rock.frontier(level, owner, preview)
        over = len(f) > level['colonies'][preview]['target'] - s[preview]
        body = c['signal-over'] if over else c[rock.SPECIES[preview]]
        line = c['signal-over'] if over else c[rock.SPECIES[preview] + '-deep']
        e = 2 * k64
        for i in f:
            rr(X(i) + pad, Y(i) + pad, tile, tile, rad, mix(c['rock-200'], body, .34))
            dashed_round_rect(d, X(i) + pad + e, Y(i) + pad + e, tile - 2 * e, tile - 2 * e, rad - e,
                              cell * .11, cell * .09, 2.5 * k64, line)

    for k, colony in enumerate(level['colonies']):
        r = colony['target'] - s[k]
        fill = c['signal-over'] if r < 0 else c[rock.SPECIES[k] + '-deep'] if r == 0 else c['ink']
        for i in colony['seeds']:
            cx, cy, R = X(i) + cell / 2, Y(i) + cell / 2, cell * geo['badge']
            if colony['reach'] == 'corner':
                side = round(R * 1.72)
                sq = Image.new('RGBA', (side, side), (0, 0, 0, 0))
                ImageDraw.Draw(sq).rounded_rectangle([0, 0, side - 1, side - 1], radius=R * .28, fill=fill + (255,))
                sq = sq.rotate(45, resample=Image.BICUBIC, expand=True)
                img.paste(sq, (round(cx - sq.width / 2), round(cy - sq.height / 2)), sq)
            else:
                d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=fill)
            if r == 0:
                w = round(cell * .055)
                pts = [(cx - R * .42, cy + R * .02), (cx - R * .1, cy + R * .34), (cx + R * .46, cy - R * .3)]
                d.line(pts, fill=c['on-deep'], width=w, joint='curve')
                for px, py in pts:
                    d.ellipse([px - w / 2, py - w / 2, px + w / 2, py + w / 2], fill=c['on-deep'])
            else:
                text = f'+{-r}' if r < 0 else str(r)
                font = ImageFont.truetype(BOLD, round(cell * (.3 if len(text) > 1 else .36)))
                d.text((cx, cy + cell * .015), text, font=font, fill=c['rock-100'], anchor='mm')
    return W * cell + 2 * off, H * cell + 2 * off


def icon(size, col, geo, rounded=False):
    """Two by two cells on the rock-000 ground: a sulphur L with its badge on the corner cell, one rust cell."""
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
    bx, by, R = X(0) + cell / 2, X(1) + cell / 2, cell * geo['badge']
    d.ellipse([bx - R, by - R, bx + R, by + R], fill=c['ink'])
    d.text((bx, by + cell * .015), '1', font=ImageFont.truetype(BOLD, round(cell * .36)), fill=c['rock-100'], anchor='mm')
    if rounded:
        mask = Image.new('L', (big, big), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, big - 1, big - 1], radius=big * 14 / 64, fill=255)
        img.putalpha(mask)
    return img.resize((size, size), Image.LANCZOS)


def og_card(col, geo, rocks):
    W, H = 1200, 630
    img = Image.new('RGB', (W * SS, H * SS), rgb(col['rock-000']))
    d = ImageDraw.Draw(img)
    e = rocks['hero']
    owner = rock.play(e['level'], e['solution'][:e['taps']])
    cell = 72 * SS
    slab_w = e['level']['width'] * cell + 2 * geo['slabPad'] * cell / 64
    slab_h = e['level']['height'] * cell + 2 * geo['slabPad'] * cell / 64
    draw_slab(img, e['level'], owner, W * SS - slab_w - 76 * SS, (H * SS - slab_h) / 2, cell, col, geo, preview=e['held'])
    ink, muted = rgb(col['ink']), rgb(col['ink-muted'])
    x = 84 * SS
    d.text((x, 150 * SS), 'A LOGIC PUZZLE FOR IPHONE AND IPAD', font=ImageFont.truetype(BOLD, 21 * SS), fill=muted, anchor='ls')
    d.text((x - 6 * SS, 300 * SS), 'Lichen', font=ImageFont.truetype(XBOLD, 168 * SS), fill=ink, anchor='ls')
    d.text((x, 392 * SS), 'One ring at a time.', font=ImageFont.truetype(BOLD, 50 * SS), fill=ink, anchor='ls')
    d.text((x, 446 * SS), 'Every colony ends at', font=ImageFont.truetype(BOLD, 32 * SS), fill=muted, anchor='ls')
    d.text((x, 488 * SS), 'exactly its number.', font=ImageFont.truetype(BOLD, 32 * SS), fill=muted, anchor='ls')
    return img.resize((W, H), Image.LANCZOS)


def main():
    tokens = rock.load_tokens()
    col, geo = rock.colours(tokens, 'light'), rock.geometry(tokens)
    rocks = json.loads((ROOT / 'src/rocks.json').read_text())
    rock.self_check(rocks['demo'] + [rocks['hero']])
    og_card(col, geo, rocks).save(ROOT / 'assets/og-card.png', optimize=True)
    icon(180, col, geo).convert('RGB').save(ROOT / 'assets/apple-touch-icon.png', optimize=True)
    icon(32, col, geo, rounded=True).save(ROOT / 'assets/favicon-32.png', optimize=True)
    print('drew og-card.png, apple-touch-icon.png, favicon-32.png')


if __name__ == '__main__':
    main()
