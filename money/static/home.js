'use strict';
/* Home: are we okay this month? Left to spend, the pace chart, Needs / Wants / Saved, and a short To do card. */
const monthsList = () => Object.keys(S.months).filter((m) => m <= thisMonth()).sort();
const lineOfMonth = (m, name) => ((S.months[m] || {}).lines || []).find((l) => l.name === name);
const status = (D) => (D.left < 0 ? 'Over the plan' : D.fast ? 'Spending a bit fast' : 'On track');
function sentence(D) {
  if (D.past) return D.left >= 0 ? `Finished ${fmt(D.left)} under the plan` : `Finished ${fmt(-D.left)} over the plan`;
  if (D.left < 0) return `Over by ${fmt(-D.left)}. Wants are the place to cut.`;
  const dl = daysIn(D.m) - Number(S.today.slice(8));
  if (!dl) return status(D) + ' · last day of the month';
  return `${status(D)} · ${plural(dl, 'day')} left` + (D.flex_left > 0 ? ` · ~${fmt(Math.floor(D.flex_left / dl))}/day` : '');
}
function bar(v, plan, tone, { save } = {}) {
  const over = !save && plan > 0 && v > plan + 0.5, w = plan > 0 ? Math.min(1, Math.max(0, over ? plan / v : v / plan)) : v > 0 && !save ? 0 : 0;
  return el('div', { class: 'bar', role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': Math.round(plan), 'aria-valuenow': Math.round(Math.max(0, v)), 'aria-label': `${fmt(v)} of ${fmt(plan)}` },
    el('i', { class: 'fill ' + tone, style: { width: w * 100 + '%' } }), over ? el('i', { class: 'fill bad', style: { width: (1 - w) * 100 + '%' } }) : null);
}
const amt = (v, plan, save) => el('span', { class: 'amt' + (!save && plan >= 0 && v > plan + 0.5 ? ' neg' : '') }, fmt(v), el('span', { class: 'of', text: ' of ' + fmt(plan) }));
const groupsOf = (D) => ['needs', 'wants', 'saved'].map((k) => ({ k, name: GROUPS[k][0], tone: GROUPS[k][1], save: k === 'saved', v: D.groups[k].spent, plan: D.groups[k].plan,
  lines: D.lines.filter((l) => l.grp === k && l.show) }));

// The week for the money date: the 7 days ending on the last Sunday
function lastWeek() {
  const dow = day(S.today).getDay(), sun = addDays(S.today, -dow), mon = addDays(sun, -6), save = new Set(S.months[thisMonth()].lines.filter((l) => l.fixed).map((l) => l.name)); // everyday spending only: bills and save-ups are left out
  const tx = S.txns.filter((t) => t.line && lineInfo(t.line).grp !== 'saved' && !save.has(t.line) && t.date >= mon && t.date <= sun);
  const days = Array.from({ length: 7 }, (_, i) => { const d = addDays(mon, i); return { d, v: sum(tx.filter((t) => t.date === d)) }; });
  return { mon, sun, key: sun, spent: sum(tx), days };
}
const dateDue = () => { const dow = day(S.today).getDay(); return (dow === 0 || dow === 1) && !S.settings.money_dates.includes(lastWeek().key); };

VIEWS.home = () => {
  const months = monthsList(), m = months.includes(UI.month) ? UI.month : thisMonth(), i = months.indexOf(m), D = S.months[m], cur = m === thisMonth();
  const step = (d) => { UI.month = months[i + d]; render(); };
  const pace = D.pace || { chip: 0 }, chip = D.past ? D.left : pace.chip;
  const label = D.past ? (D.won ? 'Under the plan' : 'Over the plan') : D.left < 0 ? 'Over the plan' : 'Left to spend';
  return [
    el('section', { class: 'hero-card' },
      head([monthWord(m) + (m.slice(0, 4) !== S.today.slice(0, 4) ? ' ' + m.slice(0, 4) : ''), D.won ? el('span', { class: 'won', title: 'Under the plan', 'aria-label': 'Under the plan' }, icon('check')) : null],
        i > 0 ? iconBtn('left', 'Previous month', () => step(-1)) : null, !cur ? iconBtn('right', 'Next month', () => step(1)) : null),
      el('div', { class: 'hero' },
        el('p', { class: 'label', text: label }),
        el('div', { class: 'hero-row' }, bigNum(Math.abs(D.left), D.left < 0 ? 'over' : ''),
          D.plan > 0 ? el('span', { class: 'chip glass' }, D.past ? `Finished ${fmt(Math.abs(chip))} ${chip >= 0 ? 'under' : 'over'}` : `${fmt(Math.abs(chip))} ${chip >= 0 ? 'under' : 'over'} pace`) : null),
        D.pace && D.plan > 0 ? paceChart(D) : null,
        el('p', { class: 'sentence', text: sentence(D) }),
        D.big.length ? el('button', { type: 'button', class: 'aside', onclick: () => bigSheet(D) }, (() => { const b = D.big.map(txById).filter(Boolean); return `Not counted: ${b.length > 1 ? b.length + ' big buys' : title(b[0].merchant || b[0].name)} ${fmt(sum(b))}`; })(), icon('right')) : null)),
    el('section', { class: 'card rows' }, ...groupsOf(D).map((g) => el('button', { type: 'button', class: 'row', onclick: () => groupSheet(g.k, m) },
      el('span', { class: 'row-t' }, el('span', { class: 'dot ' + g.tone }), el('span', { class: 'name', text: g.name }), amt(g.v, g.plan, g.save), icon('right', 'ico chev')),
      bar(g.v, g.plan, g.tone, { save: g.save })))),
    cur ? todoCard() : el('p', { class: 'synced', text: D.won ? `${monthWord(m)}: ${fmt(D.left)} under the plan.` : '' }),
  ];
};
function todoCard() {
  const rows = [], n = toReview().length, R = S.recurring;
  const row = (text, onclick, ic, tone) => el('button', { type: 'button', class: 'todo-r', onclick }, el('span', { class: 'lico ' + (tone || 'gray') }, icon(ic)), el('span', { class: 'name', text }), icon('right', 'ico chev'));
  if (dateDue()) rows.push(row('Your 2-minute money date', moneyDateSheet, 'heart', 'need'));
  else if (n) rows.push(row(`${plural(n, 'charge')} to check`, reviewSheet, 'check', 'need'));
  if (R.week.length) rows.push(row(`${plural(R.week.length, 'bill')} in the next 7 days · ${fmt(R.week_total)}`, () => { location.hash = '#activity/recurring'; }, 'calendar', 'want'));
  const a = S.alerts.find((x) => x.on && !['bill_soon', 'money_date'].includes(x.kind));
  if (a) rows.push(row(a.text, () => go(a.go), { price_up: 'trend', line_over: 'bolt', line_almost: 'bolt', low_balance: 'bank', extra_income: 'income', bank_fix: 'bank', after_cancel: 'repeat', big_charge: 'bag', card_due: 'calendar', late_bill: 'calendar', new_recurring: 'repeat' }[a.kind] || 'bell', a.kind === 'extra_income' ? 'save' : ['line_over', 'low_balance', 'bank_fix', 'after_cancel', 'late_bill'].includes(a.kind) ? 'bad' : 'want'));
  return rows.length ? el('section', { class: 'card todo', 'aria-label': 'To do' }, ...rows.slice(0, 3)) : el('p', { class: 'synced', text: isManual() ? 'Add what you spend with + in Activity.' : syncedAt() });
}
function groupSheet(k, m) {
  openSheet(() => `${GROUPS[k][0]} · ${monthWord(m)}`, () => { const D = S.months[m], g = groupsOf(D).find((x) => x.k === k);
    return el('div', { class: 'lines group' }, ...g.lines.map((x) => { const ok = x.paid || (g.save ? x.avail && x.spent >= x.avail : D.past && x.spent <= x.avail);
      return el('button', { type: 'button', class: 'row', onclick: () => lineSheet(m, x.name) },
        el('span', { class: 'row-t' }, lineIcon(x.name), el('span', { class: 'name', text: x.name }), amt(x.spent, x.avail, g.save), ok ? icon('check', 'ico ok') : el('span', { class: 'ico-sp' }), icon('right', 'ico chev')),
        bar(x.spent, x.avail, g.tone, { save: g.save })); })); });
}
function lineSheet(m, name) {
  openSheet(name, () => { const x = lineOfMonth(m, name) || { ids: [], spent: 0, avail: 0, grp: 'wants' }, save = x.grp === 'saved', info = lineInfo(name);
    const txs = x.ids.map(txById).filter(Boolean).sort((a, b) => b.date.localeCompare(a.date)), over = !save && x.spent > x.avail + 0.5;
    const su = x.saveup;
    return [
      el('div', { class: 'line-head' }, lineIcon(name), amt(x.spent, x.avail, save), x.paid ? el('span', { class: 'chip good', text: 'Paid' }) : null),
      bar(x.spent, x.avail, GROUPS[x.grp][1], { save }),
      su ? el('p', { class: 'muted', text: saveupText(su, m) }) : null,
      su && su.from_aside ? el('p', { class: 'muted', text: `Paid ${fmt(su.from_aside)} from set aside this month${su.extra ? `, ${fmt(su.extra)} more than saved` : ''}.` }) : null,
      x.carry ? el('p', { class: 'muted', text: `Includes ${fmt(x.carry)} rolled over from ${monthWord(nextMonth(m, -1))}.` }) : null,
      x.moved ? el('p', { class: 'muted', text: `${x.moved > 0 ? 'Moved in' : 'Moved out'}: ${fmt(Math.abs(x.moved))} this month.` }) : null,
      over && m === thisMonth() ? el('div', { class: 'banner bad' }, el('span', { class: 'grow', text: `Over ${fmt(x.spent - x.avail)}` }), btn('Move money', () => moveSheet(m, name, x.spent - x.avail), 'sm')) : null,
      txs.length ? el('div', { class: 'list-card' }, ...txs.map((t) => txRow(t, undefined, day(t.date).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' }) + (t.parts ? ' · Split' : '')))) : el('p', { class: 'muted center', text: 'Nothing here this month.' }),
      info.name && !info.owner ? el('button', { type: 'button', class: 'link', onclick: () => planLineSheet(name) }, `Monthly plan: ${fmt(info.kind === 'saveup' && su ? su.monthly : info.amount)} · Edit`) : null];
  });
}
function bigSheet(D) {
  openSheet('Not counted', () => [el('p', { class: 'muted', text: `Single buys over $1,000 stay out of the monthly plan.` }), el('div', { class: 'list-card' }, ...D.big.map(txById).filter(Boolean).map((t) => txRow(t)))]);
}

// ---------- the 2-minute money date (Sundays and Mondays) ----------
function moneyDateSheet() {
  UI.md = UI.md || 0;
  openSheet('Money date', () => {
    const W = lastWeek(), M = S.months[thisMonth()], step = UI.md, list = toReview(), max = Math.max(1, ...W.days.map((d) => d.v));
    const over = M.lines.filter((l) => l.grp !== 'saved' && l.spent > l.avail + 0.5 && l.kind !== 'saveup'), extra = M.income.extra > 0 && !M.income.choice;
    const dots = el('div', { class: 'dots', 'aria-label': `Step ${Math.min(step + 1, 3)} of 3` }, ...[0, 1, 2].map((i) => el('i', { class: i <= step ? 'on' : '' })));
    const next = (txt = 'Next') => btn(txt, () => { UI.md = step + 1; drawSheet(); }, 'primary wide');
    if (step === 0) return [dots, el('h3', { text: '1 · Last week' }), el('div', { class: 'card flat' },
      el('p', { class: 'md-big' }, el('b', { text: fmt(W.spent) }), ` spent · ${status(M)}`), el('p', { class: 'muted', text: `${short(W.mon)} to ${short(W.sun)}` }),
      el('div', { class: 'mini', role: 'img', 'aria-label': W.days.map((d) => `${weekdayName(d.d)} ${fmt(d.v)}`).join(', ') }, ...W.days.map((d) => el('div', { class: 'mini-c', title: `${weekdayName(d.d)}: ${fmt(d.v)}` },
        el('i', { style: { height: Math.max(2, d.v / max * 56) + 'px' } }), el('span', { text: day(d.d).toLocaleDateString('en-US', { weekday: 'narrow' }) }))))), next()];
    if (step === 1) return [dots, el('h3', { text: '2 · Check charges' }), list.length ? [reviewList(list), btn('All look right', () => markReviewed(list.map((t) => t.id), 'All checked').catch(fail), 'wide')] : empty('done', 'All caught up', 'Every charge is checked.'), next()];
    if (step === 2) return [dots, el('h3', { text: '3 · Fix anything' }),
      over.length ? el('div', { class: 'group' }, ...over.map((l) => el('div', { class: 'row pick' }, lineIcon(l.name), el('span', { class: 'name', text: `${l.name} · over ${fmt(l.spent - l.avail)}` }), btn('Move money', () => moveSheet(thisMonth(), l.name, l.spent - l.avail), 'sm')))) : null,
      extra ? extraBanner(M) : null, !over.length && !extra ? el('p', { class: 'muted center', text: 'Nothing to fix.' }) : null,
      btn('Done', () => post('/api/settings', { money_dates: [...S.settings.money_dates, W.key].slice(-60) }).then(() => { UI.md = 3; return load(); }).catch(fail), 'primary wide')];
    const text = `${fmt(W.spent)} spent this week. ${M.left >= 0 ? fmt(M.left) + ' left for ' + monthWord(M.m) + '.' : fmt(-M.left) + ' over the plan for ' + monthWord(M.m) + '.'} ${status(M)}.`;
    return [el('div', { class: 'done-c' }, icon('check', 'ico ok xl'), el('h3', { text: 'All set for the week.' }), el('p', { class: 'muted', text })),
      btn('Share', () => { if (navigator.share) navigator.share({ title: `Twofold · week of ${short(W.mon)}`, text }).catch(() => {}); else navigator.clipboard.writeText(text).then(() => toast('Copied'), () => toast(text, 8000)); }, 'wide'),
      btn('Close', () => { UI.md = 0; closeSheet(); }, 'primary wide')];
  });
}
function wins() {
  const last = nextMonth(thisMonth(), -1), D = S.months[last];
  if (D && D.plan > 0 && D.left >= 0) celebrate('won:' + last, `${monthWord(last)}: ${fmt(D.left)} under the plan. Nice work.`);
  if (typeof hysaBal === 'function' && hysaBal() >= efund() && efund() > 0) celebrate('efund', 'Emergency fund complete. 6 months covered.');
  if (typeof goals === 'function') goals().filter((d) => d.ready).forEach((d) => celebrate('ready:' + d.id, `${d.name} is ready. The money is there.`));
}
