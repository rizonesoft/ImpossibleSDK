const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const base = document.documentElement.dataset.base;

/* Light and dark: the system's choice until the reader makes one. Returning to the system choice restores automatic mode. */
$('#theme').onclick = () => {
  const root = document.documentElement;
  const systemDark = matchMedia('(prefers-color-scheme: dark)').matches;
  const dark = root.dataset.theme ? root.dataset.theme === 'dark' : systemDark;
  const next = dark ? 'light' : 'dark';
  if (next === (systemDark ? 'dark' : 'light')) {
    delete root.dataset.theme;
    try { localStorage.removeItem('im-theme'); } catch { /* it lasts for this page */ }
  } else {
    root.dataset.theme = next;
    try { localStorage.setItem('im-theme', next); } catch { /* it lasts for this page */ }
  }
};

$$('.copy').forEach(button => button.onclick = async () => {
  const code = button.closest('.code').querySelector('code');
  try {
    await navigator.clipboard.writeText(code.textContent);
    button.textContent = 'Copied';
  } catch {
    getSelection().selectAllChildren(code);
    button.textContent = 'Selected';
  }
  setTimeout(() => button.textContent = 'Copy', 1500);
});

/* The menu of a narrow screen. */
const menu = $('#menu'), tools = $('#tools');
const unfold = on => { tools.classList.toggle('unfold', on); menu.setAttribute('aria-expanded', on); };
menu.onclick = () => unfold(!tools.classList.contains('unfold'));
addEventListener('keydown', e => { /* one Escape closes one thing, wherever the focus is */
  if (e.key !== 'Escape') return;
  if (list && (!list.hidden || controller)) close();
  else if (tools.classList.contains('unfold')) { unfold(false); menu.focus(); }
});

/* Search: every word has to be in the page's title, a heading or the text below it. A site without docs has no search. */
const box = $('#q'), list = $('#results'), resultsBox = $('#results-box'), status = $('#q-status'), retry = $('#q-retry');
let entries, shown = [], at = -1;
let asked = 0, controller = null;
const setStatus = text => { if (status) status.textContent = text; };
const close = () => {
  asked++;
  if (controller) { controller.abort(); controller = null; }
  list.hidden = true;
  if (resultsBox) resultsBox.hidden = true;
  if (retry) retry.hidden = true;
  shown = [];
  box.setAttribute('aria-expanded', 'false');
  box.removeAttribute('aria-activedescendant');
  setStatus('');
  at = -1;
};
const pick = n => {
  at = n;
  shown.forEach((o, i) => o.setAttribute('aria-selected', i === n));
  if (n >= 0) { box.setAttribute('aria-activedescendant', shown[n].id); shown[n].scrollIntoView({block: 'nearest'}); }
};
async function find() {
  const words = box.value.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return close();
  if (controller) { controller.abort(); controller = null; }
  const mine = ++asked;
  if (retry) retry.hidden = true;
  if (!entries) {
    setStatus('Searching documentation...');
    const current = new AbortController();
    controller = current;
    try {
      const reply = await fetch(base + 'docs/search.json', {signal: current.signal});
      if (!reply.ok) throw new Error('search status ' + reply.status);
      const all = await reply.json(), text = v => typeof v === 'string';
      if (mine !== asked) return; /* cancelled or superseded before caching */
      if (!Array.isArray(all) || !all.every(e => e && typeof e === 'object' && ['u', 't', 'h', 'x'].every(k => text(e[k])) && (e.k === undefined || text(e.k)))) throw new TypeError('not a list to search in');
      entries = all;
    } catch (error) {
      if (error && error.name === 'AbortError') return;
      if (mine !== asked) return;
      /* no list: the reader is told below */
    } finally {
      if (controller === current) controller = null;
    }
  }
  if (mine !== asked) return; /* a newer search, or the list was closed */
  const score = e => words.reduce((sum, w) => {
    const h = e.h.toLowerCase(), t = e.t.toLowerCase(), x = e.x.toLowerCase(), k = (e.k || '').toLowerCase();
    const s = h.startsWith(w) ? 9 : h.includes(w) ? 6 : t.includes(w) ? 4 : k.includes(w) ? 3 : x.includes(w) ? 1 : 0;
    return s && sum >= 0 ? sum + s : -1;
  }, 0);
  const hits = (entries ?? []).map(e => [score(e), e]).filter(([s]) => s > 0).sort((a, b) => b[0] - a[0]).slice(0, 12);
  list.replaceChildren();
  shown = hits.map(([, e], i) => {
    const o = document.createElement('li'), small = document.createElement('small');
    o.id = 'r' + i; o.setAttribute('role', 'option'); o.setAttribute('aria-selected', 'false'); o.dataset.url = base + 'docs/' + e.u;
    o.textContent = e.h ? e.h + ' · ' + e.t : e.t;
    small.textContent = e.x;
    o.append(small);
    o.onclick = () => location.href = o.dataset.url;
    list.append(o);
    return o;
  });
  if (!hits.length) {
    const none = document.createElement('li');
    none.className = 'none'; none.setAttribute('role', 'option'); none.setAttribute('aria-disabled', 'true');
    const message = entries ? 'Nothing found. Try one word of what you look for.' : 'The search list could not be loaded. Try again.';
    none.textContent = message;
    list.append(none);
    setStatus(message);
    if (!entries && retry) retry.hidden = false;
  } else {
    setStatus(hits.length + (hits.length === 1 ? ' result found.' : ' results found.'));
  }
  list.hidden = false;
  if (resultsBox) resultsBox.hidden = false;
  box.removeAttribute('aria-activedescendant');
  box.setAttribute('aria-expanded', 'true');
  at = -1;
}
if (box) {
  box.oninput = find;
  if (retry) retry.onclick = () => { box.focus(); find(); };
  box.onkeydown = e => {
    if (e.key === 'ArrowDown' && shown.length) { e.preventDefault(); pick((at + 1) % shown.length); }
    else if (e.key === 'ArrowUp' && shown.length) { e.preventDefault(); pick((at + shown.length) % shown.length - (at < 1 ? 0 : 1)); }
    else if (e.key === 'Enter' && shown.length && !list.hidden) location.href = shown[Math.max(at, 0)].dataset.url;
  };
  addEventListener('click', e => { if (!e.target.closest('.search')) close(); });
  addEventListener('keydown', e => {
    const slash = e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !/INPUT|TEXTAREA/.test(document.activeElement.tagName);
    const palette = e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey) && !e.altKey;
    if (slash || palette) { e.preventDefault(); if (menu.offsetParent) unfold(true); box.focus(); box.select(); }
  });
}

/* The page of the family: how each row stood when the site was published. */
if ($('#family-rows')) (async () => {
  let said;
  try { said = await (await fetch(base + 'family-status.json')).json(); } catch { return; } /* the page says that nobody looked */
  const states = new Map(said.rows.map(row => [row.consumer + ' ' + row.to, row.state]));
  $$('#family-rows tbody tr').forEach(row => {
    const state = states.get(row.dataset.row), mark = row.querySelector('.st');
    if (!state) return;
    mark.textContent = state;
    mark.className = 'st ' + (state === 'in step' ? 'works' : state === 'unreachable' || state === 'in part' ? '' : 'part');
  });
  /* What somebody took without a row has none in the page either, nor has a repository that nobody could look through. */
  const shown = new Set($$('#family-rows tbody tr').map(row => row.dataset.row));
  said.rows.filter(row => !shown.has(row.consumer + ' ' + row.to)).forEach(row => {
    const line = document.createElement('tr'), cells = [row.consumer, row.to, row.owner, row.kind, row.state].map(text => {
      const cell = line.appendChild(document.createElement('td'));
      return Object.assign(cell.appendChild(document.createElement('span')), {textContent: text});
    });
    cells[4].className = 'st ' + (row.state === 'unreachable' ? '' : 'part');
    $('#family-rows tbody').append(line);
  });
  $('#family-looked').textContent = 'Looked at on ' + said.looked.slice(0, 10) + ' at ' + said.looked.slice(11, 16) + ' UTC.';
})();

/* The first page: the two files, the case of tiers, and the comparison. */
const tabs = $$('.tabs button');
const tab = chosen => tabs.forEach(b => {
  const on = b === chosen;
  b.setAttribute('aria-selected', on);
  b.tabIndex = on ? 0 : -1;
  document.getElementById(b.getAttribute('aria-controls')).hidden = !on;
});
tabs.forEach((b, i) => {
  b.onclick = () => tab(b);
  b.onkeydown = e => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    const next = tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length];
    tab(next);
    next.focus();
  };
});
if ($('#tiers')) {
  const tiers = JSON.parse($('#tiers').textContent), drawers = $$('.drawer');
  const open = n => {
    const all = tiers[n].total, chips = $('#tf');
    drawers.forEach((d, i) => { d.classList.toggle('in', i <= n); d.setAttribute('aria-pressed', i === n); });
    $('#tn').textContent = 'Tier ' + n + ': ' + tiers[n].n;
    $('#td').textContent = all + ' functions in all. ' + (tiers[n].added ? 'This drawer adds:' : 'This drawer lists:');
    chips.replaceChildren();
    for (const [dll, names] of Object.entries(tiers[n].f)) {
      const title = document.createElement('b');
      title.textContent = dll;
      chips.append(title, ...names.map(name => Object.assign(document.createElement('code'), {textContent: name})));
    }
    for (const [dll, names] of Object.entries(tiers[n].r || {})) {
      const title = document.createElement('b');
      title.textContent = dll + ' (resolved)';
      chips.append(title, ...names.map(name => Object.assign(document.createElement('code'), {textContent: name})));
    }
    $('#tc').textContent = 'impossible_add_program(Hello ' + (n ? 'WINDOW' : 'CONSOLE') + ' TIER ' + n + ' SOURCES src/main.c)';
  };
  drawers.forEach((d, i) => d.onclick = () => open(i));
  open(1);
  $('#cmp').oninput = e => $('.cmp').style.setProperty('--x', e.target.value + '%');
}

document.documentElement.dataset.ran = ''; /* the last line: without it a page hides the controls that nothing would answer */
