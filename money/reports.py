"""Reports (cash flow, spending by line, where it went), insight cards, and the net worth sheet."""
import datetime as dt
from collections import defaultdict
from . import store, recurring
from .budget import next_m, is_spend

# Yearly limits per person (HSA self-only). 2026: IRS IR-2025-111 / Rev. Proc. 2025-19. 2027: IRS Notice 2026-66 (Nov 2026).
IRS = {2026: {'Roth IRA': 7500, '401k': 24500, 'HSA': 4400}, 2027: {'Roth IRA': 7500, '401k': 25500, 'HSA': 4500}}


def money(v):
    return f"${v:,.0f}"


def reports(S, m):
    """S is the built state. Everything for one month's Reports page."""
    months = S['months']
    this = S['today'][:7]
    m = m if m in months else this
    monthly = {r['month']: r for r in S['monthly']}
    flow = []
    for i in range(23, -1, -1):  # up to 2 years; the page picks the range
        mm = next_m(m, -i)
        r = monthly.get(mm, {})
        spend = sum(v for k, v in r.items() if k != 'month' and not k.startswith('_'))
        inc = r.get('_in', 0)
        if inc or spend or flow:  # start at the first month with data
            flow.append({'m': mm, 'income': round(inc, 2), 'spent': round(spend, 2), 'saved': round(inc - spend, 2)})
    M = months[m]
    prev = [months.get(next_m(m, -i)) for i in (1, 2, 3)]
    by_line = []
    for l in M['lines']:
        if l['grp'] not in ('needs', 'wants'):
            continue
        hist = [next((x['spent'] for x in (months.get(next_m(m, -i)) or {}).get('lines', []) if x['name'] == l['name']), 0) for i in range(11, -1, -1)]
        avg = sum(next((x['spent'] for x in (p or {}).get('lines', []) if x['name'] == l['name']), 0) for p in prev) / 3
        if l['spent'] or avg:
            by_line.append({'name': l['name'], 'grp': l['grp'], 'spent': l['spent'], 'avg': round(avg, 2), 'hist': hist})
    by_line.sort(key=lambda x: -max(x['spent'], x['avg']))
    # Where it went: income -> Needs / Wants / Saved -> lines
    groups = {g: [l for l in M['lines'] if l['grp'] == g and l['spent'] > 0] for g in ('needs', 'wants', 'saved')}
    income = M['income']['paychecks'] if M['past'] else max(M['income']['total'], sum(c['amount'] for c in M['income']['checks'] if c['arrived']))
    used = sum(l['spent'] for g in groups.values() for l in g)
    sankey = {'income': round(income, 2), 'groups': [{'g': g, 'total': round(sum(l['spent'] for l in ls), 2),
                                                       'lines': [{'name': l['name'], 'v': l['spent']} for l in sorted(ls, key=lambda l: -l['spent'])]}
                                                      for g, ls in groups.items() if ls],
              'left': round(max(0, income - used), 2)}
    return {'m': m, 'flow': flow, 'by_line': by_line, 'sankey': sankey, 'insights': insights(S, m)}


def insights(S, m):
    """Up to 3 plain cards. Rules only (no AI): small leaks, a line well above usual, extra cash, top store, subscriptions."""
    out, months, tx = [], S['months'], S['txns']
    from .budget import FIXED
    spend = [t for t in tx if is_spend(t) and t.get('line') and not t.get('private') and t['line'] not in FIXED and t['line'] in
             {l['name'] for l in months[m]['lines'] if l['kind'] == 'monthly'}]
    # Small leaks: 8+ charges under $15 at one place in a month
    leaks = defaultdict(list)
    for t in spend:
        if t['date'][:7] == m and 0 < t['amount'] < 15:
            leaks[recurring.merchant_key(t)].append(t)
    for k, ts in sorted(leaks.items(), key=lambda kv: -sum(t['amount'] for t in kv[1])):
        if len(ts) >= 8:
            name = recurring.display_name(ts[0])
            out.append({'title': f"{name} adds up", 'text': f"{len(ts)} small charges this month, {money(sum(t['amount'] for t in ts))} in all.",
                        'link': f"See {name} charges", 'go': f"search:{name}"})
            break
    M = months[m]
    prev = [months.get(next_m(m, -i)) for i in (1, 2, 3)]
    for l in sorted(M['lines'], key=lambda l: -l['spent']):
        if l['grp'] not in ('needs', 'wants') or l['spent'] < 100 or l['fixed']:
            continue
        avg = sum(next((x['spent'] for x in (p or {}).get('lines', []) if x['name'] == l['name']), 0) for p in prev) / 3
        if avg > 50 and l['spent'] >= avg * 1.25:
            out.append({'title': f"{l['name']} is up {round((l['spent'] / avg - 1) * 100)}%",
                        'text': f"{money(l['spent'])} this month vs {money(avg)} in a usual month.", 'link': 'See the line', 'go': f"line:{l['name']}"})
            break
    T = S['totals']
    ceiling = (S['settings'].get('ceiling') or 7500)
    if T['checking'] > ceiling:
        out.append({'title': 'Extra cash in checking', 'text': f"Checking is {money(T['checking'] - ceiling)} above {money(ceiling)}. Move it to savings.",
                    'link': 'Savings', 'go': '#savings'})
    since = next_m(m, -2) + '-01'
    top = defaultdict(float)
    names = {}
    for t in spend:
        if since <= t['date'] and t['date'][:7] <= m:
            k = recurring.merchant_key(t)
            top[k] += t['amount']
            names.setdefault(k, recurring.display_name(t))
    if top:
        k = max(top, key=top.get)
        total = sum(top.values())
        out.append({'title': f"Most spent at {names[k]}", 'text': f"{money(top[k])} in 3 months, {round(top[k] / total * 100)}% of everyday spending.",
                    'link': f"See {names[k]} charges", 'go': f"search:{names[k]}"})
    R = S['recurring']
    if R['subs']:
        out.append({'title': f"Subscriptions: {money(R['subs_year'])} a year", 'text': f"{len(R['subs'])} of them. Cancel any you don't use.",
                    'link': 'Recurring', 'go': '#activity/recurring'})
    return out[:3]


def irs(year):
    return IRS.get(year) or (IRS[max(IRS)] if year > max(IRS) else IRS[min(IRS)])


def inv_kind(a):
    st = (a.get('subtype') or '').lower()
    return 'Roth IRA' if st in ('roth', 'ira', 'roth ira') else '401k' if st in ('401k', '403b', '457b', 'roth 401k') else 'HSA' if st == 'hsa' else None


def networth(con, S):
    today = dt.date.fromisoformat(S['today'])
    T = S['totals']
    hist = store.rows(con, 'select date, net, assets, liabilities from snapshots where date >= ? order by date', (today - dt.timedelta(days=365)).isoformat())
    step = max(1, len(hist) // 60)
    line = hist[::step] + ([hist[-1]] if hist and (len(hist) - 1) % step else [])
    first = today.replace(day=1).isoformat()
    before = [h for h in hist if h['date'] < first]
    start = before[-1]['net'] if before else (hist[0]['net'] if hist else T['net'])
    errors = {i['item_id']: i['error'] for i in S['items']}
    terms = store.setting(con, 'debt_terms', {}) or {}
    groups = {'Cash': [], 'Investments & retirement': [], 'Home': [], 'Cards': [], 'Loans': []}
    for a in S['accounts']:
        g = {'depository': 'Cash', 'investment': 'Investments & retirement', 'credit': 'Cards', 'loan': 'Loans'}.get(a['type'])
        if not g:
            continue
        row = {'id': a['account_id'], 'name': a['name'], 'mask': a['mask'], 'owner': a.get('owner'), 'balance': round(a['current'] or 0, 2),
               'synced': a['updated'], 'error': errors.get(a['item_id']), 'item_id': a['item_id'], 'debt': g in ('Cards', 'Loans')}
        row.update(terms.get(a['account_id']) or {})
        groups[g].append(row)
    for x in S['manual']:
        g = 'Home' if x.get('grp') == 'Home' else 'Loans' if x['kind'] == 'Liability' else 'Investments & retirement' if x.get('grp') == 'Investments' else 'Cash' if x.get('grp') == 'Cash' else 'Home'
        groups[g].append({'id': f"m{x['id']}", 'name': x['name'], 'balance': round(x['balance'] or 0, 2), 'manual': True, 'kind': x['kind'],
                          'apr': x.get('apr'), 'payment': x.get('payment'), 'debt': x['kind'] == 'Liability', 'grp': x.get('grp')})
    # Retirement room: put in this year vs the IRS limit, per account
    by = defaultdict(list)
    for t in store.rows(con, 'select * from inv_txns'):
        by[t['account_id']].append(t)

    def put_in(aid, year):
        yr = lambda t: int(t['date'][:4]) - ('PRIOR YEAR' in (t['name'] or '').upper())  # a January "prior year" deposit counts for last year
        ts = [t for t in by[aid] if yr(t) == year]
        if any(t['subtype'] in ('contribution', 'deposit') for t in by[aid]):
            return sum(-t['amount'] for t in ts if t['subtype'] in ('contribution', 'deposit') and t['amount'] < 0)
        return sum(abs(t['amount']) for t in ts if t['subtype'] == 'withdrawal')  # some 401(k) providers label each paycheck contribution "withdrawal"
    def on_way(a):  # sent from checking (MONEYLINE ... ID:XXXXX1234) in the last 2 weeks that the brokerage hasn't listed yet: ACH takes a few days
        got = [t for t in by[a['account_id']] if t['subtype'] in ('contribution', 'deposit')]
        sent = [t for t in S['txns'] if t['amount'] > 0 and 'MONEYLINE' in (t['name'] or '').upper() and f"X{a['mask']} " in (t['name'] or '')
                and t['date'][:4] == str(today.year) and (today - dt.date.fromisoformat(t['date'])).days <= 14]
        return sum(t['amount'] for t in sent if not any(abs(g['amount'] + t['amount']) < .01 and
                   abs((dt.date.fromisoformat(g['date']) - dt.date.fromisoformat(t['date'])).days) <= 7 for g in got))
    lim = irs(today.year)
    room = []
    for a in S['accounts']:
        k = inv_kind(a) if a['type'] == 'investment' else None
        if k and by.get(a['account_id']):
            way = on_way(a)
            room.append({'name': a['name'], 'kind': k, 'owner': a.get('owner') or 'Joint', 'put_in': round(put_in(a['account_id'], today.year) + way, 2),
                         'on_way': round(way, 2), 'limit': lim[k], 'mask': a['mask']})
    room.sort(key=lambda r: (r['owner'], r['kind']))
    return {'net': round(T['net'], 2), 'assets': round(T['assets'], 2), 'debts': round(T['liabilities'], 2), 'change': round(T['net'] - start, 2),
            'line': [{'date': h['date'], 'net': round(h['net'], 2)} for h in line], 'groups': groups, 'room': room, 'year': today.year}
