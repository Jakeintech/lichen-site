// Drives the built site in a real browser: makes the embedded compounds through real clicks and taps,
// measures the layout, watches every request, and captures screenshots to look at.
//
//   python3 -m http.server 8000            (in the folder that CONTAINS lichen-site, so paths match Pages)
//   node tools/shots.js http://127.0.0.1:8000/lichen-site/ /tmp/lichen-shots
//
// Needs the `playwright` package (set NODE_PATH to a node_modules that has it). Uses the installed
// Google Chrome when PLAYWRIGHT_CHANNEL=chrome, otherwise Playwright's own Chromium.
const { chromium } = require('playwright');
const path = require('path');
const rocks = require(path.resolve(__dirname, '../src/rocks.json')).rocks;

(async () => {
  const base = process.argv[2], out = process.argv[3];
  if (!base || !out) { console.error('usage: node tools/shots.js <base url ending in /> <output folder>'); process.exit(2); }
  const origin = new URL(base).origin;
  const browser = await chromium.launch(process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {});
  const problems = [];
  const note = (ok, text) => { console.log((ok ? 'ok   ' : 'FAIL ') + text); if (!ok) problems.push(text); };

  async function open(width, scheme, page_, opts = {}) {
    const ctx = await browser.newContext({ viewport: { width, height: width < 600 ? 844 : 900 }, colorScheme: scheme,
      deviceScaleFactor: width < 600 ? 2 : 1, hasTouch: width < 600, isMobile: width < 600, ...opts });
    const page = await ctx.newPage();
    page.on('pageerror', e => problems.push(`${page_}: page error ${e}`));
    page.on('console', m => m.type() === 'error' && problems.push(`${page_}: console error ${m.text()}`));
    page.on('request', r => { if (!r.url().startsWith(origin) && !r.url().startsWith('data:')) problems.push(`${page_}: request left the site: ${r.url()}`); });
    page.on('response', r => { if (r.status() >= 400) problems.push(`${page_}: ${r.status()} ${r.url()}`); });
    await page.goto(base + page_, { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    // walk the page once so lazy pictures load before a full-page capture
    await page.evaluate(async () => { for (let y = 0; y < document.documentElement.scrollHeight; y += 600) { scrollTo({ top: y, behavior: 'instant' }); await new Promise(r => setTimeout(r, 60)); } scrollTo({ top: 0, behavior: 'instant' }); });
    await page.waitForFunction(() => [...document.images].every(i => i.complete && i.naturalWidth > 0));
    await page.waitForLoadState('networkidle');
    return { ctx, page };
  }
  const layout = page => page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth,
    gutter: Math.round(document.querySelector('main h1').getBoundingClientRect().left),
    display: getComputedStyle(document.querySelector('main h1')).fontFamily,
    fontLoaded: document.fonts.check('800 40px "Bricolage Grotesque"'),
  }));

  // 1. The home page at 390 and 1440, in both themes.
  for (const width of [390, 1440]) for (const scheme of ['light', 'dark']) {
    const { ctx, page } = await open(width, scheme, 'index.html');
    const l = await layout(page);
    note(l.scrollWidth <= l.innerWidth, `index ${width} ${scheme}: no horizontal scroll (${l.scrollWidth} <= ${l.innerWidth})`);
    if (width === 390) note(l.gutter === 16, `index 390 ${scheme}: side gutter is ${l.gutter}px`);
    note(l.fontLoaded, `index ${width} ${scheme}: Bricolage Grotesque loaded`);
    await page.evaluate(() => window.lichenDemo.settle());
    await page.screenshot({ path: `${out}/index-${width}-${scheme}.png`, fullPage: true });
    await page.screenshot({ path: `${out}/index-${width}-${scheme}-top.png` });
    await ctx.close();
  }

  // 2. Make every embedded compound with real input: mouse on the wide page, touch on the phone. Along the way,
  //    read what a player reads: the formula line, the chips, the opening lines and the line when it is made.
  for (const [width, kind] of [[1440, 'mouse'], [390, 'touch']]) {
    const { ctx, page } = await open(width, 'light', 'index.html');
    const shown = await page.evaluate(() => ({ rocks: LICHEN_ROCKS, atRest: LICHEN_AT_REST }));
    const status = () => page.locator('#demo [data-el="status"]').textContent();
    for (let i = 0; i < rocks.length; i++) {
      const e = rocks[i], lv = e.level, lines = shown.rocks[i].lines;
      await page.locator('#demo canvas').scrollIntoViewIfNeeded();
      const head = await page.evaluate(() => { const el = document.querySelector('#demo [data-el="eyebrow"]');
        return { text: el.textContent, transform: getComputedStyle(el).textTransform, name: document.querySelector('#demo [data-el="name"]').textContent,
          chips: [...document.querySelectorAll('#demo [data-el="legend"] button')].map(b => b.textContent.replace(/\s+/g, ' ')) }; });
      note(head.text === `${e.formula} · ${i + 1} of ${rocks.length}` && head.transform === 'none' && head.name === e.name,
        `rock ${i + 1} by ${kind}: header "${head.text}" / "${head.name}", shown as written`);
      const chips = lv.colonies.map((c, k) => `${e.symbols[k]}${e.elements[k]} ${c.seeds.length}/${c.target}`);
      note(JSON.stringify(head.chips) === JSON.stringify(chips), `rock ${i + 1} by ${kind}: chips ${JSON.stringify(head.chips)}`);
      note(await status() === e.opening, `rock ${i + 1} by ${kind}: opens "${await status()}"`);
      for (let n = 0; n < e.solution.length; n++) {
        const k = e.solution[n], box = await page.locator('#demo canvas').boundingBox();
        const cell = (box.width - 16) / lv.width, seed = lv.colonies[k].seeds[0];
        const x = box.x + 8 + (seed % lv.width + .5) * cell, y = box.y + 8 + (Math.floor(seed / lv.width) + .5) * cell;
        if (kind === 'touch') await page.touchscreen.tap(x, y); else await page.mouse.click(x, y);
        await page.waitForTimeout(60);
        if (n === 0 && e.solution.length > 1) { const want = lines[1] || shown.atRest;
          note(await status() === want, `rock ${i + 1} by ${kind}: after the first tap "${await status()}"`); }
      }
      const line = await status(), want = `${e.name} made in ${e.solution.length} taps, no undos. ${e.note}`;
      const st = await page.evaluate(() => window.lichenDemo.state());
      note(line === want && st.status === 'solved' && st.moves.length === e.solution.length, `rock ${i + 1} by ${kind}: "${line}"`);
      await page.waitForTimeout(900); await page.locator('#demo').screenshot({ path: `${out}/demo-rock${i + 1}-made-${kind}.png` });
      if (i + 1 < rocks.length) await page.locator('#demo [data-el="next"]').click();
    }
    await ctx.close();
  }

  // 3. The rest of the controls, on rock 2: a ring that is too big, an overgrown colony, Undo, Hint, the colony buttons.
  {
    const { ctx, page } = await open(1440, 'dark', 'index.html');
    const status = () => page.locator('#demo [data-el="status"]').textContent();
    const chip = k => page.locator(`#demo [data-el="legend"] button[data-colony="${k}"]`);
    await page.locator('#demo canvas').scrollIntoViewIfNeeded();
    await page.locator('#demo [data-el="tiles"] button').nth(1).click();
    await chip(0).hover();
    note(await status() === 'Carbon would take 3 but needs only 2.', `colony button previews a ring that is too big: "${await status()}"`);
    await page.waitForTimeout(100); await page.locator('#demo').screenshot({ path: `${out}/demo-too-big-dark.png` });
    await chip(0).click();
    note(await status() === 'Carbon overgrew by 1. Undo to step back.', `overgrown names itself: "${await status()}"`);
    note((await chip(0).textContent()).replace(/\s+/g, ' ') === 'CCarbon +1', 'overgrown chip reads +1');
    await page.locator('#demo [data-el="undo"]').click();
    await page.locator('#demo [data-el="hint"]').click();
    await page.mouse.move(5, 5);
    note(await status() === 'Try Hydrogen.', `hint names an element: "${await status()}"`);
    await ctx.close();
  }

  // 4. Every other page at least once, across both widths and themes.
  for (const [p, width, scheme] of [['support.html', 390, 'light'], ['support.html', 1440, 'dark'], ['press.html', 1440, 'light'],
    ['press.html', 390, 'dark'], ['privacy-policy.html', 1440, 'light'], ['privacy-policy.html', 390, 'dark'],
    ['terms-of-service.html', 390, 'light'], ['terms-of-service.html', 1440, 'dark'], ['404.html', 390, 'light'], ['404.html', 1440, 'dark']]) {
    const { ctx, page } = await open(width, scheme, p);
    const l = await layout(page);
    note(l.scrollWidth <= l.innerWidth, `${p} ${width} ${scheme}: no horizontal scroll`);
    if (width === 390) note(l.gutter === 16, `${p} 390 ${scheme}: side gutter is ${l.gutter}px`);
    await page.screenshot({ path: `${out}/${p.replace('.html', '')}-${width}-${scheme}.png`, fullPage: true });
    await ctx.close();
  }

  await browser.close();
  console.log(problems.length ? `\n${problems.length} problem(s):\n` + problems.join('\n') : '\nno problems');
  process.exit(problems.length ? 1 : 0);
})();
