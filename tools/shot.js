// Playwright (playwright-core in ~/.local/pwtool). Run against the demo: python3 -m money serve --demo, then node tools/shot.js http://127.0.0.1:8766/ <outdir>
// node shot.js <base> <outdir> <names-filter|all> [w x h list] [light|dark|both] [who]
const { chromium } = require(process.env.HOME + '/.local/pwtool/node_modules/playwright-core');
const [base, out, filter = 'all', sizes = '393x852,1280x800', schemes = 'both', who = 'Alex'] = process.argv.slice(2);
const SHOTS = [
  ['1-home', '#home'], ['2-plan', '#plan'], ['3-activity', '#activity'], ['4-recurring', '#activity/recurring'], ['5-reports', '#activity/reports'], ['6-savings', '#savings'],
  ['7-line-sheet', '#home', `groupSheet('wants', thisMonth()); lineSheet(thisMonth(), 'Dining')`],
  ['8-transaction-sheet', '#activity', `txnSheet(S.txns.find(t => t.notes && t.line) || S.txns.find(t => t.line))`],
  ['9-review', '#home', `reviewSheet()`],
  ['10-money-date', '#home', `moneyDateSheet()`, '2026-12-06'],
  ['11-net-worth', '#savings', `networthSheet()`],
  ['12-settings', '#home', `settingsSheet()`],
  ['13-line-12-months', '#activity/reports', `lineYearSheet(UI.cache['r' + thisMonth()].by_line[0], thisMonth())`],
  ['14-group-sheet', '#home', `groupSheet('needs', thisMonth())`], ['15-plan-line', '#plan', `planLineSheet('Dining')`],
  ['16-subscription', '#activity/recurring', `subSheet(S.recurring.subs.find(s => s.change) || S.recurring.subs[0])`],
  ['17-payoff', '#savings', `payoffSheet([].concat(...Object.values(S.networth.groups)).find(x => x.debt && x.apr) || {})`],
  ['18-income', '#plan', `incomeSheet()`], ['19-goal', '#savings', `goalSheet(goals()[0])`], ['20-suggest', '#plan', `suggestSheet()`],
];
(async () => {
  const b = await chromium.launch({ executablePath: process.env.HOME + '/Library/Caches/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-mac-arm64/chrome-headless-shell' });
  const errors = [];
  for (const sz of sizes.split(',')) {
    const [w, h] = sz.split('x').map(Number);
    for (const scheme of schemes === 'both' ? ['light', 'dark'] : [schemes]) {
      const ctx = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, colorScheme: scheme, reducedMotion: 'reduce' });
      if (who) await ctx.addCookies([{ name: 'tf_who', value: who, url: base }]);
      await ctx.addInitScript(() => localStorage.setItem('twofold-wins', JSON.stringify(['won:2026-11', 'won:2026-10', 'efund', 'ready:couch', 'ready:japan', 'ready:pantry', 'ready:tesla'])));
      for (const [name, hash, js, date] of SHOTS) {
        if (filter !== 'all' && !filter.split(',').some((f) => name.startsWith(f))) continue;
        const p = await ctx.newPage();
        p.on('console', (m) => { if (m.type() === 'error') errors.push(`${name} ${sz} ${scheme}: ${m.text()}`); });
        p.on('pageerror', (e) => errors.push(`${name} ${sz} ${scheme}: ${e.message}`));
        await p.goto(base + (date ? '?date=' + date : '') + hash);
        await p.waitForFunction(() => typeof S !== 'undefined' && S && document.querySelector('#view .head, #view .ob'), null, { timeout: 15000 }).catch(() => errors.push(name + ': no render'));
        await p.waitForTimeout(/^(5|13)-/.test(name) ? 900 : 300);
        if (js) { try { await p.evaluate(js); } catch (e) { errors.push(`${name}: ${e.message}`); } await p.waitForTimeout(250); }
        await p.screenshot({ path: `${out}/${name}-${scheme}-${w}.png` });
        if (name === '1-home') { const sc = await p.evaluate(() => [document.scrollingElement.scrollHeight, innerHeight]); console.log(`home scroll ${sz} ${scheme}: ${sc[0]} <= ${sc[1]} ${sc[0] <= sc[1] ? 'OK' : 'SCROLLS'}`); }
        await p.close();
      }
      await ctx.close();
    }
  }
  console.log(errors.length ? 'ERRORS:\n' + errors.join('\n') : 'no console errors');
  await b.close();
})();
