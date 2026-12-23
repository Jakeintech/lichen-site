#!/usr/bin/env python3
"""Builds the Lichen site into this folder. Standard library only.

    python3 build.py            pages, CSS, the demo script, favicon.svg, sitemap.xml, robots.txt
    python3 build.py --sync     first refresh the vendored inputs from the app repo (../Lichen)
    python3 tools/art.py        redraw the PNGs (share card, favicon, touch icon); needs Pillow
    python3 tools/check.py      links, markup and copy rules (see its docstring)
    node tools/test-parity.js   the JavaScript rules against the Swift engine, board by board

Edit, then rebuild:
    site.json            names, URLs, the support address, the unlock price (one place), screenshots
    src/pages/*.html     page copy
    src/site.css         styles; colours come from design/tokens.json and are never typed there
    src/demo/engine.js   the Bonds rules in JavaScript, a twin of the Swift package
    src/demo/ui.js       the board, the input and the words of the embedded demo

The rules file is authored here, not vendored: the app repo's own web twin (`web/src/engine.js`) is
the old fill game. src/bonds.json is what the Swift engine exported, and `node tools/test-parity.js`
checks engine.js against it move for move. Nothing ships unless that passes.

Slots that fill themselves once the file exists (then rebuild):
    assets/hero.mp4 + assets/hero-poster.jpg    the hero loop replaces the drawn board
    assets/press/lichen-icon-1024.png           press page: icon
    assets/press/lichen-screenshots.zip         press page: screenshots
    assets/press/lichen-preview.mp4             press page: preview video
    assets/fonts/*.woff2                        served ahead of the TTFs when present
"""
import html
import json
import pathlib
import re
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'tools'))
import board  # noqa: E402

APP_REPO = ROOT.parent / 'Lichen'
# How many of the exported boards the page offers to play. The rest stay in src/bonds.json, where
# they widen what tools/test-parity.js checks.
DEMO_BOARDS = 8
PAGES = ['index', 'practice-drawing-covalent-bonds', 'support', 'press', 'privacy-policy', 'terms-of-service', '404']
FONTS = [('BricolageGrotesque-Bold', 700), ('BricolageGrotesque-ExtraBold', 800)]
SYSTEM_SANS = '-apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif'
AT_REST = 'Drag between atoms to bond them.'
# Drawn pictures. Each is a board from the pack and the taps of its reference solution to play first.
HERO = {'board': 11, 'taps': 5}                     # lactic acid, part drawn
STEPS = [
    {'board': 3, 'taps': 0, 'title': 'The number is the bonds it needs',
     'body': 'Carbon holds 4 bonds, oxygen 2, nitrogen 3, hydrogen 1. A group like CH₃ has one bond left to give.'},
    {'board': 3, 'taps': 4, 'title': 'Drag again for a double',
     'body': 'One drag between two atoms is a single bond, a second makes it double, a third triple. Here both have to be double.'},
    {'board': 7, 'taps': 0, 'title': 'Bonds cannot cross',
     'body': 'A bond already on the board blocks the line through it. Every atom still has to end up in one molecule.'},
]
LOST = {'board': 1, 'taps': 1}                      # 404
# The elements the field guide uses most, for the small marks beside the field notes.
SWATCHES = ['C', 'O', 'N', 'H', 'S', 'Cl']


def read(path):
    return (ROOT / path).read_text(encoding='utf-8')


def write(path, text):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')


def exists(path):
    return (ROOT / path).is_file()


# ---- sync from the app repo -------------------------------------------------------------------

def sync():
    """Copies the design tokens and the exported boards from the app repo."""
    if not APP_REPO.is_dir():
        raise SystemExit(f'--sync needs the app repo at {APP_REPO}')
    (ROOT / 'design' / 'tokens.json').write_bytes((APP_REPO / 'design-system/project/tokens.json').read_bytes())
    pack = APP_REPO / 'web/bonds-pack.json'
    if not pack.is_file():
        raise SystemExit(f'--sync needs {pack}; make it with: lichen-harness export-bonds 12 > web/bonds-pack.json')
    (ROOT / 'src/bonds.json').write_bytes(pack.read_bytes())
    print('synced tokens and the exported boards from', APP_REPO)


# ---- CSS --------------------------------------------------------------------------------------

def tokens_css(tokens):
    colour = tokens['color']['tokens']
    light = ''.join(f"--{t['name']}:{t['value']['light']};" for t in colour)
    dark = ''.join(f"--{t['name']}:{t['value']['dark']};" for t in colour if t['value']['dark'] != t['value']['light'])
    scale = ''.join(f"--{t['name']}:{t['value']};" for g in ('spacing', 'radius') for t in tokens[g]['tokens'])
    fonts = f"--font-display:{tokens['type']['families']['display']};--font-sans:{SYSTEM_SANS};"
    paint = ''.join(f".f-{t['name']}{{fill:var(--{t['name']})}}.s-{t['name']}{{stroke:var(--{t['name']})}}" for t in colour)
    faces = ''
    for name, weight in FONTS:
        src = ','.join(f'url("fonts/{name}.{ext}") format("{fmt}")'
                       for ext, fmt in (('woff2', 'woff2'), ('ttf', 'truetype')) if exists(f'assets/fonts/{name}.{ext}'))
        faces += (f'@font-face{{font-family:"Bricolage Grotesque";src:{src};font-weight:{weight};'
                  'font-style:normal;font-display:swap}\n')
    return ('/* Generated by build.py from design/tokens.json. Do not edit: change the tokens and rebuild. */\n'
            f'{faces}:root{{color-scheme:light dark;{light}{scale}{fonts}}}\n'
            f'@media (prefers-color-scheme:dark){{:root{{{dark}}}}}\n{paint}\n')


# ---- small helpers ----------------------------------------------------------------------------

def png_size(path):
    with open(ROOT / path, 'rb') as f:
        head = f.read(24)
    if head[:8] != b'\x89PNG\r\n\x1a\n':
        raise SystemExit(f'{path} is not a PNG')
    return struct.unpack('>II', head[16:24])


def jpeg_size(path):
    data = (ROOT / path).read_bytes()
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            h, w = struct.unpack('>HH', data[i + 5:i + 9])
            return w, h
        i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    raise SystemExit(f'cannot read the size of {path}')


def long_date(iso):
    y, m, d = (int(p) for p in iso.split('-'))
    months = 'January February March April May June July August September October November December'.split()
    return f'{months[m - 1]} {d}, {y}'


def esc(s):
    return html.escape(str(s), quote=True)


def swatch(symbol):
    """An atom, drawn the way the board draws it: the element's colour with its symbol on it."""
    size = 9 if len(symbol) > 1 else 11
    return (f'<svg class="swatch" viewBox="0 0 24 24" width="32" height="32" aria-hidden="true">'
            f'<circle cx="12" cy="12" r="11" class="f-{board.fill_of(symbol)}"/>'
            f'<circle cx="12" cy="12" r="10.2" class="s-{board.deep_of(symbol)}" fill="none" stroke-width="1.5"/>'
            f'<text class="f-{board.ink_of(symbol)} numeral" x="12" y="{board._n(12 + size * .35)}" '
            f'font-size="{size}" text-anchor="middle">{symbol}</text></svg>')


def icon_svg(tokens, size=None, standalone=False):
    """The app's mark, as it is on the App Store today: three bridged cells in an L, one beside it,
    and an ink badge with a 1. As a standalone file it carries its own colours for both themes."""
    geo = board.geometry(tokens)
    cell, m = 26.0, 6.0
    pad, rad = cell * geo['inset'], cell * geo['radius']
    tile = cell - 2 * pad
    n = board._n
    X = lambda c: m + c * cell
    r = lambda cls, x, y, w, h, rx=0: (f'<rect class="{cls}" x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}"'
                                       + (f' rx="{n(rx)}"' if rx else '') + '/>')
    parts = [r('i-ground', 0, 0, 64, 64, 14 if standalone else 0)]
    parts.append(r('i-body', X(0) + pad, X(0) + cell - pad - rad, tile, 2 * (pad + rad)))          # bridge down
    parts.append(r('i-body', X(0) + cell - pad - rad, X(1) + pad, 2 * (pad + rad), tile))          # bridge across
    for cx, cy in ((0, 0), (0, 1), (1, 1)):
        parts.append(r('i-body', X(cx) + pad, X(cy) + pad, tile, tile, rad))
    parts.append(r('i-mark', X(1) + pad, X(0) + pad, tile, tile, rad))
    bx, by, R = X(0) + cell / 2, X(1) + cell / 2, cell * .31
    parts.append(f'<circle class="i-ink" cx="{n(bx)}" cy="{n(by)}" r="{n(R)}"/>')
    h = R * 1.06  # a drawn numeral 1, so the file needs no font
    parts.append(f'<path class="i-num" d="M{n(bx - h * .36)} {n(by - h * .2)}L{n(bx + h * .06)} {n(by - h * .5)}'
                 f'H{n(bx + h * .3)}V{n(by + h * .5)}H{n(bx - h * .02)}V{n(by - h * .16)}L{n(bx - h * .24)} {n(by + h * .02)}Z"/>')
    names = {'i-ground': 'rock-000', 'i-body': 'sulphur', 'i-mark': 'rust', 'i-ink': 'ink', 'i-num': 'rock-100'}
    if not standalone:
        body = ''.join(parts)
        for a, b in names.items():
            body = body.replace(f'class="{a}"', f'class="f-{b}"')
        return f'<svg class="brand-mark" viewBox="0 0 64 64" width="{size}" height="{size}" aria-hidden="true">{body}</svg>'
    rule = lambda theme: ''.join(f'.{c}{{fill:{board.colours(tokens, theme)[t]}}}' for c, t in names.items())
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            f'<style>{rule("light")}@media (prefers-color-scheme:dark){{{rule("dark")}}}</style>{"".join(parts)}</svg>\n')


# ---- page pieces ------------------------------------------------------------------------------

def played(pack, which):
    """A board and the bonds drawn after the first few taps of its reference solution."""
    entry = pack[which['board']]
    return entry, board.play(entry['level'], entry['solutionMoves'][:which['taps']])


def drawn_label(entry, counts):
    g = board.graph(entry['level'])
    left = sum(board.remaining(g, counts, a) for a in range(len(g['need']))) // 2
    if left == 0:
        return (f"{entry['molecule']['name']}, {entry['molecule']['hill']}, finished: every atom has the bonds it needs "
                'and they are all in one molecule.')
    drawn = [f"{counts[l]} between {entry['labels'][link['a']]} and {entry['labels'][link['b']]}"
             for l, link in enumerate(g['links']) if counts[l] > 0]
    made = ('No bonds drawn yet.' if not drawn else 'Bonds drawn: ' + ', '.join(drawn) + '.')
    return (f"A board of {len(entry['level']['atoms'])} atoms. Each one carries its symbol and the bonds it still "
            f"needs. {made} {left} bond{'' if left == 1 else 's'} to go.")


def hero_visual(pack, geo):
    entry, counts = played(pack, HERO)
    line, tone = board.status_line(entry, counts)
    svg = board.board_svg(entry, counts, cell=72, label=esc(drawn_label(entry, counts)), geo=geo)
    drawn = (f'<figure class="hero-rock"><div class="rock-head"><p class="formula">{esc(entry["eyebrow"])}</p>'
             f'<p class="rock-name">{esc(entry["title"])}</p></div>{svg}'
             f'<figcaption class="status{" " + tone if tone else ""}">{esc(line)}</figcaption></figure>')
    slot = ('<!-- HERO LOOP SLOT. Add assets/hero.mp4 and assets/hero-poster.jpg, run python3 build.py, and a muted,\n'
            '     autoplaying, playsinline video element with that poster replaces the drawn board below. Until both files\n'
            '     exist nothing here refers to them. -->\n')
    if exists('assets/hero.mp4') and exists('assets/hero-poster.jpg'):
        w, h = jpeg_size('assets/hero-poster.jpg')
        return (slot + '<figure class="hero-rock"><video class="hero-loop" autoplay muted loop playsinline preload="metadata" '
                f'poster="assets/hero-poster.jpg" width="{w}" height="{h}" '
                'aria-label="Lichen being played: bonds drawn between atoms one at a time until the molecule is whole.">'
                '<source src="assets/hero.mp4" type="video/mp4"></video></figure>\n'
                '<script>if(matchMedia("(prefers-reduced-motion: reduce)").matches){var v=document.querySelector(".hero-loop");'
                'v.removeAttribute("autoplay");v.pause();v.controls=true}</script>')
    return slot + drawn


def steps(pack, geo):
    """How it works: three boards, each one the rule it is about. Every caption is the line the game
    itself shows in that state."""
    out = []
    widest = max(pack[s['board']]['level']['width'] for s in STEPS) * 64 + 2 * geo['slabPad']
    for i, s in enumerate(STEPS, 1):
        entry, counts = played(pack, s)
        line, tone = board.status_line(entry, counts)
        svg = board.board_svg(entry, counts, cell=64, label=esc(drawn_label(entry, counts)), geo=geo)
        share = (entry['level']['width'] * 64 + 2 * geo['slabPad']) / widest * 100   # one atom size across the three
        out.append(f'<li class="step"><div class="step-rock" style="--share:{share:.1f}%">{svg}</div>'
                   f'<p class="status{" " + tone if tone else ""}">{esc(line)}</p>'
                   f'<h3><span class="count" aria-hidden="true">{i}</span>{esc(s["title"])}</h3><p>{esc(s["body"])}</p></li>')
    return '<ol class="steps">' + ''.join(out) + '</ol>'


def lost_board(pack, geo):
    entry, counts = played(pack, LOST)
    return board.board_svg(entry, counts, cell=56, geo=geo, label=esc(drawn_label(entry, counts)))


def screens(cfg):
    out = []
    for s in cfg['screens']:
        w, h = png_size(s['file'])
        out.append(f'<figure><img src="{esc(s["file"])}" width="{w}" height="{h}" loading="lazy" decoding="async" '
                   f'alt="{esc(s["alt"])}"><figcaption>{esc(s["caption"])}</figcaption></figure>')
    return ('<!-- SCREENSHOTS. These are the App Store screenshots from the app repo\n'
            '     (appstore/screenshots/final/APP_IPHONE_67). Replace the PNGs in assets/screens in place, update alt\n'
            '     and caption in site.json, then run python3 build.py. -->\n<div class="screens">' + ''.join(out) + '</div>')


def press_slot(title, kind, path, link_text):
    if exists(path):
        state = f'<a href="{path}" download>{esc(link_text)}</a>'
    else:
        state = '<span class="pending">Not posted yet</span>'
    return (f'<li class="slot"><!-- PRESS SLOT: add {path} and rebuild; this line becomes a download link. -->'
            f'<h3>{esc(title)}</h3><p>{esc(kind)}</p><p>{state}</p></li>')


def json_ld(cfg, description):
    data = {
        '@context': 'https://schema.org', '@type': 'VideoGame',
        'name': cfg['store_name'], 'alternateName': cfg['app_name'],
        'description': description, 'url': cfg['site_url'], 'image': cfg['site_url'] + 'assets/og-card.png',
        'downloadUrl': f"https://apps.apple.com/app/id{cfg['app_store_id']}",
        'genre': ['Puzzle', 'Logic puzzle'], 'applicationCategory': 'GameApplication',
        'operatingSystem': cfg['requires'], 'gamePlatform': ['iPhone', 'iPad'], 'playMode': 'SinglePlayer',
        'inLanguage': 'en', 'isAccessibleForFree': True,
        'author': {'@type': 'Organization', 'name': cfg['developer_name']},
        'publisher': {'@type': 'Organization', 'name': cfg['developer_name']},
        'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'USD', 'category': 'free',
                   'description': (f"Free to download. One optional in-app purchase, {cfg['unlock_name']}, bought once, "
                                   'adds field guide boards 16 to 60, the full Daily archive, Steady and Thorny wild '
                                   'boards, all of Study, and keepsake plates. No ads and no subscription.')},
    }
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') + '</script>'


def faq_ld(body):
    """FAQPage data for a page with a <section class="faq">, read from the answers a visitor sees, so the two cannot differ."""
    m = re.search(r'<section class="faq">(.*?)</section>', body, re.S)
    if not m:
        return ''
    plain = lambda s: html.unescape(re.sub(r'<[^>]+>', '', s)).strip()
    pairs = re.findall(r'<h3>(.*?)</h3>\s*<p>(.*?)</p>', m.group(1), re.S)
    data = {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [
        {'@type': 'Question', 'name': plain(q), 'acceptedAnswer': {'@type': 'Answer', 'text': plain(a)}} for q, a in pairs]}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') + '</script>'


def layout(name, meta, body, cfg, tokens):
    base = cfg['base_path'] if name == '404' else ''      # the 404 page is served at any depth
    home = base or './'
    light, dark = board.colours(tokens, 'light'), board.colours(tokens, 'dark')
    canonical = cfg['site_url'] + ('' if name == 'index' else f'{name}.html')
    card = cfg['site_url'] + 'assets/og-card.png'
    card_alt = cfg['card_alt']
    title, desc = esc(meta['title']), esc(meta['description'])
    font = next(f'{n}.{ext}' for n, _ in FONTS[::-1] for ext in ('woff2', 'ttf') if exists(f'assets/fonts/{n}.{ext}'))
    font_type = 'font/woff2' if font.endswith('woff2') else 'font/ttf'
    head = [
        '<!DOCTYPE html>', '<html lang="en">', '<head>', '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
        f'<title>{title}</title>', f'<meta name="description" content="{desc}">',
    ]
    if name == '404':
        head.append('<meta name="robots" content="noindex">')
    else:
        head.append(f'<link rel="canonical" href="{canonical}">')
    head += [
        f'<meta name="apple-itunes-app" content="app-id={cfg["app_store_id"]}">',
        '<meta name="color-scheme" content="light dark">',
        f'<meta name="theme-color" content="{light["rock-000"]}" media="(prefers-color-scheme: light)">',
        f'<meta name="theme-color" content="{dark["rock-000"]}" media="(prefers-color-scheme: dark)">',
        '<meta property="og:type" content="website">', f'<meta property="og:site_name" content="{esc(cfg["app_name"])}">',
        f'<meta property="og:title" content="{title}">', f'<meta property="og:description" content="{desc}">',
        f'<meta property="og:url" content="{canonical}">', f'<meta property="og:image" content="{card}">',
        '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{esc(card_alt)}">',
        '<meta name="twitter:card" content="summary_large_image">', f'<meta name="twitter:title" content="{title}">',
        f'<meta name="twitter:description" content="{desc}">', f'<meta name="twitter:image" content="{card}">',
        f'<meta name="twitter:image:alt" content="{esc(card_alt)}">',
        f'<link rel="icon" href="{base}assets/favicon.svg" type="image/svg+xml">',
        f'<link rel="icon" href="{base}assets/favicon-32.png" sizes="32x32" type="image/png">',
        f'<link rel="apple-touch-icon" href="{base}assets/apple-touch-icon.png" sizes="180x180">',
        f'<link rel="preload" href="{base}assets/fonts/{font}" as="font" type="{font_type}" crossorigin>',
        f'<link rel="stylesheet" href="{base}assets/site.css">',
    ]
    if name == 'index':
        head.append(json_ld(cfg, meta['description']))
    elif faq_ld(body):
        head.append(faq_ld(body))
    head.append('</head>')

    def nav(href, label, page):
        current = ' aria-current="page"' if page == name else ''
        return f'<a href="{href}"{current}>{label}</a>'
    top = (f'<body class="page-{name}">\n<a class="skip" href="#main">Skip to content</a>\n'
           f'<header class="site-head wrap"><a class="brand" href="{home}">{icon_svg(tokens, 32)}{esc(cfg["app_name"])}</a>'
           f'<nav class="site-nav" aria-label="Site">{nav(home + "#play", "Play", "")}'
           f'{nav(base + "support.html", "Support", "support")}{nav(base + "press.html", "Press", "press")}</nav></header>\n'
           '<main id="main">\n')
    mail = esc(cfg['support_email'])
    foot = (
        '</main>\n<footer class="site-foot"><div class="wrap">\n'
        f'<p class="foot-brand">{esc(cfg["app_name"])}<span>{esc(cfg["tagline"])}</span></p>\n'
        f'<nav class="foot-nav" aria-label="Pages">{nav(home, "Home", "index")}{nav(base + "practice-drawing-covalent-bonds.html", "Practice drawing bonds", "practice-drawing-covalent-bonds")}{nav(base + "support.html", "Support", "support")}'
        f'{nav(base + "press.html", "Press", "press")}{nav(base + "privacy-policy.html", "Privacy Policy", "privacy-policy")}'
        f'{nav(base + "terms-of-service.html", "Terms of Service", "terms-of-service")}</nav>\n'
        f'<p>Questions: <a href="mailto:{mail}">{mail}</a></p>\n'
        f'<p class="fine">&copy; {cfg["copyright_year"]} {esc(cfg["developer_name"])}. Apple, iPhone, iPad, Mac, App Store and '
        'Game Center are trademarks of Apple Inc. Structures, formulas and molecular data come from PubChem, a public '
        'database of the US National Library of Medicine. Headings and numerals are set in Bricolage Grotesque, used '
        f'under the <a href="{base}assets/fonts/OFL.txt">SIL Open Font License</a>.</p>\n'
        '</div></footer>\n</body>\n</html>\n')
    return '\n'.join(head) + '\n' + top + body.strip() + '\n' + foot


META = re.compile(r'\A<!--meta\n(.*?)\n-->\n', re.S)


def render(name, ctx, cfg, tokens):
    src = read(f'src/pages/{name}.html')
    m = META.match(src)
    if not m:
        raise SystemExit(f'src/pages/{name}.html needs a <!--meta block')
    meta = dict(line.split(': ', 1) for line in m.group(1).splitlines())
    body = src[m.end():]

    def fill(match):
        key = match.group(1)
        if key not in ctx:
            raise SystemExit(f'src/pages/{name}.html: unknown placeholder {{{{{key}}}}}')
        return ctx[key]
    body = re.sub(r'\{\{([a-z_0-9]+)\}\}', fill, body)
    out = layout(name, meta, body, cfg, tokens)
    if '{{' in out:
        raise SystemExit(f'{name}.html: unresolved placeholder')
    write(f'{name}.html', out)


def build():
    cfg = json.loads(read('site.json'))
    tokens = board.load_tokens()
    geo = board.geometry(tokens)
    pack = json.loads(read('src/bonds.json'))
    board.self_check(pack)       # every reference solution must replay to the hash the Swift engine exported

    write('assets/site.css', tokens_css(tokens) + read('src/site.css'))
    demo = [{'level': e['level'], 'labels': e['labels'], 'names': e['names'], 'eyebrow': e['eyebrow'],
             'title': e['title'], 'lesson': e['lesson'],
             'molecule': {'name': e['molecule']['name'], 'formula': e['molecule']['formula'], 'note': e['molecule']['note']}}
            for e in pack[:DEMO_BOARDS]]
    write('assets/demo.js', read('src/demo/engine.js')
          + f'const LICHEN_BOARDS = {json.dumps(demo, separators=(",", ":"), ensure_ascii=False)};\n'
          + f'const LICHEN_GEO = {json.dumps(geo, separators=(",", ":"))};\n'
          + f'const LICHEN_BOND = {json.dumps(board.METRICS, separators=(",", ":"))};\n' + read('src/demo/ui.js'))
    write('assets/favicon.svg', icon_svg(tokens, standalone=True))

    price = cfg['unlock_price']
    mail = esc(cfg['support_email'])
    first = pack[0]
    ctx = {
        'app_name': esc(cfg['app_name']), 'store_name': esc(cfg['store_name']), 'developer': esc(cfg['developer_name']),
        'support_email': mail, 'mailto': f'<a href="mailto:{mail}">{mail}</a>',
        'site_url': esc(cfg['site_url']), 'site_host': esc(cfg['site_url'].split('://')[1].rstrip('/')),
        'last_updated': long_date(cfg['last_updated']), 'unlock_name': esc(cfg['unlock_name']), 'requires': esc(cfg['requires']),
        'unlock_price_note': f' It costs {esc(price)}.' if price else '',
        'unlock_price_fact': f', {esc(price)}' if price else '',
        'hero_visual': hero_visual(pack, geo), 'steps': steps(pack, geo), 'screens': screens(cfg),
        'store_cta': (f'<a class="primary" href="https://apps.apple.com/app/id{cfg["app_store_id"]}?ct=site-home">'
                      'Download on the App Store</a>'),
        'press_slots': '<ul class="slots">' + ''.join([
            press_slot('App icon', 'PNG, 1024 by 1024', 'assets/press/lichen-icon-1024.png', 'Download the icon'),
            press_slot('Screenshots', 'ZIP of PNGs, iPhone and iPad', 'assets/press/lichen-screenshots.zip', 'Download the screenshots'),
            press_slot('Preview video', 'MP4', 'assets/press/lichen-preview.mp4', 'Download the preview video'),
        ]) + '</ul>',
        'demo_count': str(len(demo)), 'home': cfg['base_path'], 'lost_board': lost_board(pack, geo),
        'tagline': esc(cfg['tagline']), 'at_rest': esc(AT_REST),
        'guide_count': str(cfg['guide_boards']), 'molecule_count': str(cfg['molecule_count']),
        'first_eyebrow': esc(first['eyebrow']), 'first_title': esc(first['title']),
        'made_example': esc(board.made_line(pack[11])), 'made_name': esc(pack[11]['molecule']['name']),
        'made_formula': esc(pack[11]['molecule']['formula']),
    }
    for i, symbol in enumerate(SWATCHES):
        ctx[f'swatch_{i}'] = swatch(symbol)
    for name in PAGES:
        render(name, ctx, cfg, tokens)

    urls = ''.join(f"<url><loc>{cfg['site_url']}{'' if n == 'index' else n + '.html'}</loc>"
                   f"<lastmod>{cfg['pages_updated']}</lastmod></url>\n" for n in PAGES if n != '404')
    write('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n'
          f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n')
    write('robots.txt', f"User-agent: *\nAllow: /\n\nSitemap: {cfg['site_url']}sitemap.xml\n")
    write('.nojekyll', '')
    print('built', ', '.join(f'{n}.html' for n in PAGES))


if __name__ == '__main__':
    if '--sync' in sys.argv:
        sync()
    build()
