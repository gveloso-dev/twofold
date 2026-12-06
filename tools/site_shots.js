// Landing page screenshots from the DEMO only: node tools/site_shots.js http://127.0.0.1:8766/ <outdir>, then python3 tools/site_images.py <outdir>
const { chromium } = require(process.env.HOME + '/.local/pwtool/node_modules/playwright-core');
const [base, out] = process.argv.slice(2);
const FULL = '#view, #tabs { visibility: hidden; } .sheet-wrap { background: var(--bg) !important; } .sheet { max-height: none !important; height: 100vh; border-radius: 0 !important; box-shadow: none !important; animation: none !important; }';
const SHOTS = [['home', '#home'], ['plan', '#plan', null, 'crop'], ['bills', '#activity/recurring', null, 'crop'], ['savings', '#savings', null, 'crop'],
  ['review', '#home', 'reviewSheet()', 'full'], ['two', '#activity', null, 'crop']];
(async () => {
  const b = await chromium.launch({ executablePath: process.env.HOME + '/Library/Caches/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-mac-arm64/chrome-headless-shell' });
  const ctx = await b.newContext({ viewport: { width: 393, height: 852 }, deviceScaleFactor: 2, colorScheme: 'light', reducedMotion: 'reduce' });
  await ctx.addCookies([{ name: 'tf_who', value: 'Alex', url: base }]);
  await ctx.addInitScript(() => localStorage.setItem('twofold-wins', JSON.stringify(['won:2026-11', 'won:2026-10', 'efund', 'ready:couch', 'ready:japan', 'ready:pantry', 'ready:tesla'])));
  let clip0;
  for (const [name, hash, js, mode, date] of SHOTS) {
    const p = await ctx.newPage();
    await p.goto(base + (date ? '?date=' + date : '') + hash); await p.waitForFunction(() => typeof S !== 'undefined' && S && document.querySelector('#view .head'));
    await p.waitForTimeout(400);
    if (js) { await p.evaluate(js); await p.waitForTimeout(400); }
    if (mode === 'full') await p.addStyleTag({ content: FULL });
    if (mode === 'full') clip0 = Math.ceil(await p.evaluate(() => Math.max(...[...document.querySelectorAll('.sheet-b > *')].map((e) => e.getBoundingClientRect().bottom)) + 28));
    const clip = mode === 'full' ? (clip0 < 800 ? { x: 0, y: 0, width: 393, height: clip0 } : undefined) : mode === 'crop' ? { x: 0, y: 0, width: 393, height: Math.ceil(await p.evaluate(() => { const t = document.getElementById('tabs').getBoundingClientRect().top; return Math.max(...[...document.querySelectorAll('#view > *, #view .plan-r, #view .tx')].map((e) => e.getBoundingClientRect().bottom).filter((y) => y <= t)) + 14; })) } : undefined;
    await p.screenshot({ path: `${out}/${name}.png`, clip });
    await p.close();
  }
  await b.close();
})();
