"""The plan, month by month: lines, what each month planned (locked on the 1st), money moved between lines, save-up
lines, rollover, the pace line, income from paychecks and extra income. Home and Plan show what this computes."""
import calendar, datetime as dt, math, statistics
from collections import defaultdict
from . import store, recurring
from .plan import pay_dates

NEEDS = ['Mortgage', 'Utilities', 'Gas & tolls', 'Groceries & household', 'Car insurance', 'Health', 'Other bills']
WANTS = ['Shopping', 'Dining', 'Subscriptions']
LIMITS = {'Mortgage': 1800, 'Groceries & household': 800, 'Utilities': 250, 'Gas & tolls': 200, 'Car insurance': 150,
          'Shopping': 600, 'Dining': 400, 'Subscriptions': 80, 'High-yield savings': 1000, 'Retirement (IRA)': 500}
SAVED = [('High-yield savings', 'hysa'), ('Retirement (IRA)', 'invest')]
FIXED = {'Mortgage', 'Utilities', 'Car insurance', 'Health', 'Other bills'}  # bills: step up on their day
CAT_LINE = {'Housing': 'Mortgage', 'Utilities': 'Utilities', 'Gas & auto': 'Gas & tolls', 'Groceries': 'Groceries & household',
            'Insurance': 'Car insurance', 'Health': 'Health', 'Loans': 'Other bills', 'Taxes & fees': 'Other bills', 'Kids': 'Other bills',
            'Education': 'Other bills'}
LINE_CAT = {'Mortgage': 'Housing', 'Utilities': 'Utilities', 'Gas & tolls': 'Gas & auto', 'Groceries & household': 'Groceries',
            'Car insurance': 'Insurance', 'Health': 'Health', 'Other bills': 'Taxes & fees',
            'Shopping': 'Shopping', 'Dining': 'Dining', 'Subscriptions': 'Subscriptions', 'Not spending (transfer)': 'Transfers'}
BIG = 1000  # one purchase this big stays out of the plan
ONLY_IF_SPENT = {'Car insurance'}  # planned only in months it's charged (until its save-up starts)
ENDS = {}  # line -> last month (e.g. a payment plan that ends): no plan after it unless charged
NOT_SPEND = {'Card payments', 'Transfers', 'Income', 'Saving & investing'}


def next_m(m, n=1):
    y, mo = divmod(int(m[:4]) * 12 + int(m[5:7]) - 1 + n, 12)
    return f'{y}-{mo + 1:02d}'


def span(a, b):
    """Months from a to b, both included (2027-01 to 2027-06 = 6)."""
    return (int(b[:4]) * 12 + int(b[5:7])) - (int(a[:4]) * 12 + int(a[5:7])) + 1


def dim(m):
    return calendar.monthrange(int(m[:4]), int(m[5:7]))[1]


def is_spend(t):
    return t['acct_type'] in ('credit', 'depository') and not t['cat'].startswith('Pay:') and t['cat'] not in NOT_SPEND  # pending counts right away


def month_of(t):
    """A mortgage paid early (after the 20th) is next month's payment."""
    d = t['date']
    return next_m(d[:7]) if t['cat'] == 'Housing' and int(d[8:]) > 20 else d[:7]


def line_of(t, keep_big=False):
    if t['cat'] in CAT_LINE:
        return CAT_LINE[t['cat']]
    if t['amount'] >= BIG and not keep_big:
        return None  # a big purchase: not counted in the plan
    return t['cat'] if t['cat'] in ('Dining', 'Subscriptions') else 'Shopping'


def fun_line(who):
    return f"{who}'s fun money"


# ---------- the lines table ----------
def setup(con):
    """Once: build the lines table from the v4 settings (this household). A new household starts empty (onboarding)."""
    if con.execute('select 1 from lines limit 1').fetchone():
        return
    B, G = store.setting(con, 'buckets'), store.setting(con, 'game') or {}
    locks = store.setting(con, 'locks') or G.get('locks')
    if B is None and not locks:
        return
    now = {**LIMITS, **((B or {}).get('lines') or {})}
    rows = [(n, 'needs', None) for n in NEEDS] + [(n, 'wants', None) for n in WANTS] + [(n, 'saved', s) for n, s in SAVED]
    con.executemany('insert into lines(name, grp, amount, kind, sort, src) values(?,?,?,?,?,?)',
                    [(n, g, now.get(n, 0), 'monthly', i, s) for i, (n, g, s) in enumerate(rows)])
    for m, vals in (locks or {}).items():
        con.executemany('insert or ignore into line_months(month, line, amount, moved) values(?,?,?,0)',
                        [(m, l, a) for l, a in vals.items()])
    con.commit()


def lines(con):
    return store.rows(con, 'select * from lines order by sort, name')


def lock(con, ls, m):
    """Plan numbers lock on the 1st: a month keeps the numbers it started with; a change applies from next month."""
    before = con.total_changes
    con.executemany('insert or ignore into line_months(month, line, amount, moved) values(?,?,?,0)',
                    [(m, l['name'], l['amount'] or 0) for l in ls if not l['hidden']])
    if con.total_changes != before:
        con.commit()


def fun_lines(con):
    """Fun money on: one line per person under Wants; off: hidden (their history stays)."""
    fun, names = store.setting(con, 'fun') or {}, store.setting(con, 'names', []) or []
    n = con.execute('select coalesce(max(sort), 0) from lines').fetchone()[0]
    for i, who in enumerate(names):
        amt = float((fun.get('amounts') or {}).get(who, fun.get('amount', 150)))
        con.execute("""insert into lines(name, grp, amount, kind, sort, owner, hidden) values(?, 'wants', ?, 'monthly', ?, ?, ?)
          on conflict(name) do update set amount=excluded.amount, hidden=excluded.hidden""",
                    (fun_line(who), amt, n + 1 + i, who, 0 if fun.get('on') else 1))
    con.commit()


# ---------- the months ----------
def annotate(con, tx, ls, S):
    """Give each transaction its plan month (bm) and line, its split parts and notes."""
    names = {l['name'] for l in ls if not l['hidden']}
    by_src = {l['src']: l['name'] for l in ls if l['grp'] == 'saved' and l['src'] and not l['hidden']}
    fun_on = (S('fun') or {}).get('on')
    hysa, saved = (S('hysa_match') or 'SAVINGS').upper(), (S('saved_match') or 'BROKERAGE').upper()
    parts = defaultdict(list)
    for r in store.rows(con, 'select * from splits'):
        parts[r['txn_id']].append({'line': r['line'], 'amount': r['amount']})
    notes = defaultdict(list)
    for r in store.rows(con, 'select * from txn_notes order by at'):
        notes[r['txn_id']].append({'who': r['who'], 'note': r['note'], 'at': r['at']})
    fallback = lambda l: l if l in names else \
        'Other bills' if l in NEEDS and 'Other bills' in names else 'Shopping' if 'Shopping' in names else None
    for t in tx:
        t['bm'], t['line'], t['isbig'] = month_of(t), None, False
        t['parts'], t['notes'] = parts.get(t['id']), notes.get(t['id'])
        if t.get('hidden'):
            continue
        if is_spend(t):
            if fun_on and t.get('fun') and fun_line(t['fun']) in names:
                t['line'] = fun_line(t['fun'])
            elif t.get('big') == 1 or (t.get('big') is None and line_of(t) is None):
                t['isbig'] = True
            else:
                t['line'] = fallback(line_of(t, keep_big=True))
        elif not t['pending'] and t.get('subtype') == 'savings' and hysa in (t['acct_name'] or '').upper() and \
                t['cat'] in ('Transfers', 'Saving & investing') and 'hysa' in by_src:
            t['line'], t['bm'], t['sign'] = by_src['hysa'], t['date'][:7], -1
        elif not t['pending'] and t.get('subtype') == 'checking' and t['amount'] > 0 and saved in (t['name'] or '').upper() and 'invest' in by_src:
            t['line'], t['bm'] = by_src['invest'], t['date'][:7]


def build(con, P, today, real_today, viewer=None):
    S = lambda k, d=None: store.setting(con, k, d)
    setup(con)
    ls = lines(con)
    if ls:
        lock(con, ls, real_today.strftime('%Y-%m'))
    plans = defaultdict(dict)
    for r in store.rows(con, 'select * from line_months'):
        plans[r['month']][r['line']] = r
    tx = P['txns']
    annotate(con, tx, ls, S)
    active = [l for l in ls if not l['hidden']]
    this = today.strftime('%Y-%m')

    got = defaultdict(lambda: defaultdict(list))  # month -> line -> [(txn, amount)]
    for t in tx:
        if not t['line']:
            continue
        for p in t['parts'] or [{'line': t['line'], 'amount': t['amount']}]:
            got[t['bm']][p['line']].append((t, p['amount'] * t.get('sign', 1)))

    first = min([t['bm'] for t in tx if t['line']] + [this])
    months = [first]
    while months[-1] < this:
        months.append(next_m(months[-1]))
    rtx = [t for t in tx if t['acct_type'] in ('credit', 'depository')]
    usual = usual_days(rtx, today)
    pay = income_data(tx, rtx, today, S)
    extra_choice = S('extra', {}) or {}

    out, prev_left, aside = {}, {}, {}
    for m in months:
        rows = []
        for l in active:
            items = got[m].get(l['name'], [])
            v = round(sum(a for _, a in items), 2)
            pm = plans[m].get(l['name'])
            base, moved = (pm['amount'] if pm else l['amount']) or 0, (pm['moved'] or 0) if pm else 0
            row = {'name': l['name'], 'grp': l['grp'], 'kind': l['kind'], 'ids': [t['id'] for t, _ in items], 'raw': v,
                   'fixed': l['name'] in FIXED or l['kind'] == 'saveup', 'owner': l['owner'], 'rollover': bool(l['rollover'])}
            if l['kind'] == 'saveup' and l['start']:
                row['saveup'] = saveup(l, m, v, aside)
                if m >= l['start']:
                    base = row['saveup']['plan']
                    v = base + row['saveup']['extra']
                elif l['name'] in ONLY_IF_SPENT and v <= 0:
                    base = 0
            elif l['name'] in ONLY_IF_SPENT and v <= 0:
                base = 0
            if l['name'] in ENDS and not v and m > ENDS[l['name']]:
                base = 0
            row['paid'] = l['name'] == 'Mortgage' and v > 0 and abs(v - base) <= 5
            if row['paid']:
                v = base
            carry = prev_left.get(l['name'], 0) if l['rollover'] and int(next_m(m, -1).replace('-', '')) >= int(l['rollover']) else 0
            row.update(base=base, moved=moved, carry=round(carry, 2), plan=base + moved, avail=round(base + moved + carry, 2), spent=round(v, 2))
            row['left'] = round(row['avail'] - row['spent'], 2)
            row['show'] = bool(row['avail'] or row['spent'] or l['grp'] == 'saved')
            prev_left[l['name']] = row['left']
            rows.append(row)
        if m >= first:
            out[m] = month_summary(m, rows, got[m], today, this, usual, tx, pay, extra_choice, S)
    return {'months': out, 'lines': ls, 'this': this, 'pay': pay['people']}


def saveup(l, m, bill, aside):
    """Save up by a date: monthly plan = (target - set aside) / months left, rounded up; the bill comes out of set aside."""
    st = aside.setdefault(l['name'], {'aside': 0.0, 'by': l['target_by'], 'm': None})
    target, every = l['target'] or 0, int(l['every'] or 0)
    if m < l['start']:  # not started yet: what it will be
        months = max(1, span(l['start'], st['by'][:7]))
        return {'plan': 0, 'extra': 0, 'aside': 0, 'monthly': math.ceil(target / months), 'target': target, 'by': st['by'],
                'starts': l['start'], 'from_aside': 0}
    while every and m > st['by'][:7]:  # the bill date passed: next round
        y, mo = divmod(int(st['by'][:4]) * 12 + int(st['by'][5:7]) - 1 + every, 12)
        st['by'] = f"{y}-{mo + 1:02d}-{st['by'][8:]}"
    before = st['aside']
    months = max(1, span(m, st['by'][:7])) if m <= st['by'][:7] else 1
    plan = max(0, math.ceil(round(target - before, 2) / months)) if m <= st['by'][:7] or every else 0
    have = before + plan
    from_aside = min(max(bill, 0), have)
    st['aside'] = round(have - from_aside, 2)
    y, mo = divmod(int(st['by'][:4]) * 12 + int(st['by'][5:7]) - 1 + every, 12)
    return {'plan': plan, 'extra': round(max(bill, 0) - from_aside, 2), 'aside': st['aside'], 'aside_before': before,
            'monthly': plan, 'target': target, 'by': st['by'], 'from_aside': round(from_aside, 2), 'starts': l['start'],
            'next_by': f"{y}-{mo + 1:02d}-{st['by'][8:]}" if every else st['by']}


def usual_days(rtx, today):
    """The day each bill line usually posts, from detected monthly bills: line -> [(day, weight)]."""
    out = defaultdict(list)
    for b in recurring.detect_bills(rtx, today):
        l = line_of({'cat': b['cat'], 'name': b['name'], 'merchant': '', 'amount': b['amount']}, keep_big=True)
        if l:
            out[l].append((1 if l == 'Mortgage' and b['day'] > 20 else b['day'], b['amount']))
    return out


def month_summary(m, rows, items, today, this, usual, tx, pay, extra_choice, S):
    cur, n = m == this, dim(m)
    past = m < this
    upto = today.day if cur else n
    spend = [r for r in rows if r['grp'] in ('needs', 'wants')]
    flex = [r for r in spend if not r['fixed']]
    frac = 1 if past else today.day / n
    D = {'m': m, 'past': past, 'cur': cur, 'lines': [{k: v for k, v in r.items() if k != 'raw'} for r in rows]}
    D['plan'] = round(sum(r['avail'] for r in spend), 2)
    D['spent'] = round(sum(r['spent'] for r in spend), 2)
    D['left'] = round(D['plan'] - D['spent'], 2)
    D['groups'] = {g: {'plan': round(sum(r['avail'] for r in rows if r['grp'] == g), 2),
                       'spent': round(sum(r['spent'] for r in rows if r['grp'] == g), 2)} for g in ('needs', 'wants', 'saved')}
    fspent, fplan = sum(r['spent'] for r in flex), sum(r['avail'] for r in flex)
    D['fast'] = fspent > fplan * frac * 1.1
    D['flex_left'] = round(fplan - fspent, 2)
    D['won'] = past and D['left'] >= 0 and D['plan'] > 0
    D['big'] = [t['id'] for t in tx if t['isbig'] and t['bm'] == m]
    if m <= this:
        D['pace'] = pace(m, spend, items, usual, n, upto, tx)
    inc = pay['months'].get(m) or {'total': 0, 'extra': 0, 'items': [], 'checks': []}
    prev = extra_choice.get(next_m(m, -1)) or {}
    carried = (pay['months'].get(next_m(m, -1)) or {}).get('extra', 0) if prev.get('to') == 'next' else 0
    total = inc['total'] or float(S('income') or (S('buckets') or {}).get('income') or 0)
    D['income'] = {'total': round(total + carried, 2), 'paychecks': round(inc['total'], 2), 'carried': round(carried, 2),
                   'checks': inc['checks'], 'extra': round(inc['extra'], 2), 'extra_items': inc['items'], 'choice': extra_choice.get(m)}
    D['planned'] = round(sum(r['plan'] for r in rows), 2)
    D['left_to_plan'] = round(D['income']['total'] - D['planned'], 2)
    return D


def pace(m, spend, items, usual, n, upto, tx):
    """Spent so far and where we should be, day by day. Bills step up on their usual day; everything else rises evenly."""
    spent, expected = [0.0] * (n + 1), [0.0] * (n + 1)
    day = lambda t: 1 if t['date'][:7] < m else n if t['date'][:7] > m else int(t['date'][8:])
    last = {}  # the last month's charges of each line, for its usual day
    pm = next_m(m, -1)
    for t in tx:
        if t['line'] and not t['pending'] and t['bm'] == pm:
            last.setdefault(t['line'], []).append((day_in(t, pm), abs(t['amount'])))
    for r in spend:
        its = items.get(r['name'], [])
        if r['kind'] == 'saveup' and r.get('saveup') and r['saveup'].get('starts') and m >= r['saveup']['starts']:
            spent[1] += r['saveup']['plan']
            if r['saveup']['extra']:
                spent[max(day(t) for t, _ in its)] += r['saveup']['extra']
        else:
            for t, a in its:
                spent[day(t)] += a
            if r['paid'] and its:
                spent[max(day(t) for t, _ in its)] += r['spent'] - r['raw']
        if r['fixed']:
            steps = [(1, 1)] if r['kind'] == 'saveup' and m >= (r.get('saveup') or {}).get('starts', '9999') else \
                usual.get(r['name']) or last.get(r['name']) or [(day(t), abs(a)) for t, a in its] or [(1, 1)]
            w = sum(x for _, x in steps) or 1
            for d, x in steps:
                expected[min(max(d, 1), n)] += r['avail'] * x / w
        else:
            for d in range(1, n + 1):
                expected[d] += r['avail'] / n
    for d in range(1, n + 1):
        spent[d] += spent[d - 1]
        expected[d] += expected[d - 1]
    chip = round(expected[upto] - spent[upto], 2)
    return {'spent': [round(x, 2) for x in spent[1:upto + 1]], 'expected': [round(x, 2) for x in expected[1:]],
            'today': upto, 'chip': chip}


def day_in(t, m):
    return 1 if t['date'][:7] < m else int(t['date'][8:]) if t['date'][:7] == m else dim(m)


# ---------- income ----------
def person(t):
    return t['cat'][4:].strip() if t['cat'].startswith('Pay:') else None


def income_data(tx, rtx, today, S):
    """Income = 2 x each person's usual paycheck (median of their last 4) every month; never count 3-paycheck months.
    A 3rd paycheck, or a bonus over 1.5x the usual check, is extra."""
    checks = defaultdict(list)
    for t in tx:
        if not t['pending'] and t['amount'] < 0 and t['acct_type'] == 'depository' and person(t) and not t.get('hidden'):
            checks[person(t)].append((t['date'], -t['amount'], t['id']))
    months, people = defaultdict(lambda: {'total': 0, 'extra': 0, 'items': [], 'checks': []}), []
    detected = {}
    for p in recurring.detect_pay(rtx, today):
        if p['cat'].startswith('Pay:'):
            detected[p['cat'][4:].strip()] = p
    for who, cs in checks.items():
        cs.sort()
        ms = sorted({d[:7] for d, _, _ in cs} | {today.strftime('%Y-%m')})
        for m in ms:
            before = [a for d, a, _ in cs if d < m + '-01'][-4:] or [a for _, a, _ in cs][:4]
            usual = statistics.median(before)
            M, n = months[m], 0
            M['total'] += 2 * usual
            for d, a, i in (c for c in cs if c[0][:7] == m):
                bonus = a > 1.5 * usual
                n += 0 if bonus else 1
                c = {'who': who, 'date': d, 'amount': round(a, 2), 'arrived': True, 'id': i}
                if bonus or n > 2:
                    c['extra'] = 'bonus' if bonus else '3rd paycheck'
                    M['extra'] += a
                    M['items'].append(c)
                M['checks'].append(c)
            if m == today.strftime('%Y-%m') and who in detected:  # still to come this month
                p, first = detected[who], today.replace(day=1)
                end = first.replace(day=dim(m))
                for d in pay_dates(p, today, end):
                    M['checks'].append({'who': who, 'date': d.isoformat(), 'amount': round(usual, 2), 'arrived': False})
        people.append({'who': who, 'usual': round(statistics.median([a for _, a, _ in cs][-4:]), 2)})
    for M in months.values():
        M['checks'].sort(key=lambda c: c['date'])
    return {'months': months, 'people': people}


# ---------- suggest a plan ----------
def suggest(B, today):
    """Each line: the average of the last 3 full months (big purchases are already left out), rounded to $10."""
    this = today.strftime('%Y-%m')
    last3 = [next_m(this, -i) for i in (1, 2, 3)]
    out = []
    for r in (B['months'].get(this) or {}).get('lines', []):
        if r['grp'] == 'wants' and r['owner'] or r['kind'] == 'saveup':
            avg, sug = None, r['plan'] if r['kind'] != 'saveup' else (r.get('saveup') or {}).get('monthly', r['plan'])
        else:
            vals = [next((x['spent'] for x in (B['months'].get(m) or {}).get('lines', []) if x['name'] == r['name']), 0) for m in last3]
            avg = sum(vals) / 3
            sug = max(0, int(round(avg / 10.0)) * 10)
        line = next(l for l in B['lines'] if l['name'] == r['name'])
        cur = (r.get('saveup') or {}).get('monthly', line['amount']) if r['kind'] == 'saveup' else line['amount']
        out.append({'name': r['name'], 'grp': r['grp'], 'avg': None if avg is None else round(avg, 2), 'suggested': sug, 'current': cur})
    return out
