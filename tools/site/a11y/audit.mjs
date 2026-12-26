// WCAG 2.2 AA on every page of a built site: node audit.mjs <folder> [program]
// With "program" it is the site of a program, whose header has its own mark and whose docs may be missing.
// Desktop and phone, light and dark, plus keyboard, search, width, theme and copy checks, and
// what the browser hands to a screen reader: its own tree of roles, names and states. A page
// with planted faults runs first, so that a check that finds nothing is known to be able to.
import {once} from 'node:events';
import {createServer} from 'node:http';
import {readFile, readdir} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {extname, join, resolve, sep} from 'node:path';
import {chromium} from 'playwright-core';

const site = resolve(process.argv[2]), program = process.argv[3] === 'program';
const axe = await readFile(createRequire(import.meta.url).resolve('axe-core/axe.min.js'), 'utf8');
const types = {'.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon'};
const planted = '<!doctype html><html><head><title></title></head><body><img src="x.png"><a href="#"></a><p style="color:#ccc;background:#fff">faint</p><input></body></html>';
const server = createServer(async (request, reply) => {
  let path;
  try { path = decodeURIComponent(new URL(request.url, 'http://x').pathname); } catch { return reply.writeHead(400).end(); }
  if (path === '/planted.html') return reply.writeHead(200, {'content-type': 'text/html'}).end(planted);
  try {
    const name = path.endsWith('/') ? path + 'index.html' : path;
    const file = join(site, name);
    if (!file.startsWith(site + sep)) throw new Error('outside the site');
    const data = await readFile(file);
    reply.writeHead(200, {'content-type': types[extname(name)] ?? 'application/octet-stream'}).end(data);
  } catch { reply.writeHead(404).end(); }
}).listen(0, '127.0.0.1');
await once(server, 'listening');
const base = `http://127.0.0.1:${server.address().port}`;
const pages = ['index.html', '404.html', ...(await readdir(join(site, 'docs')).catch(error => { if (program && error.code === 'ENOENT') return []; throw error; })).filter(n => n.endsWith('.html')).map(n => 'docs/' + n)];
const docs = pages.some(n => n.startsWith('docs/'));
const sample = program ? (docs ? pages.find(n => n.startsWith('docs/') && n !== 'docs/index.html') : 'index.html') : 'docs/install.html';
const known = program && docs ? JSON.parse(await readFile(join(site, 'docs/search.json'), 'utf8')) : [];
// Where the words of a search may lead first: a title or a heading of the guide has every one of them.
const answers = text => known.filter(e => text.toLowerCase().split(/\s+/).every(word => `${e.t} ${e.h}`.toLowerCase().includes(word))).map(e => e.u);
const entry = program && docs ? known[0] : {t: 'im_write', u: 'api-file.html#im_write'};
const tags = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'];
const faults = [];
const browser = await chromium.launch();
const check = (page, part = 'html', rules = {}) => page.evaluate(async ([t, part, rules]) => (await axe.run(part, {runOnly: t, rules})).violations.map(v => `${v.id}: ${v.nodes.slice(0, 3).map(n => n.target.join(' ')).join(' | ')}`), [tags, part, rules]);
// What a screen reader is given: every node that it can reach, as {role, name, and its states}.
const heard = async page => {
  const session = await page.context().newCDPSession(page);
  const {nodes} = await session.send('Accessibility.getFullAXTree');
  await session.detach();
  return nodes.filter(n => !n.ignored).map(n => ({role: n.role?.value, name: (n.name?.value ?? '').trim(), ...Object.fromEntries((n.properties ?? []).map(p => [p.name, p.value.relatedNodes?.length ?? p.value.value]))}));
};
// Without a landmark, a title or a name nobody finds the way through a page by ear.
const unheard = async page => {
  const nodes = await heard(page), of = role => nodes.filter(n => n.role === role), wrong = [];
  for (const role of ['main', 'banner']) if (of(role).length !== 1) wrong.push(`a screen reader finds ${of(role).length} of ${role}`);
  if (of('contentinfo').length > 1) wrong.push('a screen reader finds more than one footer');  // a page of the docs has none
  const titles = of('heading').filter(n => n.level === 1);
  if (titles.length !== 1 || !titles[0].name) wrong.push(`a screen reader finds ${titles.length} titles`);
  const ways = of('navigation').map(n => n.name);
  if (ways.includes('') || new Set(ways).size !== ways.length) wrong.push(`a screen reader cannot tell the navigations apart: ${ways.join(', ')}`);
  for (const role of ['link', 'button', 'combobox', 'textbox', 'img', 'image', 'tab', 'listbox']) if (of(role).some(n => !n.name)) wrong.push(`a screen reader hears a ${role} without a name`);
  return wrong;
};
const ground = page => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
const sideways = page => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

try {
  const control = await browser.newPage();
  await control.goto(base + '/planted.html');
  await control.addScriptTag({content: axe});
  const found = (await check(control)).map(v => v.split(':')[0]);
  for (const id of ['image-alt', 'link-name', 'color-contrast', 'label', 'document-title', 'html-has-lang'])
    if (!found.includes(id)) faults.push(`the audit does not see a planted ${id}`);
  const mute = (await unheard(control)).join('\n');
  for (const what of ['0 of main', '0 titles', 'a link without a name']) if (!mute.includes(what)) faults.push(`the audit does not hear a planted ${what}`);
  await control.close();

  // High contrast as Windows sets it, and the narrowest width that has to work.
  for (const [name, options] of [['high contrast', {viewport: {width: 1440, height: 900}, forcedColors: 'active', colorScheme: 'dark'}], ['320 wide', {viewport: {width: 320, height: 640}}]]) {
    const context = await browser.newContext({...options, reducedMotion: 'reduce'});
    const page = await context.newPage();
    for (const path of pages) {
      await page.goto(`${base}/${path}`);
      const wide = await sideways(page);
      if (wide > 0) faults.push(`${path}, ${name}: the page scrolls sideways by ${wide}`);
      if (name !== 'high contrast') continue;
      await page.addScriptTag({content: axe});
      // WORKAROUND: axe-core reads -webkit-text-fill-color, which Chromium does not report as forced, and so judges a colour that
      // nobody sees. The colours are the reader's own here, except where a part keeps its own: that part may hold no text.
      for (const fault of await check(page, 'html', {'color-contrast': {enabled: false}})) faults.push(`${path}, ${name}: ${fault}`);
      const kept = await page.evaluate(() => [...document.querySelectorAll('body *')].filter(e => getComputedStyle(e).forcedColorAdjust === 'none' && !e.closest('svg') && e.textContent.trim()).map(e => e.tagName + '.' + e.className));
      if (kept.length) faults.push(`${path}, ${name}: text keeps its own colours: ${kept.slice(0, 3).join(', ')}`);
    }
    await context.close();
  }

  for (const [name, viewport] of [['desktop', {width: 1440, height: 900}], ['phone', {width: 390, height: 844}]])
    for (const colorScheme of ['light', 'dark']) {
      const context = await browser.newContext({viewport, colorScheme, reducedMotion: 'reduce'});
      // Light with the fonts the site loads, dark without them, as a reader with no way to them sees it.
      if (colorScheme === 'dark') await context.route(/fonts\.(googleapis|gstatic)\.com/, route => route.abort());
      const page = await context.newPage();
      page.on('pageerror', error => faults.push(`${page.url()}: ${error.message}`));
      for (const path of pages) {
        await page.goto(`${base}/${path}`);
        await page.evaluate(() => document.fonts.ready.then(() => 0));
        await page.addScriptTag({content: axe});
        for (const fault of await check(page)) faults.push(`${path}, ${name}, ${colorScheme}: ${fault}`);
        if (colorScheme === 'light') for (const fault of await unheard(page)) faults.push(`${path}, ${name}: ${fault}`);
        const wide = await sideways(page);
        if (wide > 0) faults.push(`${path}, ${name}: the page scrolls sideways by ${wide}`);
      }
      // The header is impossibleos.co's, so that nothing moves between the two sites: 69 high, its mark's artwork 36 square, 24 in and 16 down.
      await page.goto(`${base}/index.html`);
      await page.evaluate(() => document.fonts.ready.then(() => 0));
      const look = () => page.evaluate(own => {
        const at = s => document.querySelector(s).getBoundingClientRect(), mark = at('.brand img'), row = at('.top .wrap');
        const space = own ? 0 : mark.width / 12; // the icon's own, on each side of its artwork; that of a program has none
        return [at('.top').height, mark.x + space - row.x, mark.y + space, mark.width - 2 * space, mark.height - 2 * space].map(Math.round);
      }, program);
      const places = await look();
      if (String(places) !== '69,24,16,36,36') faults.push(`${name}, ${colorScheme}: the header is not impossibleos.co's: ${places}`);
      const across = page.locator('.links a[href="https://impossibleos.co/"]');
      if (name === 'phone') {
        const button = async () => (await heard(page)).find(n => n.role === 'button' && n.name === 'Menu')?.expanded;
        if (await button() !== false) faults.push('phone: a screen reader does not hear that the menu is closed');
        await page.click('#menu');
        if (await button() !== true) faults.push('phone: a screen reader does not hear that the menu is open');
        if (String((await look()).slice(1)) !== String(places.slice(1))) faults.push(`the menu moves the mark: ${await look()}`);
        await page.addScriptTag({content: axe});
        for (const fault of await check(page, '.top')) faults.push(`menu open, ${colorScheme}: ${fault}`);
        if (await sideways(page)) faults.push(`menu open: the page scrolls sideways by ${await sideways(page)}`);
      }
      if (!await across.isVisible()) faults.push(`${name}: no link to impossibleos.co in the header`);
      await page.keyboard.press('Escape');
      if (name === 'phone' && await across.isVisible()) faults.push('phone: Escape does not close the menu');
      if (name === 'desktop') {
        // The switch changes what is seen, and the choice holds on the next page, after a reload, and until it is pressed again.
        const first = await ground(page);
        await page.click('#theme');
        const second = await ground(page);
        if (second === first) faults.push(`${colorScheme}: the switch of the theme changes nothing`);
        for (const go of [() => page.goto(`${base}/${sample}`), () => page.reload()]) {
          await go();
          if (await ground(page) !== second) faults.push(`${colorScheme}: the chosen theme is lost`);
        }
        await page.click('#theme');
        if (await ground(page) !== first) faults.push(`${colorScheme}: the theme does not switch back`);
      }
      await page.goto(`${base}/${sample}`);
      await page.keyboard.press('Tab');
      if (await page.evaluate(() => document.activeElement.className) !== 'skip') faults.push(`${name}: the first stop is not the way to the content`);
      if (!docs) { await context.close(); continue; }
      await page.keyboard.press('/');
      await page.keyboard.type(entry.t);
      await page.waitForSelector('#results [role=option]');
      await page.keyboard.press('ArrowDown');
      await page.addScriptTag({content: axe});
      for (const width of name === 'desktop' ? [1440, 800, 769] : [390, 320]) {
        await page.setViewportSize({...viewport, width});
        if (await sideways(page)) faults.push(`search open, ${width} wide: the page scrolls sideways by ${await sideways(page)}`);
      }
      await page.setViewportSize(viewport);
      for (const fault of await check(page, '.search')) faults.push(`search open, ${name}, ${colorScheme}: ${fault}`);
      const tree = await heard(page), search = tree.find(n => n.role === 'combobox'), option = tree.find(n => n.role === 'option' && n.selected);
      if (search?.name !== 'Search the docs' || !search.expanded || !search.activedescendant) faults.push(`${name}: a screen reader hears the search as ${JSON.stringify(search)}`);
      if (!option?.name.includes(entry.t)) faults.push(`${name}: a screen reader hears the chosen answer as ${JSON.stringify(option)}`);
      const active = () => page.evaluate(() => [document.activeElement.getAttribute('aria-activedescendant'), document.querySelector('#results').hidden]);
      await page.keyboard.type('x');
      await page.waitForFunction(() => !document.querySelector('#q').hasAttribute('aria-activedescendant'), null, {timeout: 3000}).catch(() => faults.push(`${name}: a new search keeps the old choice`));
      await page.keyboard.press('Escape');
      await page.keyboard.press('ArrowDown');
      if (String(await active()) !== String([null, true])) faults.push(`${name}: a closed list still has a choice: ${await active()}`);
      await page.fill('#q', entry.t);
      await page.waitForSelector('#r0');
      await page.keyboard.press('ArrowDown');
      const chosen = await page.evaluate(() => new URL(document.querySelector('#r0').dataset.url, location.href).href);
      const right = program ? answers(entry.t) : [entry.u];
      if (!right.some(u => chosen.endsWith('/docs/' + u))) faults.push(`${name}: searching for ${entry.t} offers ${chosen} first`);
      await page.keyboard.press('Enter');
      await page.waitForURL(url => url.href === chosen, {timeout: 5000}).catch(() => faults.push(`${name}: searching for ${entry.t} led to ${page.url()}`));
      await context.close();
    }

  // A list to search in that does not come, or is none, is told, retry retains the query, and Escape/query changes cancel pending requests.
  if (docs) {
    const reader = await browser.newPage(), said = async () => { await reader.fill('#q', entry.t); await reader.waitForSelector('#results li', {timeout: 5000}); return reader.innerText('#results'); };
    reader.on('pageerror', error => faults.push(`with a broken list to search in: ${error.message}`));
    for (const broken of [route => route.abort(), route => route.fulfill({body: '<html>'}), route => route.fulfill({json: {}}), route => route.fulfill({json: [{u: 'a.html'}]}), route => route.fulfill({json: [{u: 'a', t: 'a', h: 'a', x: 'a', k: ['a']}]})]) {
      await reader.route('**/search.json', broken);
      await reader.goto(`${base}/${sample}`);
      const text = await said().catch(() => 'nothing');
      if (!text.includes('could not be loaded')) faults.push(`a broken list to search in: ${text.slice(0, 60)} is shown`);
      if (!await reader.locator('#q-retry').isVisible()) faults.push('a broken list to search in: retry button is not visible');
      await reader.unroute('**/search.json');
    }
    // Narrow-viewport retry button must not overlap the error message.
    await reader.setViewportSize({width: 390, height: 844});
    await reader.route('**/search.json', route => route.abort());
    await reader.goto(`${base}/${sample}`);
    if (await reader.locator('#menu').isVisible()) await reader.click('#menu');
    await reader.fill('#q', entry.t);
    await reader.waitForSelector('#q-retry:visible', {timeout: 5000}).catch(() => faults.push('narrow viewport: retry button is not visible'));
    const overlap = await reader.evaluate(() => {
      const msg = document.querySelector('#results .none')?.getBoundingClientRect();
      const btn = document.querySelector('#q-retry')?.getBoundingClientRect();
      if (!msg || !btn) return false;
      return msg.bottom > btn.top + 1 && msg.top < btn.bottom - 1 && msg.right > btn.left + 1 && msg.left < btn.right - 1;
    });
    if (overlap) faults.push('narrow viewport: retry button overlaps search error message');
    await reader.unroute('**/search.json');
    await reader.setViewportSize({width: 1440, height: 900});
    // Recover via #q-retry without reloading, retaining the typed query.
    await reader.click('#q-retry');
    await reader.waitForFunction(() => document.querySelector('#results')?.innerText?.includes(document.querySelector('#q').value), null, {timeout: 5000})
      .catch(() => faults.push('retry button did not recover search without reloading'));
    if (!await reader.locator('#q').inputValue()) faults.push('retry button cleared the query');
    // Delayed response dismissed with Escape must abort the fetch and not populate results, announcements, or cache.
    const reqQueue = [], abortQueue = [];
    let reqWaiter = null, abortWaiter = null;
    const waitReq = () => reqQueue.length ? Promise.resolve(reqQueue.shift()) : new Promise(resolve => { reqWaiter = resolve; });
    const waitAbort = () => abortQueue.length ? (abortQueue.shift(), Promise.resolve()) : new Promise(resolve => { abortWaiter = resolve; });
    const activeReleases = [];
    const onFailed = req => {
      if (req.url().includes('/search.json') && req.failure()?.errorText?.includes('ERR_ABORTED')) {
        if (abortWaiter) { const w = abortWaiter; abortWaiter = null; w(); } else abortQueue.push(1);
      }
    };
    reader.on('requestfailed', onFailed);
    await reader.route('**/search.json', route => new Promise(resolve => {
      const release = () => { Promise.resolve(route.continue()).catch(() => {}); resolve(); };
      activeReleases.push(release);
      if (reqWaiter) { const w = reqWaiter; reqWaiter = null; w(release); } else reqQueue.push(release);
    }));
    await reader.goto(`${base}/${sample}`);
    const req1P = waitReq(), abort1P = waitAbort();
    await reader.keyboard.press('Control+k');
    await reader.keyboard.type('a');
    const rel1 = await req1P;
    await reader.waitForFunction(() => document.querySelector('#q-status')?.textContent.includes('Searching'), null, {timeout: 3000})
      .catch(() => faults.push('loading search status was not announced'));
    await reader.keyboard.press('Escape');
    await Promise.race([abort1P, new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), 5000))])
      .catch(() => faults.push('Escape did not abort the pending search request'));
    rel1();
    if (!await reader.evaluate(() => document.querySelector('#results').hidden)) faults.push('dismissed pending search still opened results');
    if (await reader.evaluate(() => document.querySelector('#q-status')?.textContent || '')) faults.push('dismissed pending search kept status announcement');
    // Query replacement must fetch fresh (no cached aborted response) and abort the earlier pending fetch.
    const req2P = waitReq(), abort2P = waitAbort();
    await reader.fill('#q', 'z');
    const rel2 = await Promise.race([req2P, new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), 5000))])
      .catch(() => { faults.push('new query after aborted search reused stale cached index instead of fetching'); return null; });
    const req3P = waitReq();
    await reader.fill('#q', entry.t);
    await Promise.race([abort2P, new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), 5000))])
      .catch(() => faults.push('replacing a pending query did not abort the previous search request'));
    if (rel2) rel2();
    const rel3 = await Promise.race([req3P, new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), 5000))])
      .catch(() => null);
    if (rel3) rel3();
    while (activeReleases.length) activeReleases.shift()();
    await reader.waitForFunction(() => document.querySelector('#results')?.innerText?.includes(document.querySelector('#q').value), null, {timeout: 5000})
      .catch(() => faults.push('replacement query did not render results'));
    reader.off('requestfailed', onFailed);
    await reader.unroute('**/search.json');
    await reader.close();
  }

  // A browser that keeps nothing and copies nothing: the theme still switches, and the code is selected for the reader to copy.
  const context = await browser.newContext({viewport: {width: 1440, height: 900}});
  await context.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', {get() { throw new DOMException('no', 'SecurityError'); }});
    Object.defineProperty(navigator, 'clipboard', {value: {writeText: () => Promise.reject(new Error('no'))}});
  });
  const page = await context.newPage();
  page.on('pageerror', error => faults.push(`without storage: ${error.message}`));
  let copied = 0;
  for (const path of [sample, 'index.html', ...pages.filter(n => n.startsWith('docs/'))]) {
    await page.goto(`${base}/${path}`);
    const before = await ground(page);
    await page.click('#theme');
    if (await ground(page) === before) faults.push(`${path}, without storage: the theme does not switch`);
    const button = page.locator('.code .copy').first();
    if (!await button.count()) continue;
    await button.click();
    await page.waitForFunction(b => b.textContent === 'Selected', await button.elementHandle(), {timeout: 3000}).catch(() => faults.push(`${path}: the code is neither copied nor selected`));
    if (!await page.evaluate(() => getSelection().toString().trim() === document.querySelector('.code code').innerText.trim())) faults.push(`${path}: something else than the code is selected`);
    if (++copied === 2) break;
  }
  if (!copied) faults.push('no page has code to copy');
  await context.close();

  // Clipboard success read-back on a page with code.
  const copyCtx = await browser.newContext({viewport: {width: 1440, height: 900}});
  await copyCtx.addInitScript(() => {
    window.__copiedText = null;
    Object.defineProperty(navigator, 'clipboard', {value: {writeText: text => { window.__copiedText = text; return Promise.resolve(); }}});
  });
  const copyPage = await copyCtx.newPage();
  await copyPage.goto(`${base}/index.html`);
  const copyBtn = copyPage.locator('.code .copy').first();
  if (await copyBtn.count()) {
    await copyBtn.click();
    await copyPage.waitForFunction(b => b.textContent === 'Copied', await copyBtn.elementHandle(), {timeout: 3000})
      .catch(() => faults.push('index.html: copy button did not confirm Copied'));
    const match = await copyPage.evaluate(() => window.__copiedText === document.querySelector('.code code').textContent);
    if (!match) faults.push('index.html: clipboard text did not match code block');
  } else if (program) {
    faults.push('index.html: missing .code .copy button');
  }
  await copyCtx.close();

  // Blocked app.js with a conflicting saved theme must fall back to the system theme on home and doc pages.
  const systemCtx = await browser.newContext({colorScheme: 'light', viewport: {width: 1440, height: 900}});
  await systemCtx.addInitScript(() => { try { localStorage.setItem('im-theme', 'dark'); } catch {} });
  const systemPage = await systemCtx.newPage();
  await systemPage.route('**/app.js', route => route.abort());
  const lightCtx = await browser.newContext({colorScheme: 'light', viewport: {width: 1440, height: 900}});
  const lightPage = await lightCtx.newPage();
  for (const path of new Set(['index.html', sample])) {
    await lightPage.goto(`${base}/${path}`);
    const expectedLight = await ground(lightPage);
    await systemPage.goto(`${base}/${path}`);
    if (await ground(systemPage) !== expectedLight) faults.push(`${path}: blocked app.js stayed on saved dark theme instead of light system theme`);
  }
  await lightCtx.close();
  await systemCtx.close();

  // Without scripts every page can be read, the way to the others is there, and nothing is shown that would do nothing.
  for (const width of [390, 1440]) for (const [without, answer] of [['without scripts'], ['its script not loaded', route => route.abort()], ['its script empty', route => route.fulfill({contentType: 'text/javascript', body: ''})],
      ['its script cut off', async route => { const got = await route.fetch(), text = await got.text(); await route.fulfill({response: got, body: text.slice(0, text.length / 2)}); }]]) {
    const refused = !answer, plain = await browser.newContext({javaScriptEnabled: !refused, viewport: {width, height: 900}}), still = await plain.newPage();
    if (answer) await still.route('**/app.js', answer);
    for (const path of pages) {
      await still.goto(`${base}/${path}`);
      if (!await still.locator('header .links a').first().isVisible()) faults.push(`${path}, ${width} wide, ${without}: the menu cannot be reached`);
      for (const dead of ['#theme', '#menu', '#q', '.copy', '#q-retry']) if (await still.locator(`${dead}:visible`).count()) faults.push(`${path}, ${width} wide, ${without}: ${dead} is shown and does nothing`);
    }
    await plain.close();
  }

  // The page of the family shows each state that was found, those without a row of their own included.
  if (!program && pages.includes('docs/family.html')) {
    const page = await browser.newPage();
    await page.goto(`${base}/docs/family.html`);
    const listed = await page.evaluate(() => [...document.querySelectorAll('#family-rows tbody tr[data-row]')].map(row => row.dataset.row));
    const [consumer, ...to] = listed[0].split(' '), row = (consumer, to, state) => ({consumer, to, state, owner: 'Somebody', kind: 'copy'});
    const said = {looked: '2026-12-23T04:05Z', rows: [row(consumer, to.join(' '), 'behind'), row('Taker', 'taken.svg', 'no row'), row('Mute', 'every file', 'unreachable')]};
    await page.route('**/family-status.json', route => route.fulfill({json: said}));
    await page.reload();
    await page.waitForFunction(() => document.querySelector('#family-looked').textContent.includes('2026-12-23')).catch(() => faults.push('the page of the family does not say when somebody looked'));
    const shown = await page.evaluate(() => [...document.querySelectorAll('#family-rows tbody tr')].map(row => row.innerText.replace(/\s+/g, ' ')));
    for (const [what, ...words] of [['behind', consumer, 'behind'], ['no row', 'Taker taken.svg', 'no row'], ['unreachable', 'Mute every file', 'unreachable']])
      if (!shown.some(line => words.every(w => line.includes(w)))) faults.push(`the page of the family does not show what is ${what}`);
    if (shown.length !== listed.length + 2) faults.push(`the page of the family has ${shown.length} rows, and ${listed.length + 2} are known`);
    await page.close();
  }
} finally {
  await browser.close();
  server.close();
}
if (faults.length) { console.error(faults.join('\n')); process.exit(1); }
console.log(`${pages.length} pages, 6 ways each, and heard: no fault`);
