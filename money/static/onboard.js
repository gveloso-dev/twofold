'use strict';
/* First run: 5 screens, one question each, Skip on every screen. Then Home. */
const OB_LINES = [['Mortgage', 'needs', 0.30], ['Groceries & household', 'needs', 0.10], ['Utilities', 'needs', 0.05], ['Gas & tolls', 'needs', 0.05],
  ['Shopping', 'wants', 0.15], ['Dining', 'wants', 0.10], ['Subscriptions', 'wants', 0.05], ['Savings', 'saved', 0.15, 'hysa'], ['Retirement', 'saved', 0.05, 'invest']];
const OB_CAT = { Housing: 'Mortgage', Groceries: 'Groceries & household', Utilities: 'Utilities', 'Gas & auto': 'Gas & tolls', Dining: 'Dining', Subscriptions: 'Subscriptions' };
function onboard() {
  const O = (UI.ob = UI.ob || { step: 0, mode: S.items.length ? 'bank' : null, income: 0, me: '', partner: '', lines: null });
  document.body.dataset.page = 'onboard';
  const pay = S.recurring.income || [], detected = Math.round(sum(pay, (p) => p.amount * (p.schedule === 'monthly' ? 1 : 2)));
  const next = () => { O.step++; onboard(); }, skip = el('button', { type: 'button', class: 'link skip-b', onclick: () => (O.step < 4 ? next() : finish()) }, 'Skip');
  const screen = (h, p, ...kids) => el('section', { class: 'ob' }, O.step ? null : el('div', { class: 'wordmark' }, el('img', { src: '/static/logo.svg', alt: '', width: 32, height: 32 }), 'Twofold'), el('div', { class: 'dots' }, ...[0, 1, 2, 3, 4].map((i) => el('i', { class: i <= O.step ? 'on' : '' }))), el('h1', { text: h }), p ? el('p', { class: 'muted ob-p', text: p }) : null, ...kids, skip);
  const views = [
    () => screen('Money, together.', 'The calm budgeting app for two. Know in 3 seconds if you’re okay this month.', el('div', { class: 'ob-hero' }, art('hello')), btn('Get started', next, 'primary wide')),
    () => screen('Link your banks', 'Read-only access through Plaid. Twofold syncs twice a day and sorts every charge for you.',
      btn('Link with Plaid', () => linkBank().then(() => { O.mode = 'bank'; }), 'primary wide'),
      btn('Start without linking', () => { O.mode = 'manual'; next(); }, 'wide'),
      el('p', { class: 'muted small center', text: 'Without linking, you add what you spend by hand. Free forever.' })),
    () => { const inp = el('input', { type: 'number', min: 0, step: 50, inputmode: 'decimal', 'aria-label': 'Monthly income after taxes', value: O.income || detected || '', placeholder: '6500' });
      return screen('Here’s your pay', detected ? 'We found these paychecks. Twofold plans with two usual paychecks each a month; a third one is extra.' : 'Type what comes in each month after taxes, for both of you.',
        detected ? el('div', { class: 'group' }, ...pay.map((p) => el('div', { class: 'row pick' }, el('span', { class: 'name', text: p.name }), el('span', { class: 'money', text: fmt2(p.amount) })))) : null,
        el('label', { class: 'field' }, el('span', { text: 'Monthly income' }), inp), btn('Next', () => { O.income = Number(inp.value) || 0; O.lines = null; next(); }, 'primary wide')); },
    () => { O.lines = O.lines || startPlan(O.income);
      const left = () => O.income - sum(O.lines, (l) => l.amount), note = el('p', { class: 'muted center' });
      const upd = () => { const v = left(); note.textContent = !O.income ? 'Edit any number.' : Math.abs(v) < 1 ? 'Every dollar has a job.' : v > 0 ? `${fmt(v)} left to plan.` : `Over-planned by ${fmt(-v)}.`; };
      upd();
      return screen('Here’s a starting plan', historyAvg() ? 'From what you spent the last 3 months. Change anything.' : 'A simple 50/30/20 split: needs, wants, saved. Change anything.',
        ...['needs', 'wants', 'saved'].map((k) => el('div', { class: 'group' }, el('h3', { text: GROUPS[k][0] }), ...O.lines.filter((l) => l.grp === k).map((l) => el('label', { class: 'row pick' }, lineIconRaw(LINE_ICONS[l.name] || (k === 'saved' ? 'savings' : 'receipt'), GROUPS[k][1]), el('span', { class: 'name', text: l.name }),
          el('input', { type: 'number', min: 0, step: 10, class: 'num', 'aria-label': l.name, value: l.amount, oninput: (e) => { l.amount = Number(e.target.value) || 0; upd(); } }))))),
        note, btn('Next', next, 'primary wide')); },
    () => { const me = el('input', { value: O.me, maxlength: 20, 'aria-label': 'Your name', placeholder: 'Your name' }), you = el('input', { value: O.partner, maxlength: 20, 'aria-label': 'Partner’s name', placeholder: 'Partner (optional)' });
      return screen('Who’s in this with you?', 'Twofold is built for two: who spent what, one shared plan, and private fun money. Solo works too.',
        el('label', { class: 'field' }, el('span', { text: 'You' }), me), el('label', { class: 'field' }, el('span', { text: 'Partner (optional)' }), you),
        btn('Done', () => { O.me = me.value.trim(); O.partner = you.value.trim(); finish(); }, 'primary wide')); },
  ];
  $('view').replaceChildren(views[O.step]());
  const f = $('view').querySelector('input'); if (f) f.focus();
}
function historyAvg() {
  const months = [1, 2, 3].map((i) => nextMonth(thisMonth(), -i)), tot = {};
  S.txns.filter((t) => months.includes(t.date.slice(0, 7)) && t.amount > 0 && !t.pending && OB_CAT[t.cat]).forEach((t) => (tot[OB_CAT[t.cat]] = (tot[OB_CAT[t.cat]] || 0) + t.amount));
  return Object.keys(tot).length ? tot : null;
}
function startPlan(income) {
  const h = historyAvg(), inc = income || 0;
  return OB_LINES.map(([name, grp, share, src]) => ({ name, grp, src, amount: h && h[name] != null ? Math.round(h[name] / 3 / 10) * 10 : Math.round(inc * share / 10) * 10 }));
}
async function finish() {
  const O = UI.ob, people = [O.me || 'Me', O.partner].filter(Boolean).map((n, i) => ({ name: n, initial: n[0].toUpperCase(), color: ['#0A84FF', '#FF375F'][i] }));
  try {
    await post('/api/settings', { household: { people }, onboarded: true, mode: O.mode || 'manual', income: O.income || null });
    await post('/api/plan', { lines: O.lines || startPlan(O.income), new: true, now: true });
    await post('/api/who', { who: people[0].name });
    UI.ob = null; UI.drawn = true; location.hash = '#home'; await load();
    toast(O.mode === 'manual' ? 'All set. Add what you spend with + in Activity.' : 'All set.');
  } catch (x) { fail(x); }
}
