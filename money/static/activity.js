'use strict';
/* Activity: [ Transactions | Recurring | Reports ] */
VIEWS.activity = () => {
  const seg = el('nav', { class: 'seg', 'aria-label': 'Activity' }, ...[['tx', 'Transactions', '#activity'], ['recurring', 'Recurring', '#activity/recurring'], ['reports', 'Reports', '#activity/reports']].map(([k, t, h]) =>
    el('a', { href: h, 'aria-current': SUB === k ? 'page' : null, role: 'tab', 'aria-selected': String(SUB === k) }, t)));
  return [head('Activity', SUB === 'tx' ? iconBtn('plus', 'Add a transaction', manualSheet) : null), seg, ...(SUB === 'recurring' ? recurringView() : SUB === 'reports' ? reportsView() : txView())];
};

// ---------- Transactions ----------
function txFilter() {
  const q = UI.q.trim().toLowerCase(), num = Number(q.replace(/[$,]/g, ''));
  return S.txns.filter((t) => t.date <= S.today && (UI.hidden ? t.hidden : !t.hidden) &&
    (UI.who === 'All' || (t.owner || 'Joint') === UI.who) && (!UI.line || t.line === UI.line || (t.parts || []).some((p) => p.line === UI.line)) &&
    (!UI.acct || t.account_id === UI.acct) &&
    (!q || title(t.merchant || t.name).toLowerCase().includes(q) || (t.name || '').toLowerCase().includes(q) || (q && !isNaN(num) && num > 0 && (Math.abs(t.amount).toFixed(2).startsWith(q.replace(/[$,]/g, '')) || Math.round(Math.abs(t.amount)) === num)) ||
      (t.notes || []).some((n) => n.note.toLowerCase().includes(q))));
}
function txList(list) {
  const out = [], byDay = {};
  list.slice(0, UI.more || 120).forEach((t) => (byDay[t.date] = byDay[t.date] || []).push(t));
  for (const [d, ts] of Object.entries(byDay)) {
    const n = daysUntil(d), spent = sum(ts.filter((t) => t.line || t.isbig));
    out.push(el('div', { class: 'day-h' }, el('span', { text: n === 0 ? 'Today' : n === -1 ? 'Yesterday' : weekdayName(d) }), spent ? el('span', { text: fmt2(spent) }) : null),
      el('div', { class: 'list-card' }, ...ts.map((t) => txRow(t))));
  }
  if (list.length > (UI.more || 120)) out.push(btn('Show more', () => { UI.more = (UI.more || 120) + 200; render(); }, 'wide'));
  if (!list.length) out.push(S.txns.length ? el('p', { class: 'muted center', text: UI.q ? `Nothing matches "${UI.q}".` : 'Nothing here with these filters.' })
    : empty('tx', 'No transactions yet', isManual() ? 'Add what you spend and it shows up here.' : 'They show up here after the first sync.', btn('Add a transaction', manualSheet, 'primary')));
  return out;
}
function txView() {
  const box = el('div', { class: 'tx-list' }, ...txList(txFilter()));
  const sel = (label, value, opts, set) => el('label', { class: 'chip-sel' + (value && value !== 'All' ? ' on' : '') }, el('span', { class: 'sr', text: label }),
    el('select', { 'aria-label': label, onchange: (e) => { set(e.target.value); UI.more = 0; render(); } }, ...opts.map(([v, t]) => el('option', { value: v, selected: v === value }, t))));
  const accts = (S.all_accounts || []).filter((a) => !a.hidden && ['credit', 'depository'].includes(a.type));
  const hiddenN = S.txns.filter((t) => t.hidden).length;
  return [
    el('div', { class: 'search' }, icon('search', 'ico gray'), el('input', { type: 'search', placeholder: 'Search merchant, amount or note', 'aria-label': 'Search', value: UI.q,
      oninput: (e) => { UI.q = e.target.value; UI.more = 0; box.replaceChildren(...txList(txFilter())); } })),
    el('div', { class: 'chips' },
      sel('Who', UI.who, [['All', 'Everyone'], ...S.household.names.map((n) => [n, n]), ['Joint', 'Joint']], (v) => (UI.who = v)),
      sel('Line', UI.line, [['', 'All lines'], ...spendLines().map((l) => [l.name, l.name])], (v) => (UI.line = v)),
      sel('Account', UI.acct, [['', 'All accounts'], ...accts.map((a) => [a.account_id, a.name + (a.mask ? ' ' + a.mask : '')])], (v) => (UI.acct = v)),
      hiddenN ? el('button', { type: 'button', class: 'chip-sel' + (UI.hidden ? ' on' : ''), 'aria-pressed': String(UI.hidden), onclick: () => { UI.hidden = !UI.hidden; render(); } }, `Hidden (${hiddenN})`) : null),
    box];
}
function manualSheet() {
  const names = S.household.names;
  formSheet('Add a transaction', [
    { name: 'amount', label: 'Amount', type: 'number', min: 0.01, step: '0.01', required: true, placeholder: '24.50' },
    { name: 'merchant', label: 'Where', required: true, max: 60, placeholder: 'Farmers market' },
    { name: 'line', label: 'Line', type: 'select', options: spendLines().filter((l) => !l.owner).map((l) => l.name), value: 'Groceries & household' },
    { name: 'who', label: 'Who', type: 'select', options: [...names, ['', 'Joint']], value: S.who || '' },
    { name: 'date', label: 'Date', type: 'date', value: S.today, required: true },
    { name: 'income', label: 'Kind', type: 'select', options: [['', 'Money out'], ['1', 'Money in (income)']], value: '' },
  ], async (v) => { await post('/api/manual-txn', { ...v, income: !!v.income }); closeSheet(); await load(); toast('Added'); });
}

// ---------- Recurring ----------
function recurringView() {
  const R = S.recurring;
  const item = (x, right, onclick) => el('button', { type: 'button', class: 'tx', onclick }, logo({ ...x, merchant: x.name, cat: x.cat || 'Subscriptions' }),
    el('span', { class: 'tx-m' }, el('span', { class: 'tx-n', text: x.name }), right.sub ? el('span', { class: 'tx-l' + (right.subCls ? ' ' + right.subCls : ''), text: right.sub }) : null),
    el('span', { class: 'tx-a', text: right.amt }));
  const changeText = (c) => c && `${c.delta > 0 ? 'Up' : 'Down'} ${fmt2(Math.abs(c.delta))} since ${monthShort(c.since.slice(0, 7))}`;
  const sec = (h, extra, kids) => kids.length ? [el('div', { class: 'day-h' }, el('span', { text: h }), extra ? el('span', { text: extra }) : null), el('div', { class: 'list-card' }, ...kids)] : [];
  return [
    el('section', { class: 'card' }, R.week.length ? null : art('cal'), el('p', { class: 'strip-h' + (R.week.length ? '' : ' center') }, R.week.length ? `${plural(R.week.length, 'bill')} in the next 7 days · ${fmt(R.week_total)}` : 'No bills in the next 7 days'),
      el('div', { class: 'strip' }, ...R.strip.map((d) => el('div', { class: 'strip-d' + (d.date === S.today ? ' today' : ''), 'aria-label': `${weekdayName(d.date)}${d.n ? ': ' + plural(d.n, 'bill') : ''}` },
        el('span', { class: 'muted small', text: day(d.date).toLocaleDateString('en-US', { weekday: 'short' }) }), el('b', { text: day(d.date).getDate() }), el('i', { class: d.n ? 'on' : '' }))))),
    ...R.late.map((b) => el('div', { class: 'banner bad' }, el('span', { class: 'grow', text: `${b.name} hasn't posted yet.` }), el('span', { class: 'small', text: 'Due ' + short(b.due) }))),
    ...sec('Coming up', 'Next 30 days', R.coming.map((x) => item(x, { amt: fmt2(x.amount), sub: inDays(x.next) + (x.kind === 'card' ? ' · card payment' : '') }, () => (x.kind === 'sub' ? subSheet(x) : null)))),
    ...sec('Subscriptions', `${fmt(R.subs_year)} a year`, R.subs.map((s) => item(s, { amt: fmt2(s.amount), sub: changeText(s.change) || `${fmt(s.per_year)} a year`, subCls: s.change ? (s.change.delta > 0 ? 'neg' : 'pos') : '' }, () => subSheet(s)))),
    ...sec('Bills', null, R.bills.map((b) => item(b, { amt: fmt2(b.amount), sub: (b.kind === 'card' ? 'Card due ' : 'Next ') + short(b.next) }))),
    ...sec('Income', null, R.income.map((p) => item(p, { amt: fmt2(p.amount), sub: ({ semimonthly: 'Twice a month', biweekly: 'Every 2 weeks', monthly: 'Monthly' }[p.schedule] || '') + (p.next ? ' · next ' + short(p.next) : '') }))),
    ...sec('Cancelled', null, R.cancelled.map((c) => item(c, { amt: '', sub: c.charged_after ? `Charged again ${short(c.charged_after.date)}` : `Cancelled ${short(c.cancelled_at)} · we’ll tell you if it charges again`, subCls: c.charged_after ? 'neg' : '' },
      () => openSheet(c.name, () => [el('p', { class: 'muted', text: c.charged_after ? `${c.name} charged ${fmt2(c.charged_after.amount)} on ${short(c.charged_after.date)}, after you cancelled on ${short(c.cancelled_at)}.` : `You cancelled on ${short(c.cancelled_at)}. If it charges again, Twofold tells you.` }),
        btn('Stop watching', () => post('/api/cancelled', { key: c.key, cancelled: false }).then(() => { closeSheet(); return load(); }).catch(fail), 'wide')])))),
  ];
}
function subSheet(s) {
  openSheet(s.name, () => [el('div', { class: 'tx-head' }, logo({ ...s, merchant: s.name }, 'lg'), el('div', { class: 'big sm', text: fmt2(s.amount) }),
    el('p', { class: 'muted', text: `Every ${s.every} · next ${short(s.next)} · ${fmt(s.per_year)} a year` })),
  s.change ? el('p', { class: 'center ' + (s.change.delta > 0 ? 'neg' : 'pos'), text: `${s.change.delta > 0 ? 'Up' : 'Down'} ${fmt2(Math.abs(s.change.delta))} since ${monthShort(s.change.since.slice(0, 7))} (was ${fmt2(s.change.was)}).` }) : null,
  el('div', { class: 'group' },
    el('button', { type: 'button', class: 'row pick', onclick: () => cancelSheet(s) }, el('span', { class: 'name', text: 'How to cancel' }), icon('right', 'ico chev')),
    el('button', { type: 'button', class: 'row pick', onclick: () => post('/api/cancelled', { key: s.key }).then(() => { closeSheet(); return load(); }).then(() => toast(`Watching ${s.name}. If it charges again, we’ll tell you.`)).catch(fail) }, el('span', { class: 'name', text: 'I cancelled it' })),
    el('button', { type: 'button', class: 'row pick', onclick: () => post('/api/recurring', { key: s.key, ignored: true }).then(() => { closeSheet(); return load(); }).catch(fail) }, el('span', { class: 'name dim', text: 'Not a subscription' })))]);
}
function cancelSheet(s) {
  const c = s.cancel, url = c ? c.url : 'https://www.google.com/search?q=' + encodeURIComponent('how to cancel ' + s.name);
  openSheet('Cancel ' + s.name, () => [el('p', {}, c ? c.steps : `We don’t have steps for ${s.name} yet. A web search usually finds them.`),
    el('a', { class: 'btn primary wide', href: url, target: '_blank', rel: 'noopener noreferrer' }, c ? `Open ${c.name}` : `Search "how to cancel ${s.name}"`, icon('link')),
    el('p', { class: 'muted', text: 'Then come back and tap "I cancelled it". We’ll watch for another charge.' })]);
}

// ---------- Reports ----------
function reportsView() {
  const months = monthsList(), m = months.includes(UI.rmonth) ? UI.rmonth : thisMonth(), i = months.indexOf(m), R = UI.cache['r' + m];
  if (!R) { get('/api/reports?month=' + m).then((r) => { UI.cache['r' + m] = r; if (ROUTE === 'activity' && SUB === 'reports') render(); }).catch(fail); return [el('div', { class: 'skel', style: { height: '120px' } }), el('div', { class: 'skel', style: { height: '220px' } })]; }
  const stepM = (d) => { UI.rmonth = months[i + d]; render(); };
  return [
    el('div', { class: 'mon-nav' }, i > 0 ? iconBtn('left', 'Previous month', () => stepM(-1), 'sm') : el('span'), el('b', { text: monthWord(m) + ' ' + m.slice(0, 4) }), m < thisMonth() ? iconBtn('right', 'Next month', () => stepM(1), 'sm') : el('span')),
    R.insights.length ? el('div', { class: 'insights' }, ...R.insights.map((c) => { const [k, v] = c.go.split(/:(.*)/); return el('button', { type: 'button', class: 'card insight', onclick: () => go(c.go) }, k === 'line' ? lineIcon(v) : lineIconRaw(k === 'search' ? 'bag' : /recurring/.test(c.go) ? 'repeat' : 'spark', k === 'search' ? 'want' : 'need'),
      el('span', { class: 'grow wrap' }, el('b', { text: c.title }), el('span', { class: 'muted', text: c.text }), el('span', { class: 'link-t', text: c.link })), icon('right', 'ico chev')); })) : null,
    el('section', { class: 'card' }, el('h2', { text: 'Cash flow' }), cashFlowChart(R.flow)),
    el('section', { class: 'card' }, el('h2', { text: 'Spending by line' }), el('p', { class: 'muted small', text: `${monthWord(m)} vs the usual (3-month average, the tick). Tap a line for 12 months.` }), byLineChart(R.by_line, m)),
    el('section', { class: 'card' }, el('h2', { text: 'Where it went' }), el('p', { class: 'muted small', text: `${monthWord(m)}: income into Needs, Wants and Saved, then each line.` }), sankeyChart(R.sankey)),
  ];
}
function lineYearSheet(x, m) {
  const all = x.hist.map((v, i) => ({ m: nextMonth(m, i - 11), v })), first = all.findIndex((p) => p.v > 0), pts = first > 0 && all.length - first > 1 ? all.slice(first) : all;
  openSheet(x.name, () => [el('p', { class: 'md-big' }, el('b', { text: `Average ${fmt(sum(pts, (p) => p.v) / pts.length)} a month` })), el('p', { class: 'muted', text: `${monthYear(pts[0].m)} to ${monthYear(m)}.` }),
    areaChart(pts, { tone: lineTone(x.name), zero: true, peak: true, xl: (p) => monthShort(p.m), tipT: (p) => monthYear(p.m), label: `${x.name} by month: ${pts.map((p) => monthShort(p.m) + ' ' + fmt(p.v)).join(', ')}`, rows: [['Month', 'Spent'], ...pts.map((p) => [monthYear(p.m), fmt(p.v)])] }),
  ]);
}
