'use strict';
/* Savings: in savings, the emergency fund, goals filling in order, and Net worth (accounts, debt payoff, retirement room). */
const hysaBal = () => { const k = (S.settings.hysa_match || 'SAVINGS').toUpperCase(); return S.accounts.filter((a) => a.type === 'depository' && a.name.toUpperCase().includes(k)).reduce((s, a) => s + (a.current || 0), 0); };
const efund = () => S.settings.efund || Math.round(6 * sum((S.months[thisMonth()] || { lines: [] }).lines.filter((l) => l.grp === 'needs' && l.kind !== 'saveup'), (l) => l.plan) / 100) * 100;
const dreams = () => S.settings.dreams || [];
const perMonth = () => sum((S.months[thisMonth()] || { lines: [] }).lines.filter((l) => l.grp === 'saved' && lineInfo(l.name).src === 'hysa'), (l) => l.plan);
const monthsTo = (m) => Math.max(1, (Number(m.slice(0, 4)) - Number(S.today.slice(0, 4))) * 12 + Number(m.slice(5, 7)) - Number(S.today.slice(5, 7)) + 1);
const eta = (need) => (need <= 0 ? thisMonth() : perMonth() <= 0 ? null : nextMonth(thisMonth(), Math.ceil(need / perMonth())));
// Money above the emergency fund fills the goals in order, cheapest first
function goals() {
  const bal = hysaBal(), goal = efund(); let free = Math.max(0, bal - goal), cum = 0;
  return dreams().filter((d) => !d.redeemed).sort((a, b) => a.price - b.price).map((d) => {
    const have = Math.min(d.price, free); free -= have; cum += d.price;
    const need = goal + cum - bal, e = eta(need);
    return { ...d, have, ready: have >= d.price, eta: e, monthly: d.by ? Math.max(0, Math.ceil(need / monthsTo(d.by))) : null, behind: !!(d.by && have < d.price && (!e || e > d.by)) };
  });
}
async function saveDreams(list) { await post('/api/settings', { dreams: list }); await load(); }
VIEWS.savings = () => {
  const bal = hysaBal(), goal = efund(), done = goal > 0 && bal >= goal, moved = (S.months[thisMonth()].lines.find((l) => lineInfo(l.name).src === 'hysa') || {}).spent || 0;
  const open = goals(), bought = dreams().filter((d) => d.redeemed), NW = S.networth, e = eta(goal - bal);
  return [
    head('Savings'),
    el('section', { class: 'hero' }, el('p', { class: 'label', text: 'In savings' }), bigNum(bal),
      el('p', { class: 'sentence' + (moved > 0.5 ? ' pos' : ''), text: Math.abs(moved) < 0.5 ? 'No change this month' : (moved > 0 ? '+' : '') + fmt(moved) + ' this month' })),
    el('button', { type: 'button', class: 'card goal-card', onclick: () => numberSheet('Emergency fund target', goal, 'About 6 months of needs. Money above this fills your goals.', (n) => post('/api/settings', { efund: n }).then(load)) },
      el('span', { class: 'row-t' }, lineIconRaw('heart', done ? 'save' : 'need'), el('span', { class: 'name', text: 'Emergency fund' }), done ? icon('check', 'ico ok') : goal ? el('span', { class: 'muted', text: Math.floor(bal / goal * 100) + '%' }) : null),
      el('span', { class: 'amt' }, fmt(Math.min(bal, goal)), el('span', { class: 'of', text: ' of ' + fmt(goal) })),
      bar(bal, goal, done ? 'save' : 'need', { save: true }),
      el('span', { class: 'muted', text: !goal ? 'Tap to set a target: about 6 months of needs.' : done ? 'Complete. 6 months covered.' : e ? `Done about ${monthYear(e)}` : 'Set a monthly savings plan' })),
    el('section', { class: 'card' },
      el('div', { class: 'row-t card-h' }, el('h2', { class: 'name', text: 'Goals' }), iconBtn('plus', 'Add a goal', () => goalSheet())),
      ...open.map((d) => el('div', { class: 'goal' },
        el('button', { type: 'button', class: 'row', onclick: () => goalSheet(d) },
          el('span', { class: 'row-t' }, lineIconRaw('flag', d.ready ? 'save' : 'need'), el('span', { class: 'name', text: d.name }), amt(d.have, d.price, true)),
          bar(d.have, d.price, d.ready ? 'save' : 'need', { save: true }),
          el('span', { class: 'goal-s' }, d.ready ? el('span', { class: 'pos small', text: 'Ready' }) : [
            d.behind ? el('span', { class: 'chip bad', text: 'Behind' }) : null,
            el('span', { class: 'muted small', text: d.behind ? `Save ${fmt(d.monthly)} a month to make ${monthYear(d.by.slice(0, 7))}. At this pace: ${d.eta ? monthYear(d.eta) : 'add a monthly savings plan'}.` : [d.eta ? 'Ready about ' + monthYear(d.eta) : 'Add a monthly savings plan', d.by ? `by ${monthYear(d.by.slice(0, 7))}` : null].filter(Boolean).join(' · ') })])),
        d.ready ? btn('Mark as bought', () => boughtSheet(d), 'sm') : null)),
      !open.length ? empty('goal', 'No goals yet', 'Add something to save for: a couch, a trip, a car. Money above the emergency fund fills it.', btn('Add a goal', () => goalSheet(), 'sm primary')) : null,
      bought.length ? el('button', { type: 'button', class: 'row-t aside', onclick: () => openSheet('Bought', () => el('div', { class: 'group' }, ...bought.map((d) => el('div', { class: 'row pick' }, el('span', { class: 'name', text: d.name }), el('span', { class: 'muted', text: monthYear(d.redeemed.slice(0, 7)) }), el('span', { class: 'money', text: fmt(d.price) }))))) },
        `Bought (${bought.length})`, icon('right')) : null),
    NW ? el('button', { type: 'button', class: 'card nw-row', onclick: networthSheet }, lineIconRaw('trend', 'need'), el('span', { class: 'name', text: 'Net worth' }),
      el('span', { class: 'amt' }, fmt(NW.net), el('span', { class: 'of ' + (NW.change >= 0 ? 'pos' : 'neg'), text: ` ${NW.change >= 0 ? '▲' : '▼'} ${fmt(Math.abs(NW.change))} this month` })), icon('right', 'ico chev')) : null,
  ];
};
function goalSheet(d) {
  const isNew = !d; d = d || { id: Date.now().toString(36), name: '', price: '', added: S.today };
  formSheet(isNew ? 'New goal' : d.name, [{ name: 'name', label: 'Name', value: d.name, placeholder: 'New couch', required: true, max: 60 },
    { name: 'price', label: 'Price', type: 'number', value: d.price, placeholder: '2400', min: 1, required: true }, { name: 'by', label: 'By (optional)', type: 'month', value: d.by || '' }],
  async (v) => { const q = { id: d.id, name: v.name.trim(), price: Number(v.price) || 0, added: d.added, by: v.by || null };
    if (!q.name || !q.price) return toast('Add a name and a price.');
    await saveDreams(isNew ? [...dreams(), q] : dreams().map((x) => (x.id === d.id ? { ...x, ...q } : x))); closeSheet(); },
  () => (isNew ? null : btn('Delete goal', () => saveDreams(dreams().filter((x) => x.id !== d.id)).then(closeSheet), 'wide danger')));
}
function boughtSheet(d) {
  const used = new Set(dreams().map((x) => x.how)), since = addDays(S.today, -60);
  const m = S.txns.find((t) => t.isbig && t.date >= since && t.date >= (d.added || S.today) && Math.abs(t.amount - d.price) <= d.price * 0.2 && !used.has(t.id));
  openSheet(d.name, () => [el('div', { class: 'done-c' }, icon('check', 'ico ok xl'), el('h3', { text: `${d.name}: ${fmt(d.price)}, saved.` }),
    el('p', { class: 'muted', text: m ? `Looks like this one: ${title(m.merchant || m.name)}, ${fmt(m.amount)} on ${short(m.date)}.` : 'Mark it as bought? It moves to the Bought list.' })),
  btn('Mark as bought', () => { const before = dreams(); saveDreams(before.map((x) => (x.id === d.id ? { ...x, redeemed: S.today, how: m ? m.id : null } : x))).then(() => { closeSheet(); toast(`${d.name}: bought. Enjoy it.`, 5000, () => saveDreams(before).catch(fail)); }).catch(fail); }, 'primary wide')]);
}

// ---------- Net worth ----------
function networthSheet() {
  openSheet('Net worth', () => { const N = S.networth;
    const acctRow = (a) => el(a.debt || a.manual ? 'button' : 'div', { class: 'row pick', type: a.debt || a.manual ? 'button' : null, onclick: a.debt ? () => payoffSheet(a) : a.manual ? () => manualAcctSheet(a) : null }, lineIconRaw(a.debt ? 'card' : /invest|retire/i.test(a.grp || '') ? 'trend' : a.grp === 'Home' ? 'home' : 'bank', a.debt ? 'bad' : /invest|retire/i.test(a.grp || '') ? 'save' : 'need'),
      el('span', { class: 'name' }, a.name + (a.mask ? ' ' + a.mask : ''), el('span', { class: 'muted small block', text: [a.owner, a.manual ? 'Added by hand' : a.error ? null : a.synced ? 'Synced ' + new Date(a.synced).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }).replace(' ', '').toLowerCase() : null, a.debt && a.apr ? a.apr + '% APR' : null].filter(Boolean).join(' · ') })),
      a.error ? btn('Fix', (e) => { e.stopPropagation(); linkBank(a.item_id); }, 'sm danger-text') : null, el('span', { class: 'money', text: fmt(a.debt ? -a.balance : a.balance) }), a.debt || a.manual ? icon('right', 'ico chev') : null);
    return [
      el('div', { class: 'line-head col' }, bigNum(N.net), el('p', { class: N.change >= 0 ? 'pos' : 'neg', text: `${N.change >= 0 ? '▲' : '▼'} ${fmt(Math.abs(N.change))} this month` })),
      N.line.length > 1 ? nwChart(N.line) : el('p', { class: 'muted', text: 'The line fills in as Twofold syncs each day.' }),
      el('div', { class: 'totals' }, el('div', {}, el('span', { class: 'muted small', text: 'Assets' }), el('b', { text: fmt(N.assets) })), el('div', {}, el('span', { class: 'muted small', text: 'Debts' }), el('b', { text: fmt(N.debts) }))),
      ...Object.entries(N.groups).filter(([, xs]) => xs.length).map(([g, xs]) => [el('h3', {}, g, el('span', { text: fmt(sum(xs, (a) => (a.debt ? -a.balance : a.balance))) })), el('div', { class: 'group' }, ...xs.map(acctRow))]),
      btn('Add an account by hand', () => manualAcctSheet(), 'wide'),
      N.room.length ? [el('h3', { text: `Retirement room · ${N.year}` }), el('div', { class: 'group' }, ...N.room.map((r) => el('div', { class: 'row' },
        el('span', { class: 'row-t' }, el('span', { class: 'name', text: `${r.kind} · ${r.owner}` }), amt(r.put_in, r.limit, true)), bar(r.put_in, r.limit, 'save', { save: true }),
        el('span', { class: 'muted small', text: (r.put_in >= r.limit - 1 ? 'Maxed for the year.' : `${fmt(r.limit - r.put_in)} of room left this year.`) + (r.on_way ? ` ${fmt(r.on_way)} is on its way to the brokerage.` : '') }))))] : null,
    ]; });
}
function manualAcctSheet(a) {
  a = a || {};
  formSheet(a.id ? a.name : 'Add an account', [{ name: 'name', label: 'Name', value: a.name || '', placeholder: 'Home value', required: true, max: 40 },
    { name: 'grp', label: 'Kind', type: 'select', value: a.grp || 'Home', options: [['Home', 'Home (what it’s worth)'], ['Mortgage', 'Mortgage'], ['Loan', 'Loan'], ['Cash', 'Cash'], ['Investments', 'Investments']] },
    { name: 'balance', label: 'Balance', type: 'number', value: a.balance || '', required: true, min: 0 },
    { name: 'apr', label: 'APR % (loans)', type: 'number', value: a.apr || '', min: 0 }, { name: 'payment', label: 'Monthly payment (loans)', type: 'number', value: a.payment || '', min: 0 }],
  async (v) => { await post('/api/networth', { manual: { ...v, id: a.id } }); backSheet(); await load(); },
  () => (a.id ? btn('Delete', () => post('/api/networth', { manual: { id: a.id, delete: true } }).then(() => { backSheet(); return load(); }).catch(fail), 'wide danger') : null));
}
// Standard amortization, month by month: interest on the balance, then the payment
function payoff(balance, apr, pay) {
  const r = apr / 100 / 12; let b = balance, n = 0, interest = 0;
  if (pay <= b * r) return null;
  while (b > 0.005 && n < 1200) { const i = b * r; interest += i; b = b + i - pay; n++; }
  return { months: n, interest: Math.round(interest * 100) / 100 };
}
function payoffSheet(a) {
  let more = 0;
  openSheet(a.name, () => {
    const d = S.networth && [].concat(...Object.values(S.networth.groups)).find((x) => x.id === a.id) || a;
    if (!d.apr || !d.payment) return formSheetBody(d);
    const base = payoff(d.balance, d.apr, d.payment);
    const out = el('div', { class: 'payoff' }), info = el('div'), msg = el('div');
    const lab = el('span', { text: '' }), slider = el('input', { type: 'range', min: 0, max: Math.max(500, Math.round(d.payment * 2 / 25) * 25), step: 25, value: more, 'aria-label': 'Extra per month', oninput: (e) => { more = Number(e.target.value); draw(); } });
    const fillTo = () => slider.style.setProperty('--p', (more / Number(slider.max)) * 100 + '%');
    const draw = () => { const p = payoff(d.balance, d.apr, d.payment + more) || base; fillTo();
      lab.textContent = `Pay ${fmt(more)} more a month`;
      info.replaceChildren(el('div', { class: 'totals' }, el('div', {}, el('span', { class: 'muted small', text: 'Paid off' }), el('b', { text: monthYear(nextMonth(thisMonth(), p.months)) })),
        el('div', {}, el('span', { class: 'muted small', text: 'Interest left' }), el('b', { text: fmt(p.interest) }))));
      msg.replaceChildren(more ? el('p', { class: 'pos md-big', text: `Done ${plural(base.months - p.months, 'month')} sooner · save ${fmt(base.interest - p.interest)} interest` }) : el('p', { class: 'muted', text: `${fmt(d.payment)} a month at ${d.apr}% APR: ${plural(base.months, 'month')} to go.` })); };
    if (!base) out.append(el('p', { class: 'neg', text: 'The payment doesn’t cover the interest. Pay more to make progress.' }));
    else { out.append(info, el('label', { class: 'field' }, lab, slider), msg); draw(); }
    return [el('div', { class: 'line-head col' }, el('div', { class: 'big sm', text: fmt(d.balance) }), el('p', { class: 'muted', text: `${d.apr}% APR · ${fmt(d.payment)} a month` })), out,
      btn('Change APR or payment', () => formSheetBody(d, true), 'wide')];
  });
}
function formSheetBody(d, push) {
  const f = el('form', { class: 'form', onsubmit: (e) => { e.preventDefault(); post('/api/networth', { terms: { id: d.id, apr: f.elements.apr.value, payment: f.elements.payment.value } }).then(load).then(() => { if (push) backSheet(); else drawSheet(); }).catch(fail); } },
    el('p', { class: 'muted', text: 'Add the APR and monthly payment to see the payoff date.' }),
    el('label', { class: 'field' }, el('span', { text: 'APR %' }), el('input', { name: 'apr', type: 'number', step: 'any', min: 0, value: d.apr || '', required: true })),
    el('label', { class: 'field' }, el('span', { text: 'Monthly payment' }), el('input', { name: 'payment', type: 'number', step: 'any', min: 0, value: d.payment || '', required: true })),
    el('button', { type: 'submit', class: 'btn primary wide' }, 'Save'));
  if (push) openSheet('APR and payment', () => f);
  return f;
}
