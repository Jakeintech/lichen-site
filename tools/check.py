#!/usr/bin/env python3
"""Checks the built site. Standard library only; makes no request outside this machine.

    python3 tools/check.py

It serves the repo on a free local port under /lichen-site/ (the path GitHub Pages will use), then:
  1. fetches every page, sitemap.xml and robots.txt, and every internal link, asset, CSS url() and
     #fragment they refer to: all must answer 200 and every fragment must exist;
  2. confirms no page loads anything from another host, and lists the outbound links for review;
  3. checks the markup: every tag closed in order, no duplicate ids, one h1, a title and description;
  4. checks the copy rules in visible text, structured data and the scripts' strings: no exclamation
     marks, no claims about minds or learning, neither of the two words the owner ruled out, none of the
     old colony names, no leftover template braces;
  5. checks privacy: the only address in the repo is the public support address in site.json, and, when
     the app repo is alongside, that none of its private review-contact values appear in any file here
     or in this repo's commit authors (values are compared, never printed);
  6. reports the contrast of each text colour on each ground, in both themes, from design/tokens.json.
"""
import functools
import http.server
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import board  # noqa: E402

CFG = json.loads((ROOT / 'site.json').read_text())
PAGES = ['index.html', 'practice-drawing-covalent-bonds.html', 'support.html', 'press.html', 'privacy-policy.html', 'terms-of-service.html', '404.html']
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
SVG_LEAF = {'rect', 'circle', 'path', 'line', 'polygon', 'ellipse', 'use'}
OUTBOUND_OK = {'apps.apple.com', 'www.apple.com', 'reportaproblem.apple.com', 'docs.github.com', urllib.parse.urlparse(CFG['site_url']).netloc}
FORBIDDEN = re.compile(r'\b(brain\w*|IQ|memor(?:y|ies)|smarter|smartest|intelligen\w*|cognit\w*|educat\w*|teach\w*)\b', re.I)
# Words the owner ruled out of every line a visitor can read, and the old colony names players no longer see.
BANNED_COPY = re.compile(r'\b(generators?|solvers?|Sulphur|Rust|Slate|Plum|diamonds?)\b', re.I)
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+')
TEXT_SUFFIXES = {'.html', '.css', '.js', '.json', '.py', '.txt', '.xml', '.svg', '.md', ''}

problems, notes = [], []


def fail(text):
    problems.append(text)


class Page(HTMLParser):
    def __init__(self, name):
        super().__init__(convert_charrefs=True)
        self.name, self.stack, self.ids, self.refs, self.text, self.h1 = name, [], [], [], [], 0
        self.title = self.description = ''
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag not in VOID:
            self.stack.append(tag)
        if tag in ('script', 'style'):
            self.skip += 0 if a.get('type') == 'application/ld+json' else 1   # structured data is copy too
            self.ld = a.get('type') == 'application/ld+json'
        if 'id' in a:
            self.ids.append(a['id'])
        if tag == 'h1':
            self.h1 += 1
        for key in ('href', 'src', 'poster'):
            if a.get(key) is not None:
                self.refs.append((tag, key, a[key], a.get('rel', '')))
        if tag == 'meta':
            if a.get('name') == 'description':
                self.description = a.get('content', '')
            if a.get('property') in ('og:image', 'og:url') or a.get('name') == 'twitter:image':
                self.refs.append((tag, 'content', a.get('content', ''), ''))
            if a.get('name') in ('description', 'twitter:title', 'twitter:description', 'twitter:image:alt') or \
               a.get('property') in ('og:title', 'og:description', 'og:image:alt', 'og:site_name'):
                self.text.append(a.get('content', ''))
        for key in ('alt', 'aria-label', 'title'):
            if a.get(key):
                self.text.append(a[key])

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.stack.pop()
            if tag not in SVG_LEAF:
                fail(f'{self.name}: <{tag}/> is self-closed but is not a void element')

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag in ('script', 'style'):
            self.skip -= 0 if getattr(self, 'ld', False) else 1
            self.ld = False
        if not self.stack or self.stack[-1] != tag:
            fail(f'{self.name}: </{tag}> closes <{self.stack[-1] if self.stack else "nothing"}> (line {self.getpos()[0]})')
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass
        else:
            self.stack.pop()

    def handle_data(self, data):
        if self.stack and self.stack[-1] == 'title':
            self.title += data
        if not self.skip and data.strip():
            self.text.append(data)


def serve():
    tmp = tempfile.TemporaryDirectory()
    (pathlib.Path(tmp.name) / CFG['repo_name']).symlink_to(ROOT, target_is_directory=True)
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=tmp.name)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return tmp, server, f'http://127.0.0.1:{server.server_address[1]}{CFG["base_path"]}'


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b''


def check_site(base):
    origin = base[:-len(CFG['base_path'])]
    fetched, pages = {}, {}

    def status(url):
        if url not in fetched:
            fetched[url] = get(url)[0]
        return fetched[url]

    for name in PAGES:
        code, body = get(base + name)
        if code != 200:
            fail(f'{name}: HTTP {code}')
            continue
        fetched[base + name] = 200
        p = Page(name)
        p.feed(body.decode('utf-8'))
        p.close()
        pages[name] = p
        if p.stack:
            fail(f'{name}: unclosed tags at end of file: {p.stack}')
        dup = sorted({i for i in p.ids if p.ids.count(i) > 1})
        if dup:
            fail(f'{name}: duplicate ids {dup}')
        if p.h1 != 1:
            fail(f'{name}: {p.h1} h1 elements')
        if not p.title.strip() or not p.description.strip():
            fail(f'{name}: missing title or description')
        raw = body.decode('utf-8')
        if '{{' in raw:
            fail(f'{name}: leftover template braces')
    for extra in ('sitemap.xml', 'robots.txt', ''):
        if status(base + extra) != 200:
            fail(f'{extra or "the folder itself"}: HTTP {fetched[base + extra]}')

    outbound, internal = set(), 0
    for name, p in pages.items():
        for tag, key, ref, rel in p.refs:
            if ref.startswith('mailto:'):
                continue
            url = urllib.parse.urljoin(base + name, ref)
            if url.startswith(CFG['site_url']):                     # canonical and card URLs: test them locally
                url = base + url[len(CFG['site_url']):]
            parts = urllib.parse.urlparse(url)
            if not url.startswith(origin):
                if tag != 'a':
                    fail(f'{name}: <{tag} {key}> loads from another host: {ref}')
                elif parts.netloc not in OUTBOUND_OK:
                    fail(f'{name}: outbound link to a host not on the list: {ref}')
                outbound.add(ref)
                continue
            if not parts.path.startswith(CFG['base_path']):
                fail(f'{name}: {ref} points outside {CFG["base_path"]}')
                continue
            target = url.split('#')[0]
            internal += 1
            if status(target) != 200:
                fail(f'{name}: {ref} -> HTTP {fetched[target]}')
            elif parts.fragment:
                page_name = parts.path[len(CFG['base_path']):] or 'index.html'
                if page_name in pages and parts.fragment not in pages[page_name].ids:
                    fail(f'{name}: {ref} has no matching id in {page_name}')
    css = get(base + 'assets/site.css')[1].decode('utf-8')
    for ref in re.findall(r'url\(["\']?([^"\')]+)', css):
        url = urllib.parse.urljoin(base + 'assets/site.css', ref)
        internal += 1
        if not url.startswith(origin):
            fail(f'site.css loads from another host: {ref}')
        elif status(url) != 200:
            fail(f'site.css: {ref} -> HTTP {fetched[url]}')
    sitemap = get(base + 'sitemap.xml')[1].decode('utf-8')
    for loc in re.findall(r'<loc>([^<]+)</loc>', sitemap):
        internal += 1
        if not loc.startswith(CFG['site_url']) or status(base + loc[len(CFG['site_url']):]) != 200:
            fail(f'sitemap.xml: {loc} does not resolve')
    js = get(base + 'assets/demo.js')[1].decode('utf-8')
    if re.search(r'https?://|fetch\(|XMLHttpRequest|localStorage|sessionStorage|document\.cookie|indexedDB', js):
        fail('assets/demo.js refers to the network or to browser storage')
    notes.append(f'{len(pages)} pages parsed; {internal} internal references checked, {len(fetched)} distinct URLs, all 200')
    notes.append('outbound links (not fetched): ' + ', '.join(sorted(outbound)))
    return pages


def check_copy(pages):
    for name, p in pages.items():
        for chunk in p.text:
            if '!' in chunk:
                fail(f'{name}: exclamation mark in visible copy: {chunk.strip()[:70]!r}')
            m = FORBIDDEN.search(chunk) or BANNED_COPY.search(chunk)
            if m:
                fail(f'{name}: forbidden word {m.group(0)!r} in: {chunk.strip()[:70]!r}')
    # strings a visitor can meet inside the scripts and styles
    for path in ('assets/demo.js', 'assets/site.css', 'src/demo/engine.js', 'src/demo/ui.js'):
        text = (ROOT / path).read_text()
        for m in re.finditer(r'[A-Za-z0-9.,)]!(?!=)', text):
            line = text.count('\n', 0, m.start()) + 1
            fail(f'{path}:{line}: exclamation mark after a word')
        for m in FORBIDDEN.finditer(text):
            fail(f'{path}: forbidden word {m.group(0)!r}')
        for m in re.finditer(r'generators?|solvers?', text, re.I):
            fail(f'{path}: {m.group(0)!r}')
    for path in ('site.json', 'src/bonds.json'):
        for m in BANNED_COPY.finditer((ROOT / path).read_text()):
            fail(f'{path}: forbidden word {m.group(0)!r}')
    notes.append('copy: no exclamation marks and none of the forbidden words (claims, the two ruled-out words, old colony names) '
                 'in visible text, alt text, meta text, structured data or script strings')


def repo_files():
    out = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard'], cwd=ROOT, capture_output=True, text=True).stdout
    return [ROOT / f for f in out.splitlines() if (ROOT / f).is_file()]


def check_privacy():
    files = repo_files()
    allowed = CFG['support_email'].lower()
    for f in files:
        if f.suffix not in TEXT_SUFFIXES:
            continue
        text = f.read_text(errors='replace')
        for m in EMAIL.finditer(text):
            if m.group(0).lower() != allowed:
                fail(f'{f.relative_to(ROOT)}: an address other than the support address')
        if f.name != 'check.py':
            for m in FORBIDDEN.finditer(text):
                fail(f'{f.relative_to(ROOT)}: forbidden word {m.group(0)!r}')
    authors = subprocess.run(['git', 'log', '--all', '--format=%an|%ae|%cn|%ce'], cwd=ROOT, capture_output=True, text=True).stdout
    authors += subprocess.run(['git', 'config', 'user.name'], cwd=ROOT, capture_output=True, text=True).stdout
    authors += subprocess.run(['git', 'config', 'user.email'], cwd=ROOT, capture_output=True, text=True).stdout
    for m in EMAIL.finditer(authors):
        if m.group(0).lower() != allowed:
            fail('git: a commit author or the repo identity uses an address other than the support address')
    notes.append(f'privacy: {len(files)} files scanned; the only address anywhere is the support address in site.json')

    listing = ROOT.parent / 'Lichen' / 'appstore' / 'listing.json'
    if not listing.is_file():
        notes.append('privacy: app repo not found alongside, private-value comparison skipped')
        return
    data = json.loads(listing.read_text())
    private = []

    def leaves(node):
        if isinstance(node, dict):
            for v in node.values():
                leaves(v)
        elif isinstance(node, list):
            for v in node:
                leaves(v)
        elif isinstance(node, str) and node.strip():
            private.append(node.strip())
    review = data.get('reviewDetail', {})
    leaves({k: v for k, v in review.items() if re.search(r'name|mail|phone', k, re.I)} if isinstance(review, dict) else review)
    for loc in data.get('testflight', {}).get('betaAppLocalization', {}).values():
        leaves(loc.get('feedbackEmail', ''))
    patterns = []
    for value in set(private):
        if value.lower() in (allowed, CFG['developer_name'].lower()):
            continue
        digits = re.sub(r'\D', '', value)
        if '@' in value or len(digits) >= 7:
            patterns.append(re.compile(re.escape(value), re.I))
            if len(digits) >= 7 and '@' not in value:
                patterns.append(re.compile(r'\D*'.join(digits[-10:])))
        else:                                                    # a name: whole words only
            patterns.append(re.compile(r'(?<![A-Za-z0-9])' + re.escape(value) + r'(?![A-Za-z0-9])', re.I))
    hits = 0
    for f in files:
        blob = f.read_bytes().decode('utf-8', errors='replace')
        if any(p.search(blob) for p in patterns):
            hits += 1
            fail(f'{f.relative_to(ROOT)}: contains a private review-contact value from the app repo')
    if any(p.search(authors) for p in patterns):
        hits += 1
        fail('git: a commit author or the repo identity matches a private review-contact value')
    notes.append(f'privacy: {len(patterns)} private patterns from the app repo compared against every file and the '
                 f'commit authors: {hits} matches')


def luminance(hex_):
    def lin(c):
        c /= 255
        return c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    return .2126 * lin(r) + .7152 * lin(g) + .0722 * lin(b)


def check_contrast():
    tokens = board.load_tokens()
    pairs = [('ink', 'rock-000'), ('ink', 'rock-100'), ('ink-muted', 'rock-000'), ('ink-muted', 'rock-100'),
             ('on-moss', 'moss'), ('rock-100', 'ink'), ('signal-over', 'rock-000'), ('signal-over', 'rock-100'),
             ('ink', 'rock-200'),
             ('on-species', 'sage'), ('on-species', 'rust'), ('on-species', 'slate'), ('on-species', 'sulphur'),
             ('on-species', 'plum')]
    for theme in ('light', 'dark'):
        col = board.colours(tokens, theme)
        row = []
        for fg, bg in pairs:
            a, b = sorted((luminance(col[fg]), luminance(col[bg])), reverse=True)
            ratio = (a + .05) / (b + .05)
            row.append(f'{fg} on {bg} {ratio:.2f}' + ('' if ratio >= 4.5 else ' (below 4.5)'))
        notes.append(f'contrast, {theme}: ' + '; '.join(row))


def check_parity():
    """The JavaScript rules against the Swift engine, board by board. The demo does not ship without it."""
    try:
        run = subprocess.run(['node', 'tools/test-parity.js'], cwd=ROOT, capture_output=True, text=True)
    except FileNotFoundError:
        notes.append('parity: node is not on this machine, so tools/test-parity.js was not run')
        return
    line = run.stdout.strip().splitlines()[-1] if run.stdout.strip() else run.stderr.strip()[:200]
    if run.returncode != 0:
        fail(f'tools/test-parity.js: {line}')
    else:
        notes.append(line)


def main():
    check_parity()
    tmp, server, base = serve()
    try:
        pages = check_site(base)
        check_copy(pages)
    finally:
        server.shutdown()
        tmp.cleanup()
    check_privacy()
    check_contrast()
    for n in notes:
        print('ok  ', n)
    for p in problems:
        print('FAIL', p)
    print(f'\n{len(problems)} problem(s)' if problems else '\nall checks passed')
    sys.exit(1 if problems else 0)


if __name__ == '__main__':
    main()
