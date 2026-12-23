// What a screen reader says: node listen.mjs <folder of a program's site> [file for the log]
// NVDA goes through the docs and the search of the site in a browser, with the keys that a person uses, and what it speaks is
// compared with what is on the page. The tree that audit.mjs reads is what a reader could say; this is what one does say.
// It needs Windows with a screen of its own and @guidepup/guidepup, so .github/workflows/listen.yml runs it and no computer of a person.
import {once} from 'node:events';
import {createServer} from 'node:http';
import {readFile, writeFile} from 'node:fs/promises';
import {extname, join, resolve, sep} from 'node:path';
import {setTimeout as wait} from 'node:timers/promises';
import {chromium} from 'playwright-core';
import {nvda} from '@guidepup/guidepup';

const site = resolve(process.argv[2]), log = process.argv[3];
const types = {'.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon'};
const server = createServer(async (request, reply) => {
  const path = decodeURIComponent(new URL(request.url, 'http://x').pathname), file = join(site, path.endsWith('/') ? path + 'index.html' : path);
  try {
    if (!file.startsWith(site + sep)) throw new Error('outside the site');
    reply.writeHead(200, {'content-type': types[extname(file)] ?? 'application/octet-stream'}).end(await readFile(file));
  } catch { reply.writeHead(404).end(); }
}).listen(0, '127.0.0.1');
await once(server, 'listening');
const base = `http://127.0.0.1:${server.address().port}`;

const faults = [], said = [];
let heard = 0;  // the steps whose words were spoken, and not each try
// Every step says what it did and what was spoken after it, until the words were heard or nothing more is to be tried.
const hear = async (step, words, act, tries = 1) => {
  const start = said.length;
  for (let n = 0; n < tries; n++) {
    await act();
    await wait(400);
    said.push(`${step}: ${(await nvda.lastSpokenPhrase()).trim()}`);
    if (words.every(word => said.at(-1).slice(step.length).toLowerCase().includes(word.toLowerCase()))) { heard++; return true; }
  }
  faults.push(`${step}: "${words.join('", "')}" was not heard, but ${said.slice(start).slice(-3).join(' / ') || 'nothing'}`);
  return false;
};
const press = key => () => nvda.press(key);

const browser = await chromium.launch({channel: 'chromium', headless: false, args: ['--force-renderer-accessibility']});
try {
  const page = await browser.newPage();
  await page.goto(`${base}/docs/first-window.html`);
  await nvda.start({capture: true});  // all that is spoken after a key, not the first words of it
  await page.bringToFront();
  await page.locator('h1').click();
  await wait(1000);
  await nvda.press('Control+Home');
  // The way through a page of the docs: its parts, its title, its headings, its table.
  await hear('next part', ['main landmark'], () => nvda.perform(nvda.keyboardCommands.moveToNextLandmark), 8);
  await nvda.press('Control+Home');
  await hear('next heading', ['Keys', 'heading', 'level 1'], () => nvda.nextHeading(), 3);
  await hear('next heading', ['Save', 'heading', 'level 2'], () => nvda.nextHeading(), 2);
  await hear('next line', ['Ctrl', 'S', 'column 1'], press('ArrowDown'), 12);
  // The search: it is found as a field with a name, each answer is spoken as it is chosen, and the chosen one opens.
  await nvda.press('Control+Home');
  await hear('next field', ['Search the docs'], () => nvda.perform(nvda.keyboardCommands.moveToNextFormField), 8);
  await nvda.press('Enter');
  await wait(500);
  await nvda.type('s');
  await page.waitForSelector('#results [role=option]', {timeout: 10000});
  const answers = await page.$$eval('#results [role=option]', all => all.map(one => one.firstChild.data.split(' · ')[0]));
  if (answers.length < 2) faults.push(`the search has ${answers.length} answers for "s"`);
  for (const answer of answers) await hear(`down to ${answer}`, [answer], press('ArrowDown'));
  await nvda.press('Control+a');
  await nvda.type('Open');
  await page.waitForFunction(() => document.querySelector('#results [role=option]')?.textContent.startsWith('Open it'), null, {timeout: 10000});
  await hear('down', ['Open it'], press('ArrowDown'));
  await nvda.press('Enter');
  await page.waitForURL(url => url.pathname === '/docs/install.html', {timeout: 10000}).catch(() => faults.push(`the chosen answer led to ${page.url()}`));
  await wait(1500);
  await nvda.press('Control+Home');
  await hear('next heading', ['Start here', 'heading', 'level 1'], () => nvda.nextHeading(), 3);
  // A word that is on no page is not heard, so a step that passes says something.
  const before = faults.length;
  await hear('next heading', ['no such heading'], () => nvda.nextHeading());
  if (faults.length === before) faults.push('words were heard that are on no page');
  else faults.length = before;
} catch (error) {
  faults.push(String(error));
} finally {
  const all = await nvda.spokenPhraseLog().catch(() => []);
  await nvda.stop().catch(() => 0);
  await browser.close();
  server.close();
  const text = [...said, '', 'all that was spoken:', ...all, ''].join('\n');
  if (log) await writeFile(log, text);
  console.log(text);
}
if (faults.length) {
  console.error(faults.join('\n'));
  process.exit(1);
}
console.log(`the screen reader said what stands there, in ${heard} steps`);
