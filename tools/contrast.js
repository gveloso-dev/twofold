// node contrast.js <base> [who] — every visible text color vs. its real background, light and dark, on every tab and sheet. AA: 4.5:1, large text 3:1.
const { chromium } = require(process.env.HOME + '/.local/pwtool/node_modules/playwright-core');
const [base, who = 'Alex'] = process.argv.slice(2);
const SCREENS = [
  ['home', '#home'], ['plan', '#plan'], ['activity', '#activity'], ['recurring', '#activity/recurring'], ['reports', '#activity/reports'], ['savings', '#savings'],
  ['line sheet', '#home', `lineSheet(thisMonth(), 'Dining')`], ['transaction sheet', '#activity', `txnSheet(S.txns.find(t => t.notes && t.line) || S.txns.find(t => t.line))`],
  ['review', '#home', `reviewSheet()`], ['money date', '#home', `moneyDateSheet()`, '2026-12-06'], ['net worth', '#savings', `networthSheet()`], ['settings', '#home', `settingsSheet()`],
  ['payoff', '#savings', `payoffSheet([].concat(...Object.values(S.networth.groups)).find(x => x.debt && x.apr) || {})`], ['plan line', '#plan', `planLineSheet('Dining')`],
  ['subscription', '#activity/recurring', `subSheet(S.recurring.subs.find(s => s.change) || S.recurring.subs[0])`], ['suggest', '#plan', `suggestSheet()`],
];
const CHECK = () => {
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p[3] == null ? 1 : p[3]]; };
  const over = (top, bot) => { const a = top[3]; return [0, 1, 2].map((i) => top[i] * a + bot[i] * (1 - a)).concat(1); };
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const root = document.querySelector('#sheet .sheet') || document.body;
  const bgOf = (el) => { const stack = []; let gradient = false;
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) { const cs = getComputedStyle(e); if (cs.backgroundImage !== 'none' && !/url\(/.test(cs.backgroundImage)) gradient = true; const c = parse(cs.backgroundColor); if (c && c[3] > 0) { stack.push(c); if (c[3] >= 1) break; } }
    let bg = [255, 255, 255, 1]; if (!stack.length || stack[stack.length - 1][3] < 1) bg = parse(getComputedStyle(document.documentElement).backgroundColor) || bg;
    for (const c of stack.reverse()) bg = over(c, bg); return { bg, gradient }; };
  const out = [], seen = new Set();
  const els = [...root.querySelectorAll('*')].filter((e) => !e.closest('#sheet') === !document.querySelector('#sheet') || root !== document.body ? true : !e.closest('#sheet'));
  for (const e of els) {
    if (e.closest('[disabled],[aria-disabled=true],.skel,.sr,[aria-hidden=true],#tabs') && !e.closest('#tabs a')) continue;
    const own = [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (!own) continue;
    const r = e.getBoundingClientRect(); if (!r.width || !r.height) continue;
    const cs = getComputedStyle(e); if (cs.visibility === 'hidden' || cs.display === 'none') continue;
    let op = 1; for (let a = e; a && a.nodeType === 1; a = a.parentElement) op *= Number(getComputedStyle(a).opacity);
    if (op < 0.05) continue;
    const isSvg = e instanceof SVGElement; let col = parse(isSvg ? cs.fill : cs.color); if (!col) continue;
    col = [col[0], col[1], col[2], col[3] * op];
    const { bg, gradient } = bgOf(isSvg ? e.closest('svg').parentElement : e);
    const fg = over(col, bg), cr = ratio(fg, bg), size = parseFloat(cs.fontSize), bold = Number(cs.fontWeight) >= 700;
    const need = size >= 24 || (size >= 18.66 && bold) ? 3 : 4.5;
    const key = `${cs.color}|${bg.join()}|${e.textContent.trim().slice(0, 20)}`;
    if (cr < need && !seen.has(key)) { seen.add(key); out.push({ text: e.textContent.trim().slice(0, 40), ratio: Math.round(cr * 100) / 100, need, color: isSvg ? cs.fill : cs.color, bg: `rgb(${bg.slice(0, 3).map(Math.round).join(',')})`, size, gradient }); }
  }
  return { count: els.length, fails: out };
};
(async () => {
  const b = await chromium.launch({ executablePath: process.env.HOME + '/Library/Caches/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-mac-arm64/chrome-headless-shell' });
  let total = 0, bad = 0;
  for (const scheme of ['light', 'dark']) {
    const ctx = await b.newContext({ viewport: { width: 393, height: 852 }, colorScheme: scheme, reducedMotion: 'reduce' });
    await ctx.addCookies([{ name: 'tf_who', value: who, url: base }]);
    await ctx.addInitScript(() => localStorage.setItem('twofold-wins', JSON.stringify(['won:2026-11', 'won:2026-10', 'efund', 'ready:couch', 'ready:japan'])));
    for (const [name, hash, js, date] of SCREENS) {
      const p = await ctx.newPage();
      await p.goto(base + (date ? '?date=' + date : '') + hash); await p.waitForFunction(() => typeof S !== 'undefined' && S && document.querySelector('#view .head'));
      await p.waitForTimeout(name === 'reports' ? 900 : 300);
      if (js) { await p.evaluate(js); await p.waitForTimeout(500); }
      const r = await p.evaluate(CHECK); total += r.count;
      for (const f of r.fails) { bad++; console.log(`FAIL ${scheme} ${name}: "${f.text}" ${f.ratio}:1 (needs ${f.need}) ${f.color} on ${f.bg}${f.gradient ? ' (gradient)' : ''} ${f.size}px`); }
      await p.close();
    }
    await ctx.close();
  }
  console.log(bad ? `${bad} text colors below AA` : `All text passes AA in light and dark (${total} elements checked on ${SCREENS.length} screens x 2 modes).`);
  await b.close();
})();
