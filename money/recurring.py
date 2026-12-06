"""Find things that repeat: subscriptions, paychecks and bills; what's coming up, price changes, late bills and cancel help."""
import calendar, datetime as dt, json, os, re, statistics
from collections import Counter, defaultdict
from .cats import NOT_SPENDING, is_pay, is_lumpy

D = dt.date.fromisoformat


def merchant_key(t):
    s = (t.get('merchant') or t.get('name') or '').upper()
    s = re.sub(r'(DES|ID|INDN|CO ID|CONF)[:#].*', ' ', s)  # bank ACH tails differ every time
    s = re.sub(r'[^A-Z ]', ' ', s.replace('.COM', ''))
    return ' '.join(w for w in s.split() if len(w) > 1)[:22].strip() or '?'


def display_name(t):
    name = t.get('merchant') or t.get('name') or ''
    name = re.split(r'(?i),?\s+(DES:|ID:|INDN:|Conf#|Confirmation#)', name)[0]
    return name[:36].strip().title() if name.isupper() else name[:36].strip()


def _lanes(ts, tolerance=.2):
    """One merchant can bill several plans (Apple). Split by price, letting a price creep up over time."""
    lanes = []
    for t in sorted(ts, key=lambda t: t['date']):
        amt = abs(t['amount'])
        lane = next((l for l in lanes if abs(amt - abs(l[-1]['amount'])) <= tolerance * abs(l[-1]['amount'])), None)
        lane.append(t) if lane else lanes.append([t])
    return lanes


def _cadence(gap):
    if 6 <= gap <= 8:
        return 'week'
    if 13 <= gap <= 16:
        return '2 weeks'
    if 26 <= gap <= 35:
        return 'month'
    if 85 <= gap <= 95:
        return 'quarter'
    if 350 <= gap <= 380:
        return 'year'
    return None


def series(tx, today, pick, min_count=3, tolerance=.2):
    """Groups of charges with a steady gap and similar amounts that are still going."""
    groups = defaultdict(list)
    for t in tx:
        if not t['pending'] and pick(t):
            groups[merchant_key(t)].append(t)
    out = []
    for key, ts in groups.items():
        for lane in _lanes(ts, tolerance):
            if len(lane) < 2:
                continue
            days = [(D(b['date']) - D(a['date'])).days for a, b in zip(lane, lane[1:])]
            gap = statistics.median(days)
            kind = _cadence(gap)
            steady = sum(abs(d - gap) <= max(4, gap * .15) for d in days) >= .7 * len(days)
            last = D(lane[-1]['date'])
            if not kind or not steady or (today - last).days > gap * 1.6:
                continue
            if len(lane) < min_count and kind != 'year' and lane[-1].get('cat') != 'Subscriptions':
                continue
            amts = [abs(t['amount']) for t in lane]
            out.append({'key': key, 'name': display_name(lane[-1]), 'every': kind, 'gap': gap, 'amount': amts[-1],
                        'per_month': amts[-1] * 30.44 / gap, 'first': lane[0]['date'], 'last': lane[-1]['date'],
                        'next': (last + dt.timedelta(days=round(gap))).isoformat(), 'count': len(lane),
                        'raised': round(amts[-1] - amts[0], 2) if amts[-1] > amts[0] * 1.05 + 1 else 0,
                        'days': [D(t['date']).day for t in lane], 'dates': [t['date'] for t in lane],
                        'cat': lane[-1].get('cat'), 'acct_type': lane[-1].get('acct_type'), 'logo': lane[-1].get('logo'),
                        'owner': lane[-1].get('owner'), 'line': lane[-1].get('line')})
    return out


# Places you buy things as you go. A coffee shop or burrito place seen once a month is a habit, not a subscription.
NEVER_SUB = {'Dining', 'Groceries', 'Gas & auto', 'Shopping', 'Amazon', 'Travel', 'Home & garden', 'Personal care',
             'Gifts & giving', 'Cash & Zelle', 'Taxes & fees', 'Education', 'Other'}


def subscriptions(tx, today):
    """Real subscriptions and monthly payments: the same price, on a steady monthly (or yearly) date, still going.
    Yearly ones only count if the bank calls them a subscription; one charge alone never counts."""
    keep = lambda t: (t['amount'] > 0 and t['cat'] not in NOT_SPENDING and t['cat'] not in NEVER_SUB
                      and not is_lumpy(t['cat']) and not is_pay(t['cat']))
    out = []
    for s in series(tx, today, keep, min_count=2, tolerance=.1):
        if s['every'] not in ('month', 'year') or (today - D(s['last'])).days > s['gap'] * 1.4:
            continue  # weekly or every-two-weeks charges aren't subscriptions; a missed month means it stopped
        if s['every'] == 'year' and s['cat'] != 'Subscriptions':
            continue
        if s['count'] < 3 and s['cat'] != 'Subscriptions':
            continue
        s['next'] = max(s['next'], today.isoformat())  # a few days late shows as due today, not in the past
        out.append(s)
    return sorted(out, key=lambda s: -s['per_month'])


def scheduled(schedules, rtx, today):
    """Services on a seasonal schedule (settings.schedules), e.g. lawn care: {"GREEN LAWN": {"name": "Green Lawn",
    "season": [4, 10], "in": [7, 35], "out": [14, 50]}} = every 7 days at $35 April to October, every 14 days at $50 the rest."""
    out = []
    for match, c in (schedules or {}).items():
        ts = sorted((t for t in rtx if match in f"{t['name']} {t.get('merchant') or ''}".upper() and t['amount'] > 0), key=lambda t: t['date'])
        if not ts:
            continue
        rule = lambda d: c['in'] if c['season'][0] <= d.month <= c['season'][1] else c['out']
        nxt = D(ts[-1]['date']) + dt.timedelta(days=rule(D(ts[-1]['date']))[0])
        while nxt < today:
            nxt += dt.timedelta(days=rule(nxt)[0])
        d, year = nxt, 0
        while d < nxt + dt.timedelta(days=365):
            year += rule(d)[1]; d += dt.timedelta(days=rule(d)[0])
        word = lambda n: 'week' if n == 7 else f'{n // 7} weeks' if n % 7 == 0 else f'{n} days'
        other, m = (c['out'], (c['season'][1] % 12 + 1, (c['season'][0] - 2) % 12 + 1)) if rule(nxt) == c['in'] else (c['in'], c['season'])
        out.append({'key': merchant_key(ts[-1]), 'name': c.get('name') or display_name(ts[-1]), 'amount': rule(nxt)[1], 'next': nxt.isoformat(),
                    'every': f"{word(rule(nxt)[0])} now · every {word(other[0])} at ${other[1]:g} {calendar.month_abbr[m[0]]}–{calendar.month_abbr[m[1]]}",
                    'per_year': round(year, 2), 'per_month': round(year / 12, 2), 'first': ts[0]['date'], 'last': ts[-1]['date'], 'count': len(ts),
                    'cat': ts[-1].get('cat'), 'logo': ts[-1].get('logo'), 'owner': ts[-1].get('owner'), 'line': ts[-1].get('line'),
                    'kind': 'sub', 'change': None, 'cancel': None, 'new': False, 'raised': 0})
    return out


def detect_pay(tx, today):
    """Paychecks: money in that repeats. Returns rows shaped like the pay table."""
    found = []
    for s in series(tx, today, lambda t: t['amount'] < 0 and is_pay(t['cat']) and t['acct_type'] == 'depository',
                    min_count=3, tolerance=.25):
        days = s['days'][-6:]
        if all(d <= 16 or d >= 26 for d in days) and 13 <= s['gap'] <= 17 and len(set(d <= 16 for d in days)) == 2:
            schedule, anchor = 'semimonthly', ''
        elif s['every'] == '2 weeks':
            schedule, anchor = 'biweekly', s['last']
        elif s['every'] == 'month':
            schedule, anchor = 'monthly', str(Counter(s['days']).most_common(1)[0][0])
        else:
            continue
        found.append({'name': s['name'], 'amount': round(s['amount'], 2), 'schedule': schedule, 'anchor': anchor,
                      'last': s['last'], 'cat': s['cat']})
    return found


def detect_bills(tx, today):
    """Monthly bills paid straight from checking (mortgage, utilities, insurance)."""
    keep = {'Housing', 'Utilities', 'Insurance', 'Loans', 'Subscriptions', 'Services', 'Health'}
    found = []
    for s in series(tx, today, lambda t: t['amount'] > 0 and t['acct_type'] == 'depository' and t['cat'] in keep,
                    min_count=2, tolerance=.35):
        if s['every'] != 'month':
            continue
        found.append({'name': s['name'], 'amount': round(s['amount'], 2),
                      'day': Counter(s['days']).most_common(1)[0][0], 'last': s['last'], 'cat': s['cat']})
    return found


CANCEL = json.load(open(os.path.join(os.path.dirname(__file__), 'cancel.json')))


def cancel_help(key):
    k = ' ' + key.upper() + ' '
    return next((c for c in CANCEL if any(' ' + w + ' ' in k or k.strip().startswith(w) for w in c['match'])), None)


def price_change(key, amount, rtx, today):
    """The latest price change of one subscription (same merchant, within 30% of today's price), if recent."""
    cs = sorted((t for t in rtx if t['amount'] > 0 and not t['pending'] and merchant_key(t) == key
                 and abs(t['amount'] - amount) <= .3 * amount), key=lambda t: t['date'])
    for a, b in list(zip(cs, cs[1:]))[::-1][:3]:
        if abs(b['amount'] - a['amount']) >= .5:
            if (today - D(b['date'])).days > 75:
                return None
            return {'delta': round(b['amount'] - a['amount'], 2), 'since': b['date'], 'was': a['amount']}
    return None


def next_day(day, today):
    d = today.replace(day=min(day, calendar.monthrange(today.year, today.month)[1]))
    if d < today:
        y, m = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        d = dt.date(y, m, min(day, calendar.monthrange(y, m)[1]))
    return d


def view(con, P, today, bills_table):
    """Everything the Recurring page and the alerts need."""
    from . import store
    rtx = [t for t in P['txns'] if t['acct_type'] in ('credit', 'depository') and not t.get('hidden')]
    state = {r['key']: r for r in store.rows(con, 'select * from recurring_state')}
    iso = today.isoformat()
    subs = []
    for s in subscriptions(rtx, today):
        st = state.get(s['key']) or {}
        if st.get('ignored'):
            continue
        c = cancel_help(s['key'])
        s.update(per_year=round(s['amount'] * (12 if s['every'] == 'month' else 1), 2), change=price_change(s['key'], s['amount'], rtx, today),
                 cancel={'name': c['name'], 'url': c['url'], 'steps': c['steps']} if c else None, kind='sub',
                 new=s['count'] <= 2 and not any(merchant_key(t) == s['key'] and t['date'] < s['first'] and t['amount'] > 0 for t in rtx))
        subs.append(s)
    subs += [s for s in scheduled(store.setting(con, 'schedules'), rtx, today) if s['key'] not in {x['key'] for x in subs} and not (state.get(s['key']) or {}).get('ignored')]
    subs.sort(key=lambda s: -s['per_month'])
    cancelled = []
    for key, st in state.items():
        if not st.get('cancelled_at'):
            continue
        ts = sorted((t for t in rtx if merchant_key(t) == key and t['amount'] > 0), key=lambda t: t['date'])
        after = [t for t in ts if t['date'] > st['cancelled_at'][:10]]
        cancelled.append({'key': key, 'name': display_name(ts[-1]) if ts else key.title(), 'cancelled_at': st['cancelled_at'][:10],
                          'charged_after': {'date': after[-1]['date'], 'amount': after[-1]['amount'], 'id': after[-1]['id']} if after else None,
                          'logo': ts[-1].get('logo') if ts else None})
    gone = {c['key'] for c in cancelled if not c['charged_after']}
    subs = [s for s in subs if s['key'] not in gone]
    bills = []
    for b in bills_table:
        try:
            d = next_day(int(b['day'] or 1), today)
            bills.append({'key': f"bill-{b['id']}", 'name': b['name'], 'amount': float(b['amount']), 'day': int(b['day'] or 1),
                          'next': d.isoformat(), 'cat': b['category'], 'kind': 'bill', 'every': 'month'})
        except (TypeError, ValueError):
            pass
    near = lambda a, b: a and b and abs(a - b) <= .2 * max(a, b)
    for b in P['detected']['bills']:
        if b['name'] and not any(near(b['amount'], x['amount']) for x in bills if x['key'].startswith('bill-')):
            key = merchant_key({'name': b['name']})
            if not (state.get(key) or {}).get('ignored'):
                bills.append({'key': key, 'name': b['name'], 'amount': b['amount'], 'day': b['day'], 'next': next_day(b['day'], today).isoformat(),
                              'cat': b['cat'], 'kind': 'bill', 'every': 'month'})
    for a in P['accounts']:
        if a['type'] == 'credit' and a.get('due_date') and a['due_date'] >= iso and (a.get('statement') or 0) > 0:
            paid = any(t['account_id'] == a['account_id'] and t['amount'] < 0 and t['cat'] in ('Card payments', 'Transfers')
                       and t['date'] >= (D(a['due_date']) - dt.timedelta(days=25)).isoformat() for t in P['txns'])
            if not paid:
                bills.append({'key': f"card-{a['account_id']}", 'name': f"{a['name']} card".replace('Card card', 'Card'), 'amount': a['statement'],
                              'next': a['due_date'], 'kind': 'card', 'every': 'month', 'owner': a.get('owner')})
    # Late: an expected bill that hasn't posted 3 days after its usual day
    late = []
    for b in bills:
        if b['kind'] != 'bill':
            continue
        due = today.replace(day=min(b['day'], calendar.monthrange(today.year, today.month)[1]))
        if (today - due).days < 3:
            continue
        lo = (due - dt.timedelta(days=10)).isoformat()
        posted = any(lo <= t['date'] <= iso and t['amount'] > 0 and abs(t['amount'] - b['amount']) <= .35 * b['amount']
                     and (t['cat'] == b['cat'] or merchant_key(t) == b['key']) for t in rtx)
        if not posted:
            late.append({'key': b['key'], 'name': b['name'], 'amount': b['amount'], 'due': due.isoformat()})
    income = []
    for p in detect_pay(rtx, today):
        from .plan import pay_dates
        nxt = next(iter(pay_dates(p, today - dt.timedelta(days=1), today + dt.timedelta(days=40))), None)
        income.append(dict(p, next=nxt.isoformat() if nxt else None, kind='pay'))
    end30, end7 = (today + dt.timedelta(days=30)).isoformat(), (today + dt.timedelta(days=6)).isoformat()
    upcoming = sorted((x for x in subs + bills if iso <= x['next'] <= end30), key=lambda x: (x['next'], -x['amount']))
    week = [x for x in upcoming if x['next'] <= end7]
    strip = [{'date': (today + dt.timedelta(days=i)).isoformat()} for i in range(7)]
    for d in strip:
        d['n'] = sum(1 for x in week if x['next'] == d['date'])
    return {'subs': subs, 'bills': sorted(bills, key=lambda b: b['next']), 'income': income, 'coming': upcoming, 'week': week,
            'week_total': round(sum(x['amount'] for x in week), 2), 'strip': strip, 'late': late, 'cancelled': cancelled,
            'subs_year': round(sum(s['per_year'] for s in subs), 2)}
