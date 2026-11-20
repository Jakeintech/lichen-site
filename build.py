#!/usr/bin/env python3
"""Builds the Lichen site into this folder. Standard library only.

    python3 build.py            pages, CSS, the demo script, favicon.svg, sitemap.xml, robots.txt
    python3 build.py --sync     first refresh the vendored inputs from the app repo (../Lichen)
    python3 tools/art.py        redraw the PNGs (share card, favicon, touch icon); needs Pillow
    python3 tools/check.py      links, markup and copy rules (see its docstring)

Edit, then rebuild:
    site.json            names, URLs, the support address, the unlock price (one place), screenshots
    src/pages/*.html     page copy
    src/site.css         styles; colours come from design/tokens.json and are never typed there
    src/demo/ui.js       the embedded demo (engine.js is a verbatim copy of the app's web twin)

Slots that fill themselves once the file exists (then rebuild):
    assets/hero.mp4 + assets/hero-poster.jpg    the hero loop replaces the drawn slab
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
import rock  # noqa: E402

APP_REPO = ROOT.parent / 'Lichen'
# Rock names as the game shows them (Narration.levelNames, mirrored in the web twin).
ROCK_NAMES = ['First ring', 'All or nothing', 'Three on a slab', 'Pebble', 'Open ground', 'Crowded', 'Narrow shelf',
              'Two patches', 'Split stone', 'Diamond', 'Creeping crust', 'Five species', 'Tall face', 'Thicket', 'Old growth']
DEMO_ROCKS = [1, 2, 3]           # field guide rocks playable on the page
HERO = {'rock': 13, 'taps': 5, 'held': 1}   # the drawn hero slab: rock, taps of its reference solution, colony held
PAGES = ['index', 'support', 'press', 'privacy-policy', 'terms-of-service', '404']
FONTS = [('BricolageGrotesque-Bold', 700), ('BricolageGrotesque-ExtraBold', 800)]
SYSTEM_SANS = '-apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif'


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
    """Copies the design tokens, the web twin's engine, the rocks used here and the store description.
    Reads one field of listing.json and nothing else from it: its review contact block stays private."""
    if not APP_REPO.is_dir():
        raise SystemExit(f'--sync needs the app repo at {APP_REPO}')
    (ROOT / 'design' / 'tokens.json').write_bytes((APP_REPO / 'design-system/project/tokens.json').read_bytes())
    (ROOT / 'src/demo/engine.js').write_bytes((APP_REPO / 'web/src/engine.js').read_bytes())
    campaign = json.loads((APP_REPO / 'web/pack.json').read_text())['campaign']

    def entry(n):
        e = campaign[n - 1]
        return {'number': n, 'name': ROCK_NAMES[n - 1], 'level': e['level'], 'solution': e['solution'], 'hash': e['hash']}
    rocks = {'_comment': 'Vendored from the app repo (web/pack.json) by build.py --sync. Do not edit by hand.',
             'demo': [entry(n) for n in DEMO_ROCKS],
             'hero': dict(entry(HERO['rock']), taps=HERO['taps'], held=HERO['held'])}
    write('src/rocks.json', json.dumps(rocks, indent=1) + '\n')
    listing = json.loads((APP_REPO / 'appstore/listing.json').read_text())
    write('src/store-description.txt', listing['versionLocalization']['en-US']['description'].strip() + '\n')
    print('synced tokens, engine, rocks and store description from', APP_REPO)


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
    return f'{d} {months[m - 1]} {y}'


def esc(s):
    return html.escape(str(s), quote=True)


GLYPHS = [  # the six species glyphs at 12px, as in the game's colony chips
    '<circle cx="6" cy="6" r="3.2" class="f-{d}"/>',
    '<circle cx="6" cy="6" r="3.4" fill="none" stroke-width="2" class="s-{d}"/>',
    '<path d="M6 1.8 10.6 10H1.4Z" class="f-{d}"/>',
    '<rect x="2.4" y="2.4" width="7.2" height="7.2" class="f-{d}"/>',
    '<path d="M6 1 11 6 6 11 1 6Z" class="f-{d}"/>',
    '<path d="M6 1.5v9M1.5 6h9" fill="none" stroke-width="2.4" class="s-{d}"/>',
]


def swatch(k):
    """A species swatch: body colour with the species glyph in its deep tone."""
    sp = rock.SPECIES[k]
    glyph = GLYPHS[k].format(d=f'{sp}-deep')
    return (f'<svg class="swatch" viewBox="0 0 20 20" width="28" height="28" aria-hidden="true">'
            f'<rect width="20" height="20" rx="6" class="f-{sp}"/><g transform="translate(4 4)">{glyph}</g></svg>')


def icon_svg(tokens, size=None, standalone=False):
    """Stand-in icon: three bridged sulphur cells in an L, a rust cell beside it, an ink badge with a 1 on
    the corner cell. As a standalone file it carries its own colours for both themes."""
    geo = rock.geometry(tokens)
    cell, m = 26.0, 6.0
    pad, rad = cell * geo['inset'], cell * geo['radius']
    tile = cell - 2 * pad
    n = rock._n
    X = lambda c: m + c * cell
    r = lambda cls, x, y, w, h, rx=0: (f'<rect class="{cls}" x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}"'
                                       + (f' rx="{n(rx)}"' if rx else '') + '/>')
    parts = [r('i-ground', 0, 0, 64, 64, 14 if standalone else 0)]
    parts.append(r('i-sulphur', X(0) + pad, X(0) + cell - pad - rad, tile, 2 * (pad + rad)))        # bridge down
    parts.append(r('i-sulphur', X(0) + cell - pad - rad, X(1) + pad, 2 * (pad + rad), tile))        # bridge across
    for cx, cy in ((0, 0), (0, 1), (1, 1)):
        parts.append(r('i-sulphur', X(cx) + pad, X(cy) + pad, tile, tile, rad))
    parts.append(r('i-rust', X(1) + pad, X(0) + pad, tile, tile, rad))
    bx, by, R = X(0) + cell / 2, X(1) + cell / 2, cell * geo['badge']
    parts.append(f'<circle class="i-ink" cx="{n(bx)}" cy="{n(by)}" r="{n(R)}"/>')
    h = R * 1.06  # a drawn numeral 1, so the file needs no font
    parts.append(f'<path class="i-num" d="M{n(bx - h * .36)} {n(by - h * .2)}L{n(bx + h * .06)} {n(by - h * .5)}'
                 f'H{n(bx + h * .3)}V{n(by + h * .5)}H{n(bx - h * .02)}V{n(by - h * .16)}L{n(bx - h * .24)} {n(by + h * .02)}Z"/>')
    if not standalone:
        css_cls = {'i-ground': 'f-rock-000', 'i-sulphur': 'f-sulphur', 'i-rust': 'f-rust', 'i-ink': 'f-ink', 'i-num': 'f-rock-100'}
        body = ''.join(parts)
        for a, b in css_cls.items():
            body = body.replace(f'class="{a}"', f'class="{b}"')
        return f'<svg class="brand-mark" viewBox="0 0 64 64" width="{size}" height="{size}" aria-hidden="true">{body}</svg>'
    names = {'i-ground': 'rock-000', 'i-sulphur': 'sulphur', 'i-rust': 'rust', 'i-ink': 'ink', 'i-num': 'rock-100'}
    rule = lambda theme: ''.join(f'.{c}{{fill:{rock.colours(tokens, theme)[t]}}}' for c, t in names.items())
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            f'<style>{rule("light")}@media (prefers-color-scheme:dark){{{rule("dark")}}}</style>{"".join(parts)}</svg>\n')


# ---- page pieces ------------------------------------------------------------------------------

def hero_visual(rocks, geo):
    e = rocks['hero']
    owner = rock.play(e['level'], e['solution'][:e['taps']])
    line, over = rock.preview_line(e['level'], owner, e['held'])
    label = (f"Rock {e['number']} of the field guide, {e['name']}, part grown. {rock.NAMES[e['held']]} is held "
             'and its next ring is drawn with dashed outlines.')
    slab = rock.slab_svg(e['level'], owner, preview=e['held'], cell=64, label=esc(label), geo=geo)
    drawn = (f'<figure class="hero-rock">{slab}'
             f'<figcaption class="status{" over" if over else ""}">{esc(line)}</figcaption></figure>')
    slot = ('<!-- HERO LOOP SLOT. Add assets/hero.mp4 and assets/hero-poster.jpg, run python3 build.py, and a muted,\n'
            '     autoplaying, playsinline video element with that poster replaces the drawn slab below. Until both files\n'
            '     exist nothing here refers to them. -->\n')
    if exists('assets/hero.mp4') and exists('assets/hero-poster.jpg'):
        w, h = jpeg_size('assets/hero-poster.jpg')
        return (slot + '<figure class="hero-rock"><video class="hero-loop" autoplay muted loop playsinline preload="metadata" '
                f'poster="assets/hero-poster.jpg" width="{w}" height="{h}" '
                'aria-label="Lichen being played: colonies spread one ring at a time until the rock is covered.">'
                '<source src="assets/hero.mp4" type="video/mp4"></video></figure>\n'
                '<script>if(matchMedia("(prefers-reduced-motion: reduce)").matches){var v=document.querySelector(".hero-loop");'
                'v.removeAttribute("autoplay");v.pause();v.controls=true}</script>')
    return slot + drawn


def steps(rocks, geo):
    """How it grows, told on rock 2 with the status lines the game itself would show."""
    e = rocks['demo'][1]
    told = [
        (0, 'Tap a colony',
         'It spreads one ring into every empty cell it touches. The number on its seed drops by the cells it took.'),
        (2, 'End at exactly its number',
         'A ring is all or nothing. Here Sulphur needs 1 cell and its next ring holds 3, so growing now would overgrow it.'),
        (3, 'Let a neighbour go first',
         'Colonies block each other. Rust grows one ring and takes two of those cells. Sulphur\'s ring is now 1 cell, and it fits.'),
    ]
    out = []
    for i, (taps, title, body) in enumerate(told, 1):
        owner = rock.play(e['level'], e['solution'][:taps])
        line, over = rock.preview_line(e['level'], owner, 0)
        label = f"Rock {e['number']}, {e['name']}, after {taps} taps, with Sulphur held. {line}"
        slab = rock.slab_svg(e['level'], owner, preview=0, cell=64, label=esc(label), geo=geo)
        out.append(f'<li class="step">{slab}<p class="status{" over" if over else ""}">{esc(line)}</p>'
                   f'<h3><span class="count" aria-hidden="true">{i}</span>{esc(title)}</h3><p>{esc(body)}</p></li>')
    return '<ol class="steps">' + ''.join(out) + '</ol>'


def screens(cfg):
    out = []
    for s in cfg['screens']:
        w, h = png_size(s['file'])
        out.append(f'<figure><img src="{esc(s["file"])}" width="{w}" height="{h}" loading="lazy" decoding="async" '
                   f'alt="{esc(s["alt"])}"><figcaption>{esc(s["caption"])}</figcaption></figure>')
    return ('<!-- SCREENSHOTS. Replace assets/screens/01.png, 02.png and 03.png in place, update alt and caption in\n'
            '     site.json, then run python3 build.py. -->\n<div class="screens">' + ''.join(out) + '</div>')


def press_slot(title, kind, path, link_text):
    if exists(path):
        state = f'<a href="{path}" download>{esc(link_text)}</a>'
    else:
        state = '<span class="pending">Available at launch</span>'
    return (f'<li class="slot"><!-- PRESS SLOT: add {path} and rebuild; this line becomes a download link. -->'
            f'<h3>{esc(title)}</h3><p>{esc(kind)}</p><p>{state}</p></li>')


def store_description_html():
    """The App Store description as paragraphs; lines in capitals are its own subheadings."""
    out = []
    for block in read('src/store-description.txt').strip().split('\n\n'):
        lines = block.split('\n')
        if lines[0].isupper():
            out.append(f'<p><strong>{esc(lines[0].capitalize())}</strong></p>')
            lines = lines[1:]
        if lines:
            out.append('<p>' + '<br>'.join(esc(l) for l in lines) + '</p>')
    return '\n'.join(out)


def json_ld(cfg, description):
    data = {
        '@context': 'https://schema.org', '@type': 'VideoGame',
        'name': cfg['app_name'], 'alternateName': cfg['store_name'],
        'description': description, 'url': cfg['site_url'], 'image': cfg['site_url'] + 'assets/og-card.png',
        'genre': ['Puzzle', 'Logic puzzle'], 'applicationCategory': 'GameApplication',
        'operatingSystem': cfg['requires'], 'gamePlatform': ['iPhone', 'iPad'], 'playMode': 'SinglePlayer',
        'inLanguage': 'en', 'isAccessibleForFree': True,
        'author': {'@type': 'Organization', 'name': cfg['developer_name']},
        'publisher': {'@type': 'Organization', 'name': cfg['developer_name']},
        'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'USD', 'category': 'free',
                   'description': (f"Free to download. One optional in-app purchase, {cfg['unlock_name']}, bought once, "
                                   'adds field guide rocks 16 to 60, the Daily archive, and Steady and Thorny wild rocks. '
                                   'No ads and no subscription.')},
    }
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') + '</script>'


def layout(name, meta, body, cfg, tokens):
    base = cfg['base_path'] if name == '404' else ''      # the 404 page is served at any depth
    home = base or './'
    light, dark = rock.colours(tokens, 'light'), rock.colours(tokens, 'dark')
    canonical = cfg['site_url'] + ('' if name == 'index' else f'{name}.html')
    card = cfg['site_url'] + 'assets/og-card.png'
    card_alt = 'A slab of rock with colonies of lichen part grown across it, beside the name Lichen.'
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
        f'<!-- AT RELEASE: Smart App Banner. Move the next line out of this comment.\n'
        f'     <meta name="apple-itunes-app" content="app-id={cfg["app_store_id"]}">\n-->',
        '<meta name="color-scheme" content="light dark">',
        f'<meta name="theme-color" content="{light["rock-000"]}" media="(prefers-color-scheme: light)">',
        f'<meta name="theme-color" content="{dark["rock-000"]}" media="(prefers-color-scheme: dark)">',
        '<meta property="og:type" content="website">', f'<meta property="og:site_name" content="{esc(cfg["app_name"])}">',
        f'<meta property="og:title" content="{title}">', f'<meta property="og:description" content="{desc}">',
        f'<meta property="og:url" content="{canonical}">', f'<meta property="og:image" content="{card}">',
        '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{card_alt}">',
        '<meta name="twitter:card" content="summary_large_image">', f'<meta name="twitter:title" content="{title}">',
        f'<meta name="twitter:description" content="{desc}">', f'<meta name="twitter:image" content="{card}">',
        f'<meta name="twitter:image:alt" content="{card_alt}">',
        f'<link rel="icon" href="{base}assets/favicon.svg" type="image/svg+xml">',
        f'<link rel="icon" href="{base}assets/favicon-32.png" sizes="32x32" type="image/png">',
        f'<link rel="apple-touch-icon" href="{base}assets/apple-touch-icon.png" sizes="180x180">',
        f'<link rel="preload" href="{base}assets/fonts/{font}" as="font" type="{font_type}" crossorigin>',
        f'<link rel="stylesheet" href="{base}assets/site.css">',
    ]
    if name == 'index':
        head.append(json_ld(cfg, meta['description']))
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
        f'<p class="foot-brand">{esc(cfg["app_name"])}<span>One ring at a time.</span></p>\n'
        f'<nav class="foot-nav" aria-label="Pages">{nav(home, "Home", "index")}{nav(base + "support.html", "Support", "support")}'
        f'{nav(base + "press.html", "Press", "press")}{nav(base + "privacy-policy.html", "Privacy Policy", "privacy-policy")}'
        f'{nav(base + "terms-of-service.html", "Terms of Service", "terms-of-service")}</nav>\n'
        f'<p>Questions: <a href="mailto:{mail}">{mail}</a></p>\n'
        f'<p class="fine">&copy; {cfg["copyright_year"]} {esc(cfg["developer_name"])}. Apple, iPhone, iPad, Mac, App Store and '
        'Game Center are trademarks of Apple Inc. Headings and numerals are set in Bricolage Grotesque, used under the '
        f'<a href="{base}assets/fonts/OFL.txt">SIL Open Font License</a>.</p>\n'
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
    tokens = rock.load_tokens()
    geo = rock.geometry(tokens)
    rocks = json.loads(read('src/rocks.json'))
    rock.self_check(rocks['demo'] + [rocks['hero']])

    write('assets/site.css', tokens_css(tokens) + read('src/site.css'))
    demo = [{'name': e['name'], 'level': e['level']} for e in rocks['demo']]
    write('assets/demo.js', read('src/demo/engine.js')
          + f'const LICHEN_ROCKS = {json.dumps(demo, separators=(",", ":"))};\n'
          + f'const LICHEN_GEO = {json.dumps(geo, separators=(",", ":"))};\n' + read('src/demo/ui.js'))
    write('assets/favicon.svg', icon_svg(tokens, standalone=True))

    price = cfg['unlock_price']
    mail = esc(cfg['support_email'])
    ctx = {
        'app_name': esc(cfg['app_name']), 'store_name': esc(cfg['store_name']), 'developer': esc(cfg['developer_name']),
        'support_email': mail, 'mailto': f'<a href="mailto:{mail}">{mail}</a>',
        'site_url': esc(cfg['site_url']), 'site_host': esc(cfg['site_url'].split('://')[1].rstrip('/')),
        'last_updated': long_date(cfg['last_updated']), 'unlock_name': esc(cfg['unlock_name']), 'requires': esc(cfg['requires']),
        'unlock_price_note': f' It costs {esc(price)}.' if price else '',
        'unlock_price_fact': f', {esc(price)}' if price else '',
        'hero_visual': hero_visual(rocks, geo), 'steps': steps(rocks, geo), 'screens': screens(cfg),
        'store_cta': ('<!-- AT RELEASE: replace this paragraph with Apple\'s official App Store badge, unaltered, linked to\n'
                      f'     https://apps.apple.com/app/id{cfg["app_store_id"]} -->\n'
                      '<p class="soon">Coming soon to the App Store</p>'),
        'store_description': store_description_html(),
        'press_slots': '<ul class="slots">' + ''.join([
            press_slot('App icon', 'PNG, 1024 by 1024', 'assets/press/lichen-icon-1024.png', 'Download the icon'),
            press_slot('Screenshots', 'ZIP of PNGs, iPhone and iPad', 'assets/press/lichen-screenshots.zip', 'Download the screenshots'),
            press_slot('Preview video', 'MP4', 'assets/press/lichen-preview.mp4', 'Download the preview video'),
        ]) + '</ul>',
        'demo_count': str(len(demo)), 'home': cfg['base_path'],
        'lost_slab': rock.slab_svg({'width': 2, 'height': 2, 'walls': [0, 1, 2, 3], 'colonies': []}, [rock.WALL] * 4,
                                   cell=64, label='Four cells of bare rock.', geo=geo),
    }
    for i in range(6):
        ctx[f'swatch_{i}'] = swatch(i)
    for name in PAGES:
        render(name, ctx, cfg, tokens)

    urls = ''.join(f"<url><loc>{cfg['site_url']}{'' if n == 'index' else n + '.html'}</loc>"
                   f"<lastmod>{cfg['last_updated']}</lastmod></url>\n" for n in PAGES if n != '404')
    write('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n'
          f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n')
    write('robots.txt', f"User-agent: *\nAllow: /\n\nSitemap: {cfg['site_url']}sitemap.xml\n")
    write('.nojekyll', '')
    print('built', ', '.join(f'{n}.html' for n in PAGES))


if __name__ == '__main__':
    if '--sync' in sys.argv:
        sync()
    build()
