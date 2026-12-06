'use strict';
/* Twofold: money, together. Vanilla JS, no build step. Core: helpers, API, sheets, transactions, review, settings, router.
   Pages live in home.js, plan.js, activity.js, savings.js; charts in charts.js; first run in onboard.js. */
let S = null, ROUTE = 'home', SUB = 'tx', BUSY = false;
const UI = { month: null, pmonth: null, stack: [], local: true, q: '', who: 'All', line: '', acct: '', hidden: false, rmonth: null, cache: {} };
const $ = (id) => document.getElementById(id);
const PARAMS = new URLSearchParams(location.search);
const PREVIEW = /^\d{4}-\d{2}-\d{2}$/.test(PARAMS.get('date') || '') ? PARAMS.get('date') : null;
const REDUCED = matchMedia('(prefers-reduced-motion: reduce)').matches;
const VIEWS = {};

// ---------- formatting ----------
const nf0 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });
const nf2 = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fmt = (v) => (v < -0.5 ? '−' : '') + '$' + nf0.format(Math.abs(Math.round(v || 0)));
const fmt2 = (v) => (v < 0 ? '−' : '') + '$' + nf2.format(Math.abs(v || 0));
const fmtk = (v) => (Math.abs(v) >= 1000 ? (v < 0 ? '−' : '') + '$' + (Math.abs(v) / 1000).toFixed(Math.abs(v) >= 10000 ? 0 : 1).replace('.0', '') + 'k' : fmt(v));
const day = (s) => new Date(s + 'T12:00:00');
const iso = (d) => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
const addDays = (s, n) => { const d = day(s); d.setDate(d.getDate() + n); return iso(d); };
const short = (s) => day(s).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
const weekdayName = (s) => day(s).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
const monthWord = (m) => day(m + '-01').toLocaleDateString('en-US', { month: 'long' });
const monthShort = (m) => day(m + '-01').toLocaleDateString('en-US', { month: 'short' });
const monthYear = (m) => day(m + '-01').toLocaleDateString('en-US', { month: 'short', year: 'numeric' });
const nextMonth = (m, n = 1) => iso(new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)) - 1 + n, 1)).slice(0, 7);
const daysIn = (m) => new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)), 0).getDate();
const daysUntil = (s) => Math.round((day(s) - day(S.today)) / 864e5);
const inDays = (s) => { const n = daysUntil(s); return n <= 0 ? 'Today' : n === 1 ? 'Tomorrow' : `in ${n} days`; };
const sum = (a, f = (t) => t.amount) => a.reduce((s, x) => s + f(x), 0);
const cleanName = (s) => (s || '').replace(/\s+(DES:|ID:|INDN:|CO ID:|PPD|Conf#).*$/i, '').replace(/\s{2,}/g, ' ').trim();
const title = (s) => { const c = cleanName(s); return c === c.toUpperCase() ? c.toLowerCase().replace(/\b[a-z]/g, (m) => m.toUpperCase()) : c; };
const thisMonth = () => S.today.slice(0, 7);
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
const isManual = () => S.settings.mode === 'manual';

// ---------- DOM ----------
function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') e.className = v; else if (k === 'text') e.textContent = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'style') Object.entries(v).forEach(([p, x]) => e.style.setProperty(p, x));
    else if (k === 'value') e.value = v; else e.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat(Infinity)) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(String(c)));
  return e;
}
const svgEl = (tag, attrs = {}) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const [k, v] of Object.entries(attrs)) if (v != null) e.setAttribute(k, v); return e; };
const ICONS = {
  gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
  left: 'M15 18l-6-6 6-6', right: 'M9 18l6-6-6-6', plus: 'M12 5v14M5 12h14', check: 'M5 12.5l4.5 4.5L19 7.5', x: 'M6 6l12 12M18 6 6 18',
  share: 'M12 3v12M8 7l4-4 4 4M5 12v8h14v-8', home: 'M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z',
  plan: 'M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01', activity: 'M7 7h13l-3-3M17 17H4l3 3',
  savings: 'M19 11.5c0-3.6-3.1-6.5-7-6.5s-7 2.9-7 6.5c0 1.8.8 3.4 2 4.6V19h3v-1.3c.6.2 1.3.3 2 .3s1.4-.1 2-.3V19h3v-2.9c.6-.6 1.1-1.3 1.4-2.1H21v-3.5h-2zM15.5 10.5h.01M10 8.5h4',
  search: 'M11 18a7 7 0 1 1 0-14 7 7 0 0 1 0 14zM20 20l-4-4', bank: 'M3 9l9-5 9 5M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 21h18',
  bolt: 'M13 2 4 14h7l-1 8 9-12h-7z', fuel: 'M4 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16M3 21h12M4 10h10M14 8h2a2 2 0 0 1 2 2v6a1.5 1.5 0 0 0 3 0V9l-3-3',
  cart: 'M3 4h2l2.4 11.2a1 1 0 0 0 1 .8h8.9a1 1 0 0 0 1-.8L20 8H6M9 20h.01M17 20h.01', pulse: 'M3 12h4l2-4 4 8 2-4h6',
  car: 'M5 17v-5l2-5h10l2 5v5M3 17h18v2h-3M6 19H3M5 12h14M7.5 14.5h.01M16.5 14.5h.01', heart: 'M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z',
  receipt: 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6', bag: 'M5 8h14l-1 12H6zM9 8V6a3 3 0 0 1 6 0v2',
  fork: 'M7 3v8M5 3v5a2 2 0 0 0 4 0V3M7 11v10M17 3c-2 0-3 2-3 5s1 4 3 4v9', repeat: 'M17 2l3 3-3 3M4 11V9a4 4 0 0 1 4-4h12M7 22l-3-3 3-3M20 13v2a4 4 0 0 1-4 4H4',
  flag: 'M5 21V4h11l-2 4 2 4H5', card: 'M3 6h18v12H3zM3 10h18M7 15h4', spark: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.7 1.8 1.8.7-1.8.7L19 21l-.7-1.8-1.8-.7 1.8-.7z', trend: 'M3 17l6-6 4 4 8-8M15 7h6v6',
  calendar: 'M4 6h16v15H4zM4 10h16M8 3v4M16 3v4', note: 'M4 4h16v12H9l-5 4z', split: 'M12 3v6M12 9l-6 6v6M12 9l6 6v6',
  link: 'M14 4h6v6M20 4l-9 9M18 14v6H4V6h6', income: 'M12 3v12M7 10l5 5 5-5M4 20h16', move: 'M7 4v16M4 17l3 3 3-3M17 20V4M14 7l3-3 3 3',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0', bell: 'M6 16v-5a6 6 0 0 1 12 0v5l2 2H4zM10 21a2 2 0 0 0 4 0',
  sync: 'M20 12a8 8 0 1 1-2.4-5.7M20 4v4.5h-4.5', eye: 'M3 3l18 18M10.6 6.1A10 10 0 0 1 12 6c5 0 9 6 9 6a17 17 0 0 1-3 3.5M6.6 6.6C4.4 8 3 12 3 12s4 6 9 6a9 9 0 0 0 4.4-1.1',
};
const LINE_ICONS = { Mortgage: 'home', Utilities: 'bolt', 'Gas & tolls': 'fuel', 'Groceries & household': 'cart', 'Car insurance': 'car',
  Health: 'heart', 'Other bills': 'receipt', Shopping: 'bag', Dining: 'fork', Subscriptions: 'repeat' };
function icon(name, cls = 'ico') {
  const s = svgEl('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
  s.append(svgEl('path', { d: ICONS[name] || ICONS.receipt, fill: 'none', stroke: 'currentColor', 'stroke-width': 2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
  return el('span', { class: cls }, s);
}
const GROUPS = { needs: ['Needs', 'need'], wants: ['Wants', 'want'], saved: ['Saved', 'save'] };
const lineInfo = (name) => (S.lines || []).find((l) => l.name === name) || {};
const lineTone = (name) => (GROUPS[lineInfo(name).grp] || GROUPS.wants)[1];
const lineGlyph = (name) => { const l = lineInfo(name); return LINE_ICONS[name] || (l.owner ? 'spark' : l.src === 'hysa' ? 'savings' : l.src === 'invest' ? 'trend' : l.grp === 'needs' ? 'receipt' : l.grp === 'saved' ? 'savings' : 'bag'); };
const lineIcon = (name) => el('span', { class: 'lico ' + lineTone(name) }, icon(lineGlyph(name)));
// Empty-state illustrations: flat vector shapes in the brand colors (they follow light and dark through CSS)
const ART = {
  tx: '<ellipse cx="100" cy="128" rx="56" ry="6" class="i3"/><rect x="56" y="18" width="88" height="104" rx="16" class="i4 is"/><rect x="70" y="34" width="22" height="22" rx="7" class="i1"/><rect x="98" y="38" width="32" height="6" rx="3" class="i3"/><rect x="98" y="48" width="20" height="5" rx="2.5" class="i3"/><rect x="70" y="64" width="22" height="22" rx="7" class="i2"/><rect x="98" y="68" width="32" height="6" rx="3" class="i3"/><rect x="98" y="78" width="20" height="5" rx="2.5" class="i3"/><rect x="70" y="94" width="22" height="14" rx="6" class="i3"/><circle cx="144" cy="104" r="17" class="i1"/><path d="M144 96v16M136 104h16" class="iw"/>',
  done: '<ellipse cx="100" cy="128" rx="58" ry="6" class="i3"/><rect x="44" y="40" width="112" height="70" rx="18" class="i3" transform="rotate(-7 100 75)"/><rect x="44" y="34" width="112" height="70" rx="18" class="i4 is"/><circle cx="100" cy="69" r="23" class="ig"/><path d="M89 69l8 8 15-15" class="iw"/><circle cx="36" cy="30" r="5" class="i2"/><circle cx="166" cy="28" r="3.5" class="i1"/><circle cx="170" cy="104" r="6" class="i2"/><circle cx="28" cy="96" r="3" class="i1"/>',
  cal: '<ellipse cx="100" cy="130" rx="54" ry="6" class="i3"/><rect x="50" y="26" width="100" height="96" rx="18" class="i4 is"/><path d="M50 44a18 18 0 0 1 18-18h64a18 18 0 0 1 18 18v8H50z" class="i1"/><rect x="72" y="16" width="7" height="20" rx="3.5" class="i2"/><rect x="121" y="16" width="7" height="20" rx="3.5" class="i2"/><g class="i3"><rect x="64" y="64" width="14" height="14" rx="4"/><rect x="86" y="64" width="14" height="14" rx="4"/><rect x="108" y="64" width="14" height="14" rx="4"/><rect x="64" y="88" width="14" height="14" rx="4"/><rect x="86" y="88" width="14" height="14" rx="4"/></g><circle cx="148" cy="112" r="16" class="ig"/><path d="M141 112l5 5 9-9" class="iw"/>',
  goal: '<path d="M20 124c22-34 52-50 80-50s58 16 80 50z" class="i3"/><rect x="97" y="22" width="5" height="62" rx="2.5" class="i2"/><path d="M102 24h40l-9 12 9 12h-40z" class="i1"/><circle cx="62" cy="102" r="11" class="io"/><circle cx="62" cy="102" r="5" class="i4"/><circle cx="140" cy="104" r="9" class="ig"/><circle cx="140" cy="104" r="4" class="i4"/><circle cx="40" cy="40" r="4" class="i2"/><circle cx="166" cy="62" r="3" class="i1"/>',
  hello: '<circle cx="100" cy="70" r="58" class="i3"/><rect x="44" y="38" width="76" height="76" rx="27" class="i1 o6" transform="rotate(-12 82 76)"/><rect x="80" y="34" width="76" height="76" rx="27" class="i2 o8" transform="rotate(12 118 72)"/><circle cx="36" cy="28" r="5" class="io"/><circle cx="168" cy="36" r="4" class="ig"/><circle cx="160" cy="118" r="6" class="i2"/>',
};
function art(name) { const s = svgEl('svg', { viewBox: '0 0 200 140', class: 'art', 'aria-hidden': 'true' }); s.innerHTML = ART[name]; return s; }
const empty = (name, head, text, action) => el('div', { class: 'empty' }, art(name), el('p', { class: 'empty-t', text: head }), text ? el('p', { class: 'muted', text }) : null, action || null);
const iconBtn = (ic, label, onclick, cls = '') => el('button', { type: 'button', class: 'icon-btn ' + cls, 'aria-label': label, title: label, onclick }, icon(ic));
const btn = (text, onclick, cls = '') => el('button', { type: 'button', class: 'btn ' + cls, onclick }, text);
function toast(msg, ms = 3500, undo) {
  const t = $('toast'); clearTimeout(toast.t);
  t.replaceChildren(...[el('span', { text: msg }), undo ? el('button', { type: 'button', class: 'undo', onclick: () => { t.hidden = true; clearTimeout(toast.t); undo(); } }, 'Undo') : null].filter(Boolean));
  t.hidden = false; toast.t = setTimeout(() => (t.hidden = true), ms);
}
const fail = (x) => { if (x && x.message !== 'Locked') toast(x.message || String(x), 6000); };
// The big number: "$" at 55% and top-aligned, no cents
function bigNum(v, cls = '') {
  const n = el('div', { class: 'big ' + cls, 'aria-label': fmt(v) });
  const draw = (x) => n.replaceChildren(x < -0.5 ? '−' : '', el('span', { class: 'cur', text: '$' }), nf0.format(Math.abs(Math.round(x))));
  draw(v); if (!REDUCED && !UI.drawn) { const t0 = performance.now(); (function step(t) { const k = Math.min(1, (t - t0) / 400); draw(v * (1 - Math.pow(1 - k, 3))); if (k < 1) requestAnimationFrame(step); })(t0); }
  return n;
}
// Merchant logo (saved locally by the sync), else the category glyph on its color: income an arrow in, transfers two arrows. Letters are only for people.
const CAT_LINE = { Housing: 'Mortgage', Utilities: 'Utilities', 'Gas & auto': 'Gas & tolls', Groceries: 'Groceries & household', Health: 'Health', Insurance: 'Car insurance', 'Taxes & fees': 'Other bills', Shopping: 'Shopping', Dining: 'Dining', Subscriptions: 'Subscriptions' };
function glyph(t) {
  const cat = t.cat || '', line = t.line || CAT_LINE[cat];
  if (t.private) return ['spark', 'want'];
  if (t.parts) return ['split', 'need'];
  if (/^(Transfers|Card payments|Saving & investing)$/.test(cat) || t.kind === 'card') return ['move', 'gl-ink'];
  if (t.amount < 0 || /^Pay:/.test(cat) || cat === 'Income') return ['income', 'save'];
  if (t.isbig) return ['bag', 'want'];
  if (line) return [lineGlyph(line), lineInfo(line).grp || !LINE_ICONS[line] ? lineTone(line) : ['Shopping', 'Dining', 'Subscriptions'].includes(line) ? 'want' : 'need'];
  return ['receipt', 'gl-ink'];
}
function logo(t, size = '') {
  if (t.logo && !isManual() && !t.private) return el('img', { class: 'logo ' + size, src: '/static/logos/' + t.logo, alt: '', loading: 'lazy' });
  const [ic, tone] = glyph(t);
  return el('span', { class: `logo gl ${tone} ${size}`, 'aria-hidden': 'true' }, icon(ic));
}
const person = (n) => (S.household.people || []).find((p) => p.name === n);
const who = (t) => { const o = t.owner || 'Joint', p = person(o); return el('span', { class: 'who', title: o, 'aria-label': o, text: p ? p.initial : o[0], style: p && p.color ? { background: p.color + '38' } : null }); };

// ---------- API ----------
async function post(path, body = {}) {
  const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Money': '1' }, body: JSON.stringify(body), credentials: 'same-origin' });
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== '/api/login') { showLock(j.passcode); throw new Error('Locked'); }
  if (!r.ok) throw new Error(j.error || 'Something went wrong.');
  return j;
}
async function get(path) {
  const r = await fetch(path + (PREVIEW ? (path.includes('?') ? '&' : '?') + 'date=' + PREVIEW : ''), { credentials: 'same-origin' });
  if (r.status === 401) { showLock((await r.json()).passcode); throw new Error('Locked'); }
  if (!r.ok) throw new Error('Twofold could not load (' + r.status + ').');
  return r.json();
}
async function load() {
  S = await get('/api/state');
  UI.cache = {};
  if (S.fresh && !S.settings.onboarded && typeof onboard === 'function') return onboard();
  render();
  if (!UI.drawn) { UI.drawn = true; wins(); if (S.household.names.length > 1 && !S.who) whoSheet(true); }
}

// ---------- sheets: detail slides up; back goes one level, Done closes ----------
function openSheet(t, build) { if (!UI.stack.length) UI.focus = document.activeElement; UI.stack.push({ t, build }); drawSheet(true); }
const backSheet = () => { UI.stack.pop(); drawSheet(); };
function closeSheet() { UI.stack = []; drawSheet(); if (UI.focus && UI.focus.isConnected) UI.focus.focus(); }
const backOrClose = () => (UI.stack.length > 1 ? backSheet() : closeSheet());
// A focused input that gets removed fires change/blur, which can ask for a redraw mid-redraw: run that one right after.
const once = (f) => { let on = false; const g = (...a) => { if (on) return void setTimeout(() => g(...a)); on = true; try { return f(...a); } finally { on = false; } }; return g; };
const drawSheet = once((fresh) => {
  let w = $('sheet');
  if (!UI.stack.length) { if (w) { if (REDUCED) w.remove(); else { w.id = ''; w.classList.add('out'); w.firstChild.style.transform = 'translateY(100%)'; setTimeout(() => w.remove(), 220); } } return; }
  const top = UI.stack[UI.stack.length - 1], isNew = !w, name = typeof top.t === 'function' ? top.t() : top.t;
  if (isNew) { w = el('div', { id: 'sheet', class: 'sheet-wrap in', onclick: (e) => { if (e.target === w) closeSheet(); } }); document.body.append(w); }
  const keep = w.querySelector('.sheet-b'), y = keep && !fresh ? keep.scrollTop : 0;
  const s = el('section', { class: 'sheet' + (isNew ? ' in' : ''), role: 'dialog', 'aria-modal': 'true', 'aria-label': name, tabindex: '-1' }, el('div', { class: 'grab', 'aria-hidden': 'true' }),
    el('header', { class: 'sheet-h' }, UI.stack.length > 1 ? iconBtn('left', 'Back', backSheet) : el('span', { class: 'icon-btn' }),
      el('h2', { text: name }), el('button', { type: 'button', class: 'done', onclick: closeSheet }, 'Done')),
    el('div', { class: 'sheet-b' }, ...[].concat(top.build()).filter(Boolean)));
  w.replaceChildren(s); dragDown(s);
  s.querySelector('.sheet-b').scrollTop = y;
  if (fresh || isNew) (s.querySelector('input:not([type=range])') || s).focus({ preventScroll: true });
});
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && UI.stack.length) closeSheet(); });
// Drag the top of a sheet down: past 120px or a quick flick closes it, otherwise it springs back
function dragDown(s) {
  let y0 = null, dy = 0, t0 = 0, id = null;
  const h = s.querySelector('.sheet-h'), zone = [s.firstChild, h];
  zone.forEach((z) => z.addEventListener('pointerdown', (e) => { if (e.button || e.target.closest('button')) return; y0 = e.clientY; t0 = e.timeStamp; dy = 0; id = e.pointerId; z.setPointerCapture(id); s.classList.add('dragging'); }));
  const move = (e) => { if (y0 == null || e.pointerId !== id) return; dy = Math.max(0, e.clientY - y0); s.style.transform = `translateY(${dy}px)`; };
  const end = (e) => { if (y0 == null) return; const v = dy / Math.max(1, e.timeStamp - t0); y0 = null; s.classList.remove('dragging');
    if (dy > 120 || (v > 0.6 && dy > 30)) closeSheet(); else s.style.transform = ''; };
  zone.forEach((z) => { z.addEventListener('pointermove', move); z.addEventListener('pointerup', end); z.addEventListener('pointercancel', end); });
}
// Swipe a row: right past 96px runs onRight, left runs onLeft; the buttons stay for keyboard and screen readers
function swipeRow(li, fg, onRight, onLeft) {
  let x0 = null, y0 = 0, dx = 0, on = false, id = null;
  li.addEventListener('pointerdown', (e) => { if (e.button) return; x0 = e.clientX; y0 = e.clientY; dx = 0; on = false; id = e.pointerId; });
  li.addEventListener('pointermove', (e) => {
    if (x0 == null || e.pointerId !== id) return; const mx = e.clientX - x0, my = e.clientY - y0;
    if (!on) { if (Math.abs(my) > 12 && Math.abs(my) > Math.abs(mx)) { x0 = null; return; } if (Math.abs(mx) < 10) return; on = true; li.setPointerCapture(id); li.classList.add('swiping'); }
    dx = mx; fg.style.transform = `translateX(${dx}px)`; li.dataset.dir = dx > 0 ? 'r' : 'l'; li.classList.toggle('arm', Math.abs(dx) > 96);
  });
  const end = () => { if (x0 == null) return; x0 = null; if (!on) return; on = false; li.classList.remove('swiping', 'arm'); li.swiped = true; setTimeout(() => (li.swiped = false));
    if (dx > 96) { fg.style.transform = 'translateX(105%)'; setTimeout(onRight, REDUCED ? 0 : 180); } else { fg.style.transform = ''; if (dx < -96) onLeft(); } };
  li.addEventListener('pointerup', end);
  li.addEventListener('pointercancel', () => { x0 = null; on = false; fg.style.transform = ''; li.classList.remove('swiping', 'arm'); });
  li.addEventListener('click', (e) => { if (li.swiped) { e.stopPropagation(); e.preventDefault(); } }, true);
}
function formSheet(t, fields, save, extra) {
  openSheet(t, () => { const f = el('form', { class: 'form', onsubmit: async (e) => { e.preventDefault(); const v = {}; for (const x of fields) v[x.name] = f.elements[x.name].type === 'checkbox' ? f.elements[x.name].checked : f.elements[x.name].value;
    try { await save(v); } catch (x) { fail(x); } } },
    ...fields.map((x) => x.type === 'select' ? el('label', { class: 'field' }, el('span', { text: x.label }), el('select', { name: x.name }, ...x.options.map((o) => el('option', { value: Array.isArray(o) ? o[0] : o, selected: (Array.isArray(o) ? o[0] : o) === x.value }, Array.isArray(o) ? o[1] : o))))
      : el('label', { class: 'field' }, el('span', { text: x.label }), el('input', { name: x.name, type: x.type || 'text', value: x.value, placeholder: x.placeholder, step: x.step || (x.type === 'number' ? 'any' : null), min: x.min, inputmode: x.type === 'number' ? 'decimal' : null, required: x.required, maxlength: x.max }))),
    extra ? extra() : null, el('button', { type: 'submit', class: 'btn primary wide' }, 'Save'));
  return f; });
}
const numberSheet = (t, value, help, save) => formSheet(t, [{ name: 'n', label: t, type: 'number', value: Math.round(value), min: 0 }], async (v) => { await save(Number(v.n) || 0); backOrClose(); }, help ? () => el('p', { class: 'muted', text: help }) : null);

// ---------- transactions: rows, the transaction sheet, splits and notes ----------
const lineName = (t) => (t.parts ? 'Split · ' + t.parts.length + ' lines' : t.line || (t.isbig ? 'Big one-off, not counted' : t.hidden ? 'Hidden' : t.amount < 0 ? (/^Pay:/.test(t.cat) || t.cat === 'Income' ? 'Income' : 'Money in') : t.cat === 'Card payments' ? 'Card payment' : t.cat === 'Transfers' || t.cat === 'Saving & investing' ? 'Transfer' : t.cat));
function txRow(t, onclick = () => txnSheet(t), sub) {
  return el('button', { type: 'button', class: 'tx' + (t.pending ? ' pending' : '') + (t.hidden ? ' hid' : ''), onclick },
    logo(t), el('span', { class: 'tx-m' }, el('span', { class: 'tx-n', text: title(t.merchant || t.name) }),
      el('span', { class: 'tx-l', text: (t.pending ? 'Pending · ' : '') + (sub || lineName(t)) + (t.notes ? ' · Note' : '') })),
    el('span', { class: 'tx-a' + (t.amount < 0 ? ' pos' : ''), text: (t.amount < 0 ? '+' : '') + fmt2(Math.abs(t.amount)) }), who(t));
}
const txById = (id) => S.txns.find((t) => t.id === id);
const spendLines = () => (S.lines || []).filter((l) => !l.hidden && l.grp !== 'saved');
const canFun = (t) => S.settings.fun && S.settings.fun.on && S.who && !t.private && t.amount > 0 && (!t.owner || t.owner === S.who) && (!t.fun || t.fun === S.who);
function txnSheet(t0) {
  openSheet(() => title((txById(t0.id) || t0).merchant || t0.name), () => { const t = txById(t0.id) || t0, name = cleanName(t.merchant || t.name);
    const acct = (S.all_accounts || []).find((a) => a.account_id === t.account_id);
    const toggle = (label, on, f) => el('div', { class: 'row pick' }, el('span', { class: 'name', text: label }), el('button', { type: 'button', class: 'switch', role: 'switch', 'aria-checked': String(!!on), 'aria-label': label, onclick: () => f(!on).then(load).catch(fail) }, el('i')));
    const mine = (t.notes || []).find((n) => n.who === (S.who || 'Us')); let editing = false;
    const note = el('input', { name: 'note', placeholder: mine ? 'Change your note' : 'Add a note for both of you', maxlength: 280, 'aria-label': 'Note' });
    return [
      el('div', { class: 'tx-head' }, logo(t, 'lg'), el('div', { class: 'big sm' + (t.amount < 0 ? ' pos' : '') }, (t.amount < 0 ? '+' : '') + fmt2(Math.abs(t.amount))),
        el('p', { class: 'muted', text: [weekdayName(t.date), acct ? acct.name : '', t.owner || 'Joint', t.pending ? 'Pending' : ''].filter(Boolean).join(' · ') })),
      t.private ? el('p', { class: 'muted center', text: `${t.fun}'s fun money. No questions asked.` }) : [
        el('div', { class: 'group' },
          t.amount > 0 && !t.parts ? el('button', { type: 'button', class: 'row pick', onclick: () => pickLine(t) }, el('span', { class: 'name', text: 'Line' }), el('span', { class: 'muted', text: t.line || lineName(t) }), icon('right', 'ico chev')) : null,
          t.amount > 0 && !t.isbig ? el('button', { type: 'button', class: 'row pick' + (t.parts ? ' tall' : ''), onclick: () => splitSheet(t) }, el('span', { class: 'name' }, t.parts ? `Split into ${t.parts.length} lines` : 'Split across lines',
            t.parts ? el('span', { class: 'muted small block', text: t.parts.map((p) => `${p.line} ${fmt(p.amount)}`).join(' · ') }) : null), icon('right', 'ico chev')) : null,
          canFun(t) ? toggle('Mine: fun money', t.fun === S.who, (on) => post('/api/txn', { id: t.id, fun: on ? S.who : null })) : null,
          t.amount > 0 ? toggle('Not spending (transfer)', t.cat === 'Transfers', (on) => post('/api/txn', { id: t.id, category: on ? 'Transfers' : null })) : null,
          t.amount > 0 ? toggle('Big one-off (not in the plan)', t.isbig, (on) => post('/api/txn', { id: t.id, big: on ? 1 : t.amount >= 1000 ? 0 : null })) : null,
          toggle('Hide', t.hidden, (on) => post('/api/txn', { id: t.id, hidden: on ? 1 : null }).then(() => { if (on) toast('Hidden', 5000, () => post('/api/txn', { id: t.id, hidden: null }).then(load).catch(fail)); })),
          t.manual ? el('button', { type: 'button', class: 'row pick danger-text', onclick: () => post('/api/manual-txn', { id: t.id, delete: true }).then(() => { closeSheet(); return load(); }).catch(fail) }, el('span', { class: 'name', text: 'Delete' })) : null),
        el('h3', { text: 'Notes' }),
        (t.notes || []).length ? el('ul', { class: 'notes' }, ...t.notes.map((n) => el('li', {}, el('span', { class: 'who', text: (person(n.who) || {}).initial || n.who[0] }), el('span', { class: 'grow wrap', text: n.note }), el('span', { class: 'muted', text: short(n.at.slice(0, 10)) + ' ' + new Date(n.at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }) }),
          n === mine ? el('button', { type: 'button', class: 'link sm-l', onclick: () => { editing = true; note.value = n.note; note.focus(); } }, 'Edit') : null))) : null,
        el('form', { class: 'note-f', onsubmit: (e) => { e.preventDefault(); if (!note.value.trim() && !editing) return; post('/api/note', { id: t.id, note: note.value }).then(() => { toast(note.value ? 'Note saved' : 'Note removed'); return load(); }).catch(fail); } }, note, el('button', { type: 'submit', class: 'btn sm' }, 'Save'))],
    ]; });
}
function pickLine(t) {
  const name = cleanName(t.merchant || t.name), nice = title(name);
  openSheet('Which line?', () => el('div', { class: 'lines group' }, ...spendLines().filter((l) => !l.owner).map((l) => el('button', { type: 'button', class: 'row pick', onclick: () =>
    openSheet(`Always for ${nice}?`, () => [el('p', { class: 'muted', text: `Put ${nice} in ${l.name}.` }),
      btn(`Yes, always for ${nice}`, () => change(t, LINE_CAT[l.name] || 'Shopping', name), 'primary wide'), btn('Just this once', () => change(t, LINE_CAT[l.name] || 'Shopping'), 'wide')]) },
  lineIcon(l.name), el('span', { class: 'name', text: l.name }), t.line === l.name ? icon('check', 'ico ok') : null))));
}
const LINE_CAT = { Mortgage: 'Housing', Utilities: 'Utilities', 'Gas & tolls': 'Gas & auto', 'Groceries & household': 'Groceries',
  'Car insurance': 'Insurance', Health: 'Health', 'Other bills': 'Taxes & fees', Shopping: 'Shopping', Dining: 'Dining', Subscriptions: 'Subscriptions' };
async function change(t, category, rule) {
  try {
    if (rule && rule.length >= 3) await post('/api/rule', { match: rule, category }); else await post('/api/txn', { id: t.id, category });
    await post('/api/review', { ids: [t.id] }); UI.stack.splice(-2); await load(); toast('Changed');
  } catch (x) { fail(x); }
}
function splitSheet(t) {
  const parts = t.parts ? t.parts.map((p) => ({ ...p })) : [{ line: t.line || 'Shopping', amount: t.amount }, { line: '', amount: 0 }];
  openSheet('Split ' + fmt2(t.amount), () => {
    const left = Math.round((t.amount - sum(parts)) * 100) / 100, opts = spendLines().filter((l) => !l.owner);
    return [el('div', { class: 'group' }, ...parts.map((p, i) => el('div', { class: 'row pick split-r' },
      el('select', { 'aria-label': 'Line', onchange: (e) => { p.line = e.target.value; } }, el('option', { value: '' }, 'Pick a line'), ...opts.map((l) => el('option', { value: l.name, selected: p.line === l.name }, l.name))),
      el('input', { type: 'number', step: '0.01', inputmode: 'decimal', 'aria-label': 'Amount', value: p.amount || '', onchange: (e) => { p.amount = Number(e.target.value) || 0; drawSheet(); } }),
      parts.length > 2 ? iconBtn('x', 'Remove', () => { parts.splice(i, 1); drawSheet(); }, 'sm') : null))),
    el('p', { class: 'muted' + (Math.abs(left) > 0.009 ? ' neg' : ''), text: Math.abs(left) > 0.009 ? `${fmt2(left)} left to assign` : 'Adds up.' }),
    btn('Add a line', () => { parts.push({ line: '', amount: Math.max(0, left) }); drawSheet(); }, 'wide'),
    btn('Save split', () => post('/api/split', { id: t.id, parts }).then(() => { backSheet(); return load(); }).catch(fail), 'primary wide'),
    t.parts ? btn('Remove the split', () => post('/api/split', { id: t.id, parts: [] }).then(() => { backSheet(); return load(); }).catch(fail), 'wide danger') : null];
  });
}

// ---------- Review: new charges to OK ----------
const toReview = () => { const since = addDays(S.today, -30); return S.txns.filter((t) => (t.line || t.isbig) && !t.pending && !t.reviewed && !t.private && t.date >= since && t.date <= S.today).sort((a, b) => b.date.localeCompare(a.date)); };
const setReviewed = (ids, v) => { S.txns.forEach((t) => { if (ids.includes(t.id)) t.reviewed = v; }); render(); if (UI.stack.length) drawSheet(); };
async function markReviewed(ids, msg = 'Looks right') {
  await post('/api/review', { ids }); setReviewed(ids, S.today);
  toast(msg, 5000, () => post('/api/review', { ids, undo: true }).then(() => setReviewed(ids, null)).catch(fail));
}
function reviewList(list) {
  return el('ul', { class: 'list review' }, ...list.map((t) => {
    const ok = () => markReviewed([t.id]).catch(fail);
    const fg = el('div', { class: 'rv-fg' },
      el('div', { class: 'rv-top' }, logo(t), el('span', { class: 'grow' }, el('span', { class: 'tx-n', text: title(t.merchant || t.name) }), el('span', { class: 'tx-l', text: short(t.date) + ' · ' + lineName(t) })),
        el('span', { class: 'money', text: fmt2(t.amount) }), who(t)),
      el('div', { class: 'rv-acts' }, btn('Looks right', (e) => { e.currentTarget.closest('li').classList.add('gone'); setTimeout(ok, REDUCED ? 0 : 200); }, 'sm ok'),
        btn('Change', () => pickLine(t), 'sm ghost'), canFun(t) && t.fun !== S.who ? btn('Fun money', () => post('/api/txn', { id: t.id, fun: S.who }).then(() => post('/api/review', { ids: [t.id] })).then(load).catch(fail), 'sm ghost') : null));
    const li = el('li', { 'data-id': t.id }, el('div', { class: 'rv-under', 'aria-hidden': 'true' }, el('span', {}, icon('check'), 'Looks right'), el('span', {}, 'Change', icon('right'))), fg);
    swipeRow(li, fg, ok, () => pickLine(t)); return li;
  }));
}
function reviewSheet() {
  openSheet(() => (toReview().length ? plural(toReview().length, 'charge') + ' to check' : 'Review'), () => { const list = toReview();
    if (!list.length) return empty('done', 'All caught up', 'Every charge is checked. New ones show up here.');
    return [reviewList(list), el('div', { class: 'sticky-b' }, btn('All look right', () => markReviewed(list.map((t) => t.id), 'All checked').then(closeSheet, fail), 'primary wide'))]; });
}

// ---------- Settings ----------
function settingsSheet() {
  const row = (label, value, onclick, ic) => el('button', { type: 'button', class: 'row pick', onclick }, ic ? lineIconRaw(ic, { income: 'save', savings: 'save', spark: 'want', bell: 'bad' }[ic] || 'need') : null, el('span', { class: 'name', text: label }), value != null ? el('span', { class: 'muted', text: value }) : null, icon('right', 'ico chev'));
  const sw = (label, on, f) => el('div', { class: 'row pick' }, el('span', { class: 'name', text: label }), el('button', { type: 'button', class: 'switch', role: 'switch', 'aria-checked': String(!!on), 'aria-label': label, onclick: () => f(!on).then(load).catch(fail) }, el('i')));
  openSheet('Settings', () => {
    const it = S.items || [], fun = S.settings.fun || {}, M = S.months[thisMonth()] || {};
    return [
      el('h3', { text: 'Plan' }), el('div', { class: 'group' },
        row('Income per month', fmt((M.income || {}).total || 0), incomeSheet, 'income'),
        row('Lines and numbers', null, () => { closeSheet(); location.hash = '#plan'; }, 'plan'),
        row('Emergency fund target', fmt(efund()), () => numberSheet('Emergency fund target', efund(), 'About 6 months of needs. Money above this fills your goals.', (n) => post('/api/settings', { efund: n }).then(load)), 'savings')),
      el('h3', { text: 'Household' }), el('div', { class: 'group' },
        row('People', S.household.names.join(' & ') || 'Add names', householdSheet, 'user'),
        S.household.names.length > 1 ? row('This device', S.who || 'Pick', () => whoSheet(), 'user') : null,
        row('Fun money', fun.on ? fmt(((fun.amounts || {})[S.household.names[0]]) || fun.amount || 150) + ' each' : 'Off', funSheet, 'spark')),
      el('h3', { text: 'Accounts' }), el('div', { class: 'group' },
        ...(isManual() ? [] : it.map((x) => el('div', { class: 'row pick' }, lineIconRaw('bank', 'need'), el('span', { class: 'name', text: x.institution }),
          x.error ? btn('Fix', () => linkBank(x.item_id), 'sm danger-text') : el('span', { class: 'muted sync-ok' }, syncedAt(), icon('check', 'ico ok'))))),
        el('div', { class: 'acts' }, isManual() ? null : btn('Sync now', (e) => syncNow(e.currentTarget), 'sm'), btn(isManual() ? 'Link your banks' : 'Link an account', () => linkBank(), 'sm'))),
      el('h3', { text: 'Alerts' }), el('div', { class: 'group' },
        sw('Mac notifications', S.settings.notify !== false, (on) => post('/api/settings', { notify: on })),
        row('Which alerts', null, alertsSheet, 'bell'), el('p', { class: 'muted small pad', text: 'Quiet from 9pm to 8am. Twofold syncs at 6:30 and 18:30.' })),
      el('h3', { text: 'App' }), el('div', { class: 'group' },
        row('Passcode', null, passcodeSheet),
        el('button', { type: 'button', class: 'row pick', onclick: () => post('/api/signout-all').then(() => toast('Signed out on every phone'), fail) }, el('span', { class: 'name', text: 'Sign out everywhere' })),
        el('a', { class: 'row pick', href: '/api/export.csv', download: 'twofold.csv' }, el('span', { class: 'name', text: 'Export CSV' }))),
      S.demo ? el('p', { class: 'muted center', text: 'Demo household. Made-up data.' }) : null,
    ];
  });
}
const syncedAt = () => (S.last_sync ? 'Synced ' + new Date(S.last_sync.at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }).replace(' ', '').toLowerCase() : '');
function alertsSheet() {
  openSheet('Alerts', () => [el('div', { class: 'group' }, ...Object.entries(S.kinds).map(([k, label]) => { const on = S.settings.alerts[k] !== false;
    return el('div', { class: 'row pick' }, el('span', { class: 'name', text: label }), el('button', { type: 'button', class: 'switch', role: 'switch', 'aria-checked': String(on), 'aria-label': label,
      onclick: () => post('/api/settings', { alerts: { ...S.settings.alerts, [k]: !on } }).then(load).catch(fail) }, el('i'))); })),
  el('p', { class: 'muted', text: 'Each alert shows on Home and as a Mac notification, once.' })]);
}
function whoSheet(first) {
  openSheet("Who's using this device?", () => [el('p', { class: 'muted', text: first ? 'So notes show who wrote them and fun money stays private. You can change it in Settings.' : 'Notes show who wrote them; fun money stays private.' }),
    el('div', { class: 'group' }, ...S.household.people.map((p) => el('button', { type: 'button', class: 'row pick', onclick: () => post('/api/who', { who: p.name }).then(() => { closeSheet(); return load(); }).catch(fail) },
      el('span', { class: 'who lg', style: { background: p.color, color: '#fff' }, text: p.initial }), el('span', { class: 'name', text: p.name }), S.who === p.name ? icon('check', 'ico ok') : null)))]);
}
function householdSheet() {
  const ppl = (S.household.people.length ? S.household.people : [{ name: '', initial: '', color: '#0A84FF' }]).map((p) => ({ ...p }));
  if (ppl.length < 2) ppl.push({ name: '', initial: '', color: '#FF375F' });
  const COLORS = ['#0A84FF', '#FF375F', '#30D158', '#BF5AF2', '#FF9F0A', '#64D2FF'];
  openSheet('People', () => [el('p', { class: 'muted', text: 'Both of you see everything, except each other’s fun money.' }),
    ...ppl.map((p, i) => el('div', { class: 'group person' },
      el('label', { class: 'field' }, el('span', { text: i ? 'Partner (optional)' : 'You' }), el('input', { value: p.name, maxlength: 20, onchange: (e) => { p.name = e.target.value.trim(); } })),
      el('label', { class: 'field' }, el('span', { text: 'Initial' }), el('input', { value: p.initial, maxlength: 2, onchange: (e) => { p.initial = e.target.value.trim(); } })),
      el('div', { class: 'swatches', role: 'radiogroup', 'aria-label': 'Color' }, ...COLORS.map((c) => el('button', { type: 'button', class: 'swatch', role: 'radio', 'aria-checked': String(p.color === c), 'aria-label': c, style: { background: c }, onclick: (e) => { p.color = c; e.currentTarget.parentNode.querySelectorAll('.swatch').forEach((s) => s.setAttribute('aria-checked', String(s === e.currentTarget))); } }))))),
    btn('Save', () => { const people = ppl.filter((p) => p.name).map((p) => ({ name: p.name, initial: (p.initial || p.name[0]).toUpperCase(), color: p.color }));
      if (!people.length) return toast('Add a name.');
      post('/api/settings', { household: { people, ...Object.fromEntries(people.map((p) => [p.name, { initial: p.initial, color: p.color }])) } }).then(() => { backSheet(); return load(); }).catch(fail); }, 'primary wide')]);
}
function funSheet() {
  const fun = { ...(S.settings.fun || {}) }, amounts = { ...(fun.amounts || {}) };
  openSheet('Fun money', () => [el('p', { class: 'muted', text: 'Each of you gets an amount a month, no questions asked. Your partner sees only how much is left, never where it went.' }),
    el('div', { class: 'group' }, el('div', { class: 'row pick' }, el('span', { class: 'name', text: 'Fun money' }), el('button', { type: 'button', class: 'switch', role: 'switch', 'aria-checked': String(!!fun.on), 'aria-label': 'Fun money', onclick: () => { fun.on = !fun.on; drawSheet(); } }, el('i'))),
      ...(fun.on ? S.household.names.map((n) => el('label', { class: 'row pick' }, el('span', { class: 'name', text: n }), el('input', { type: 'number', min: 0, step: 10, class: 'num', 'aria-label': n + ' per month', value: amounts[n] != null ? amounts[n] : fun.amount || 150, onchange: (e) => { amounts[n] = Number(e.target.value) || 0; } }))) : [])),
    el('p', { class: 'muted', text: 'Mark a charge as yours in Review or on the charge: "Mine: fun money".' }),
    btn('Save', () => post('/api/settings', { fun: { ...fun, amounts } }).then(() => { backSheet(); return load(); }).catch(fail), 'primary wide')]);
}
function passcodeSheet() {
  formSheet('Passcode', [UI.local ? null : { name: 'cur', label: 'Current passcode', type: 'password' }, { name: 'p1', label: 'New passcode (6+ characters)', type: 'password', required: true }, { name: 'p2', label: 'Again', type: 'password', required: true }].filter(Boolean),
    async (v) => { if (v.p1 !== v.p2) return toast("They don't match."); await post('/api/passcode', { passcode: v.p1, current: v.cur }); toast('Passcode saved. Phones sign in again.'); backSheet(); },
    () => el('p', { class: 'muted', text: 'For opening Twofold on your phones. This Mac never asks.' }));
}
function plaidScript() {
  return window.Plaid ? Promise.resolve() : new Promise((ok, bad) => { const s = el('script', { src: 'https://cdn.plaid.com/link/v2/stable/link-initialize.js' }); s.onload = ok; s.onerror = () => bad(new Error('Could not load Plaid. Check the internet connection.')); document.head.append(s); });
}
async function linkBank(itemId) {
  if (S.demo) return toast('Bank linking is off in the demo.');
  if (!S.has_keys) return toast('Add the Plaid keys on the Mac first: python3 -m money setup', 8000);
  try {
    await plaidScript();
    const { link_token } = await post('/api/link-token', itemId ? { item_id: itemId } : {});
    window.Plaid.create({ token: link_token,
      onSuccess: async (public_token, meta) => {
        if (itemId) { toast('Reconnected. Updating…'); await post('/api/sync'); return load(); }
        toast('Connected. Pulling transactions (about a minute)…', 90000);
        await post('/api/exchange', { public_token, institution: meta.institution && meta.institution.name });
        if (isManual()) await post('/api/settings', { mode: 'bank' });
        toast('All set'); load();
      },
      onExit: (err) => { if (err) toast('Plaid: ' + (err.display_message || err.error_message || err.error_code), 8000); } }).open();
  } catch (e) { fail(e); }
}
async function syncNow(b) {
  if (BUSY) return; BUSY = true; if (b) b.disabled = true;
  toast('Syncing…', 60000);
  try { const r = await post('/api/sync'); toast(r.ok ? 'Up to date' : r.msgs.join(' · '), 5000); await load(); } catch (e) { fail(e); }
  BUSY = false; if (b) b.disabled = false;
}

// ---------- quiet wins: once each, remembered on this device ----------
function celebrate(key, msg) {
  const seen = JSON.parse(localStorage.getItem('twofold-wins') || '[]'); if (seen.includes(key)) return;
  localStorage.setItem('twofold-wins', JSON.stringify([...seen, key].slice(-300)));
  if (!REDUCED) confetti(); toast(msg, 5000); $('toast').prepend(el('span', { class: 'win-i' }, icon('check')));
}
function confetti() {  // quiet: a few soft pieces drift down once, no burst
  const c = el('canvas', { class: 'confetti', 'aria-hidden': 'true' }); document.body.append(c);
  const r = devicePixelRatio, ctx = c.getContext('2d'), W = (c.width = innerWidth * r), H = (c.height = innerHeight * r), cols = ['#2667FF', '#5B8CFF', '#30D158', '#FF9F0A'];
  const ps = Array.from({ length: 36 }, () => ({ x: Math.random() * W, y: -Math.random() * H * 0.4, vy: (1.6 + Math.random() * 1.6) * r, sw: Math.random() * 6, s: (5 + Math.random() * 4) * r, a: Math.random() * 6, c: cols[(Math.random() * 4) | 0] }));
  const t0 = performance.now(); (function tick(t) {
    const k = (t - t0) / 1800; ctx.clearRect(0, 0, W, H); ctx.globalAlpha = Math.max(0, 1 - Math.max(0, k - 0.6) / 0.4);
    ps.forEach((p) => { p.y += p.vy; p.a += 0.04; ctx.fillStyle = p.c; ctx.save(); ctx.translate(p.x + Math.sin(p.a + p.sw) * 8 * r, p.y); ctx.rotate(p.a); ctx.beginPath(); ctx.roundRect(-p.s / 2, -p.s / 4, p.s, p.s / 2, p.s / 4); ctx.fill(); ctx.restore(); });
    if (k < 1) requestAnimationFrame(tick); else c.remove();
  })(t0);
}

// ---------- lock screen (phones only) ----------
function showLock(has) {
  $('app').hidden = true; if (document.querySelector('.lock')) return;
  const code = el('input', { type: 'password', autocomplete: 'current-password', 'aria-label': 'Passcode', required: true }), err = el('p', { class: 'neg', role: 'alert' });
  const box = el('form', { class: 'lock card', onsubmit: async (e) => { e.preventDefault(); err.textContent = '';
    try { await post('/api/login', { passcode: code.value }); location.reload(); } catch (x) { err.textContent = x.message; code.select(); } } },
    el('h1', { text: 'Twofold is locked' }), has === false ? el('p', { class: 'muted', text: 'Set a passcode on the Mac first: Settings → Passcode.' }) : [el('p', { class: 'muted', text: 'Enter your passcode.' }), code, err, el('button', { type: 'submit', class: 'btn primary wide' }, 'Unlock')]);
  document.body.append(box); if (has !== false) code.focus();
}

// ---------- routes and render ----------
const head = (h, ...right) => el('header', { class: 'head' }, el('h1', {}, h), el('div', { class: 'head-r' }, ...right, gear()));
const gear = () => iconBtn('gear', 'Settings', settingsSheet);
const TABS = [['home', 'Home', 'home'], ['plan', 'Plan', 'plan'], ['activity', 'Activity', 'activity'], ['savings', 'Savings', 'savings']];
const PAGES = { home: 'home', plan: 'plan', activity: 'activity', 'activity/recurring': 'activity', 'activity/reports': 'activity', savings: 'savings' };
function route() {
  let h = location.hash.slice(1).split('?')[0];
  if (h === 'vault') h = 'savings';
  if (!PAGES[h]) h = 'home';
  if (location.hash !== '#' + h) history.replaceState(null, '', location.pathname + location.search + '#' + h);
  ROUTE = PAGES[h]; SUB = h.split('/')[1] || 'tx';
  if (S) { UI.stack = []; drawSheet(); render(true); scrollTo(0, 0); }
}
const render = once((fade) => {
  if (UI.ob) return onboard();  // first run stays on its screens (a resize or keyboard must not jump to Home)
  if (!S || !VIEWS[ROUTE]) return;
  document.body.dataset.page = ROUTE;
  TABS.forEach(([p]) => (p === ROUTE ? $('tab-' + p).setAttribute('aria-current', 'page') : $('tab-' + p).removeAttribute('aria-current')));
  const v = $('view');
  v.replaceChildren(...[].concat(VIEWS[ROUTE]()).filter(Boolean));
  if (fade && !REDUCED) { v.classList.remove('fade'); void v.offsetWidth; v.classList.add('fade'); }
  $('topbar').textContent = TOPBAR[ROUTE]();
  if (UI.stack.length) drawSheet();
});
// ---------- phone feel: a compact title bar after 60px of scroll, pull to refresh on Home and Activity ----------
const TOPBAR = { home: () => { const m = S.months[UI.month] && UI.month <= thisMonth() ? UI.month : thisMonth(), D = S.months[m]; return `${monthWord(m)} · ${fmt(Math.abs(D.left))} ${D.left < 0 ? 'over' : 'left'}`; },
  plan: () => `${monthWord(S.months[UI.pmonth] ? UI.pmonth : thisMonth())} plan`, activity: () => ({ tx: 'Activity', recurring: 'Recurring', reports: 'Reports' })[SUB], savings: () => 'Savings' };
addEventListener('scroll', () => $('topbar').classList.toggle('show', scrollY > 60 && !UI.ob), { passive: true });
(() => {
  let y0 = null, dy = 0; const ptr = () => $('ptr'), pull = (d) => (ptr().style.transform = d ? `translate(-50%, ${d}px) rotate(${d * 4}deg)` : '');
  addEventListener('touchstart', (e) => { dy = 0; y0 = S && !UI.ob && !UI.busy && !UI.stack.length && scrollY <= 0 && e.touches.length === 1 && (ROUTE === 'home' || (ROUTE === 'activity' && SUB === 'tx')) ? e.touches[0].clientY : null; }, { passive: true });
  addEventListener('touchmove', (e) => { if (y0 == null) return; dy = e.touches[0].clientY - y0; if (dy <= 0) return pull(0); if (e.cancelable) e.preventDefault();
    ptr().classList.add('pull'); ptr().classList.toggle('arm', dy / 2 >= 60); pull(Math.min(90, dy / 2)); }, { passive: false });
  addEventListener('touchend', () => { if (y0 == null) return; y0 = null; ptr().classList.remove('pull', 'arm'); if (dy / 2 >= 60) refresh(); else pull(0); });
})();
async function refresh() {
  const p = $('ptr'); UI.busy = true; p.classList.add('spin'); p.style.transform = 'translate(-50%, 64px)';
  try { if (S.demo) { await new Promise((r) => setTimeout(r, 1000)); await load(); toast('Up to date'); } else await syncNow(); } catch (x) { fail(x); }
  p.classList.remove('spin'); p.style.transform = ''; UI.busy = false;
}
function go(target) {  // alert / insight links: '#route', 'line:<name>', 'txn:<id>', 'sub:<key>', 'search:<text>', 'settings', 'moneydate'
  if (!target) return;
  const [k, ...rest] = target.split(':'), v = rest.join(':');
  if (target[0] === '#') { closeSheet(); location.hash = target; }
  else if (k === 'line') lineSheet(thisMonth(), v);
  else if (k === 'txn') { const t = txById(v); if (t) txnSheet(t); }
  else if (k === 'sub') { const s = S.recurring.subs.find((x) => x.key === v); if (s) subSheet(s); }
  else if (k === 'search') { closeSheet(); UI.q = v; location.hash = '#activity'; render(); }
  else if (k === 'settings') settingsSheet();
  else if (k === 'moneydate') moneyDateSheet();
}
function skeleton() { $('view').replaceChildren(el('div', { class: 'skel', style: { height: '44px', width: '50%' } }), el('div', { class: 'skel', style: { height: '64px', width: '70%' } }), el('div', { class: 'skel', style: { height: '64px' } }), el('div', { class: 'skel', style: { height: '170px' } }), el('div', { class: 'skel', style: { height: '120px' } })); }
let resizeT; addEventListener('resize', () => { clearTimeout(resizeT); resizeT = setTimeout(() => S && !UI.stack.length && render(), 200); });
window.addEventListener('hashchange', route);
document.addEventListener('DOMContentLoaded', () => {
  $('tabs').replaceChildren(...TABS.map(([p, label, ic]) => el('a', { href: '#' + p, id: 'tab-' + p }, icon(ic), el('span', { text: label }))));
  $('ptr').append(icon('sync')); $('topbar').onclick = () => scrollTo({ top: 0, behavior: REDUCED ? 'auto' : 'smooth' });
  route(); skeleton();
  load().catch((e) => $('view').replaceChildren(el('p', { class: 'card', text: e.message })));
  fetch('/api/whoami', { credentials: 'same-origin' }).then((r) => r.json()).then((j) => (UI.local = !!j.local)).catch(() => {});
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
});
