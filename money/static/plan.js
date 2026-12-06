'use strict';
/* Plan: every dollar gets a job. Income, left to plan, the lines, move money, save up by a date, rollover, suggest a plan. */
const saveupText = (su, m) => {
  const by = day(su.by).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  if (su.starts && m < su.starts) return `${fmt(su.monthly)}/mo from ${monthShort(su.starts)} · ${fmt(su.target)} by ${by} · $0 set aside`;
  if (su.from_aside) return `${fmt(su.monthly)}/mo · ${fmt(su.target)} by ${day(su.next_by || su.by).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })} · ${fmt(su.aside)} set aside`;  // the bill was paid: the next round
  return `${fmt(su.monthly)}/mo · ${fmt(su.target)} by ${by} · ${fmt(su.aside)} set aside`;
};
VIEWS.plan = () => {
  const months = monthsList(), m = months.includes(UI.pmonth) ? UI.pmonth : thisMonth(), i = months.indexOf(m), D = S.months[m], cur = m === thisMonth();
  const step = (d) => { UI.pmonth = months[i + d]; render(); };
  const ltp = D.left_to_plan, inc = D.income.total || 1;
  const g = (k) => D.lines.filter((l) => l.grp === k && (l.show || l.kind === 'saveup' || cur)), gp = (k) => sum(D.lines.filter((l) => l.grp === k), (l) => l.plan);
  return [
    head(`${monthWord(m)} plan`, i > 0 ? iconBtn('left', 'Previous month', () => step(-1)) : null, !cur ? iconBtn('right', 'Next month', () => step(1)) : null),
    el('section', { class: 'card ltp' },
      el('button', { type: 'button', class: 'row pick', onclick: () => incomeSheet(m) }, lineIconRaw('income', 'save'), el('span', { class: 'name', text: 'Income' }), el('span', { class: 'amt', text: fmt(D.income.total) }), icon('right', 'ico chev')),
      el('div', { class: 'ltp-r' }, el('div', {}, el('p', { class: 'label', text: 'Left to plan' }), el('div', { class: 'mid' + (ltp < -0.5 ? ' neg' : '') }, fmt(Math.abs(ltp)))),
        el('div', { class: 'ltp-s' }, Math.abs(ltp) < 1 ? el('span', { class: 'chip good' }, icon('check'), 'Every dollar has a job') : ltp > 0 ? [el('span', { class: 'chip warn', text: `Plan ${fmt(ltp)} more` }),
          cur ? btn('Put it in savings', putInSavings, 'sm ghost') : null] : el('span', { class: 'chip bad', text: `Over-planned by ${fmt(-ltp)}` }))),
      el('div', { class: 'stack', role: 'img', 'aria-label': ['needs', 'wants', 'saved'].map((k) => `${GROUPS[k][0]} ${fmt(gp(k))}`).join(', ') },
        ...['needs', 'wants', 'saved'].map((k) => el('i', { class: GROUPS[k][1], style: { width: Math.max(0, gp(k)) / Math.max(inc, D.planned) * 100 + '%' }, title: `${GROUPS[k][0]} ${fmt(gp(k))}` }))),
      el('div', { class: 'legend' }, ...['needs', 'wants', 'saved'].map((k) => el('span', {}, el('i', { class: 'dot ' + GROUPS[k][1] }), el('span', { class: 'lg-t' }, GROUPS[k][0], el('b', { text: fmt(gp(k)) })))))),
    D.income.extra > 0 ? extraBanner(D) : null,
    ...['needs', 'wants', 'saved'].map((k) => el('section', { class: 'card plan-g' },
      el('div', { class: 'plan-h' }, el('h2', { text: GROUPS[k][0] }), el('span', { text: 'Plan' }), el('span', { text: k === 'saved' ? 'Saved' : 'Left' })),
      ...g(k).map((l) => planRow(l, m, cur)))),
    cur ? btn('Suggest a plan', suggestSheet, 'wide') : null,
  ];
};
const lineIconRaw = (ic, tone) => el('span', { class: 'lico ' + tone }, icon(ic));
function planRow(l, m, cur) {
  const save = l.grp === 'saved', over = !save && l.spent > l.avail + 0.5 && l.kind !== 'saveup', su = l.saveup;
  const right = l.paid || (su && su.from_aside > 0) ? el('span', { class: 'pr-l ok' }, 'Paid', icon('check', 'ico')) : save ? el('span', { class: 'pr-l', text: nf0.format(Math.round(l.spent)) })
    : el('span', { class: 'pr-l' + (over ? ' neg' : ''), text: over ? '−' + nf0.format(Math.round(l.spent - l.avail)) : nf0.format(Math.round(l.left)) });
  const sub = su ? `${fmt(su.aside)} of ${fmt(su.target)}` + (su.starts && m < su.starts ? ` · from ${monthShort(su.starts)}` : '') : over ? null : l.rollover ? 'Rolls over' + (l.carry ? ` · ${l.carry > 0 ? '+' : '−'}${fmt(Math.abs(l.carry))} from ${monthShort(nextMonth(m, -1))}` : '') : l.owner ? 'No questions asked' : null;
  return el('div', { class: 'plan-r' },
    el('button', { type: 'button', class: 'plan-b', onclick: () => (l.owner ? funSheet() : planLineSheet(l.name)), 'aria-label': `${l.name}: plan ${fmt(l.plan)}` },
      lineIcon(l.name), el('span', { class: 'pr-n' }, el('span', { class: 'name', text: l.name }), sub ? el('span', { class: 'muted small', text: sub }) : null),
      el('span', { class: 'pr-p', text: nf0.format(Math.round(l.plan)) }), right),
    over ? el('button', { type: 'button', class: 'over-l', onclick: () => moveSheet(m, l.name, l.spent - l.avail), disabled: !cur }, `Over ${fmt(l.spent - l.avail)}`, cur ? ' · Move money' : '') : null);
}
function planLineSheet(name) {
  openSheet(name, () => {
    const l = lineInfo(name), x = lineOfMonth(thisMonth(), name) || {}, nm = monthWord(nextMonth(thisMonth())), isSave = l.kind === 'saveup';
    const f = el('form', { class: 'form', onsubmit: async (e) => { e.preventDefault(); const v = (k) => f.elements[k] && f.elements[k].value;
      try {
        const body = { line: name };
        if (f.dataset.kind === 'saveup') Object.assign(body, { kind: 'saveup', target: Number(v('target')), target_by: v('by'), every: Number(v('every')) });
        else Object.assign(body, { kind: 'monthly', amount: Number(v('amount')) || 0 });
        await post('/api/plan', body); await load(); backOrClose(); toast(f.dataset.kind === 'saveup' ? 'Saved. Setting aside starts ' + monthWord(nextMonth(thisMonth())) + '.' : `Saved. New plan starts ${nm}.`);
      } catch (x2) { fail(x2); } } });
    f.dataset.kind = l.kind || 'monthly';
    const fields = () => f.dataset.kind === 'saveup' ? [
      el('label', { class: 'field' }, el('span', { text: 'Save up' }), el('input', { name: 'target', type: 'number', min: 1, step: 'any', inputmode: 'decimal', value: l.target || '', required: true, placeholder: '1200' })),
      el('label', { class: 'field' }, el('span', { text: 'By' }), el('input', { name: 'by', type: 'date', value: l.target_by || addDays(S.today, 180), required: true })),
      el('label', { class: 'field' }, el('span', { text: 'Then' }), el('select', { name: 'every' }, ...[[0, 'Stop'], [6, 'Again every 6 months'], [12, 'Again every year'], [3, 'Again every 3 months']].map(([k, t]) => el('option', { value: k, selected: Number(l.every || 0) === k }, t)))),
      el('p', { class: 'muted', text: 'Each month sets aside what’s still needed ÷ months left. When the bill comes, it’s paid from what’s set aside.' })]
      : [el('label', { class: 'field' }, el('span', { text: 'Plan per month' }), el('input', { name: 'amount', type: 'number', min: 0, step: 'any', inputmode: 'decimal', value: Math.round(l.amount || 0) })),
        el('p', { class: 'muted', text: `${monthWord(thisMonth())} keeps ${fmt(x.base != null ? x.base : l.amount)}. New plan starts ${nm}.` })];
    const box = el('div', { class: 'form' }, ...fields());
    const seg = l.grp === 'needs' || l.grp === 'wants' ? el('div', { class: 'seg', role: 'tablist' }, ...[['monthly', 'Monthly'], ['saveup', 'Save up by a date']].map(([k, t]) => el('button', { type: 'button', role: 'tab', 'aria-selected': String(f.dataset.kind === k),
      onclick: (e) => { f.dataset.kind = k; seg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-selected', String(b === e.currentTarget))); box.replaceChildren(...fields()); } }, t))) : null;
    f.append(...[seg, box, el('button', { type: 'submit', class: 'btn primary wide' }, 'Save')].filter(Boolean));
    return [f, l.grp !== 'saved' && !isSave ? el('div', { class: 'group' }, el('div', { class: 'row pick' }, el('span', { class: 'name', text: 'Rollover' }), el('button', { type: 'button', class: 'switch', role: 'switch', 'aria-checked': String(!!l.rollover), 'aria-label': 'Rollover',
      onclick: () => post('/api/plan', { line: name, rollover: !l.rollover }).then(load).then(() => toast(l.rollover ? 'Rollover off' : `What’s left in ${monthWord(thisMonth())} carries into ${nm}.`)).catch(fail) }, el('i'))),
    el('p', { class: 'muted small pad', text: 'What’s left (or the overage) carries into next month.' })) : null];
  });
}
function moveSheet(m, to, need) {
  openSheet(`Cover ${to}`, () => {
    const D = S.months[m], from = D.lines.filter((l) => l.grp !== 'saved' && l.name !== to && l.left > 0.5 && l.kind !== 'saveup').sort((a, b) => b.left - a.left);
    if (!from.length) return el('p', { class: 'muted center', text: 'No line has money left this month.' });
    return [el('p', { class: 'muted', text: `Move money from a line with some left. Only ${monthWord(m)} changes; the month’s total stays the same.` }),
      el('div', { class: 'group' }, ...from.map((l) => el('button', { type: 'button', class: 'row pick', onclick: () => numberSheet(`From ${l.name}`, Math.min(need, l.left), `${l.name} has ${fmt(l.left)} left.`,
        (n) => post('/api/move', { from: l.name, to, amount: n, month: m }).then(load).then(() => { UI.stack.splice(-1); toast(`Moved ${fmt(n)} from ${l.name} to ${to}.`); })) },
      lineIcon(l.name), el('span', { class: 'name', text: l.name }), el('span', { class: 'muted', text: fmt(l.left) + ' left' }), icon('right', 'ico chev'))))];
  });
}
function incomeSheet(m = thisMonth()) {
  openSheet(`Income · ${monthWord(m)}`, () => { const I = S.months[m].income;
    return [el('div', { class: 'line-head' }, el('div', { class: 'big sm', text: fmt(I.total) })),
      el('p', { class: 'muted', text: I.paychecks ? 'Two usual paychecks each a month (the middle of the last 4). A third paycheck or a bonus is extra, never part of the plan.' : 'No paychecks found yet. Type your monthly income.' }),
      I.checks.length ? el('div', { class: 'group' }, ...I.checks.map((c) => el('div', { class: 'row pick' }, el('span', { class: 'who', text: (person(c.who) || {}).initial || c.who[0] }),
        el('span', { class: 'name' }, c.who, el('span', { class: 'muted small block', text: short(c.date) + (c.extra ? ' · ' + c.extra : '') })), el('span', { class: 'money', text: fmt2(c.amount) }),
        el('span', { class: 'chip inc-s ' + (c.arrived ? 'good' : 'soft') }, c.arrived ? ['Arrived', icon('check')] : 'Expected')))) : null,
      I.carried ? el('p', { class: 'muted', text: `Includes ${fmt(I.carried)} of extra from ${monthWord(nextMonth(m, -1))}.` }) : null,
      !I.paychecks ? btn('Set monthly income', () => numberSheet('Monthly income', I.total, 'After taxes, both of you.', (n) => post('/api/settings', { income: n }).then(load)), 'primary wide') : null];
  });
}
function extraBanner(D) {
  const I = D.income, ch = I.choice, label = { efund: 'Emergency fund', goal: 'a goal', next: 'next month' };
  const pick = (to, goal) => post('/api/extra', { month: D.m, to, goal, amount: I.extra }).then(load).then(() => toast(`Extra ${fmt(I.extra)} → ${to === 'goal' ? (dreams().find((g) => g.id === goal) || {}).name || 'a goal' : label[to]}.`)).catch(fail);
  if (ch) return el('div', { class: 'banner good' }, icon('check', 'ico'), el('span', { class: 'grow', text: `Extra ${fmt(I.extra)} → ${ch.to === 'goal' ? (dreams().find((g) => g.id === ch.goal) || {}).name || 'a goal' : label[ch.to]}` }),
    btn('Change', () => post('/api/extra', { month: D.m, to: null }).then(load).catch(fail), 'sm ghost'));
  return el('div', { class: 'banner extra' }, el('p', {}, el('b', { text: `Extra ${fmt(I.extra)} came in.` }), ' Give it a job:'),
    el('div', { class: 'acts-r' }, btn('Emergency fund', () => pick('efund'), 'sm'),
      btn('A goal ▾', () => openSheet('Which goal?', () => el('div', { class: 'group' }, ...(dreams().filter((g) => !g.redeemed).length ? dreams().filter((g) => !g.redeemed).map((g) => el('button', { type: 'button', class: 'row pick', onclick: () => { closeSheet(); pick('goal', g.id); } }, el('span', { class: 'name', text: g.name }), el('span', { class: 'muted', text: fmt(g.price) }))) : [el('p', { class: 'muted pad', text: 'Add a goal on Savings first.' })]))), 'sm'),
      btn('Next month', () => pick('next'), 'sm')));
}
async function putInSavings() {
  const D = S.months[thisMonth()], l = D.lines.find((x) => x.grp === 'saved');
  if (!l) return toast('Add a savings line first.');
  try { await post('/api/plan', { line: l.name, amount: Math.round(l.base + D.left_to_plan), now: true }); await load(); toast(`${fmt(D.left_to_plan)} more to ${l.name}, starting now.`); } catch (x) { fail(x); }
}
async function suggestSheet() {
  let rows; try { rows = await get('/api/suggest'); } catch (x) { return fail(x); }
  const first = !Object.keys(S.months).some((m) => m < thisMonth() && S.months[m].plan > 0);
  openSheet('Suggest a plan', () => [el('p', { class: 'muted', text: 'Based on the average of your last 3 full months, rounded to $10. Big one-offs are left out.' }),
    el('div', { class: 'sug group' }, el('div', { class: 'sug-r sug-h' }, el('span', { text: 'Line' }), el('span', { text: 'Avg' }), el('span', { text: 'New' }), el('span', { text: 'Now' })),
      ...rows.map((r) => el('div', { class: 'sug-r' }, el('span', { class: 'name', text: r.name }), el('span', { class: 'muted', text: r.avg == null ? '—' : nf0.format(Math.round(r.avg)) }), el('b', { text: nf0.format(Math.round(r.suggested)) }), el('span', { class: 'muted', text: nf0.format(Math.round(r.current)) })))),
    btn('Use these', () => post('/api/suggest', { lines: rows.filter((r) => r.avg != null).map((r) => ({ name: r.name, amount: r.suggested })), now: first }).then(load).then(() => { closeSheet(); toast(first ? 'Plan set.' : `Saved. New plan starts ${monthWord(nextMonth(thisMonth()))}.`); }).catch(fail), 'primary wide')]);
}
