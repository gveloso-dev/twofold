"""Everything the app shows, computed from the database: balances, net worth, the cash forecast, safe to spend,
spending limits, goals, reports, detected paychecks and bills, the weekly summary and the setup checklist."""
import calendar, datetime as dt, json, statistics
from collections import defaultdict
from . import store, recurring
from .cats import NOT_SPENDING, SPENDING, OTHER, DEFAULT_RULES, categorize, is_pay, is_lumpy, is_unlinked_card

D = dt.date


def last_business_day(y, m, day):
    d = D(y, m, min(day, calendar.monthrange(y, m)[1]))
    while d.weekday() > 4:
        d -= dt.timedelta(days=1)
    return d


def months_between(start, end):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    return D(d.year + y, m + 1, min(d.day, calendar.monthrange(d.year + y, m + 1)[1]))


def full_months(today, n):
    """The last n full calendar months before today's month, newest first ('2026-10', '2026-09', ...)."""
    first = today.replace(day=1)
    return [add_months(first, -i - 1).strftime('%Y-%m') for i in range(n)]


def pay_dates(p, start, end):
    if p['schedule'] == 'biweekly':
        d = D.fromisoformat(p['anchor'])
        while d <= start:
            d += dt.timedelta(days=14)
        while d - dt.timedelta(days=14) > start:
            d -= dt.timedelta(days=14)
        while d <= end:
            yield d
            d += dt.timedelta(days=14)
    else:  # semimonthly (15th + last business day) or monthly (anchor = day of month)
        days = [15, 31] if p['schedule'] == 'semimonthly' else [min(31, max(1, int(p['anchor'] or 1)))]
        for y, m in months_between(start, end):
            for day in days:
                d = last_business_day(y, m, day)
                if start < d <= end:
                    yield d


def txns(con, since, viewer=None, until=None):
    """Transactions from accounts you count (a joint account linked twice is counted once), with card payments
    matched: money leaving checking that shows up as a payment on a linked card is moving money, not spending.
    The other person's fun money comes back as just "Fun money": no merchant, no note, no logo."""
    tx = store.rows(con, """select t.*, coalesce(t.user_category, t.category) as cat, a.type as acct_type, a.subtype,
      a.name as acct_name, a.mask, a.owner, a.item_id from txns t join accounts a using(account_id) where t.date >= ? and t.date <= ?
      and a.hidden = 0 order by t.date desc, t.id""", since, until or '9999')
    fun = store.setting(con, 'fun') or {}
    rules = sorted((fun.get('rules') or {}).items(), key=lambda kv: -len(kv[0]))
    for t in tx:
        if not t['fun'] and fun.get('on') and t['amount'] > 0:
            text = f"{t['name'] or ''} {t['merchant'] or ''}".upper()
            t['fun'] = next((who for match, who in rules if match in text), None)
        if t['fun'] and t['fun'] != viewer:
            t.update(name='Fun money', merchant='Fun money', logo=None, private=1)
    paid = defaultdict(list)  # amount -> dates of payments received on linked cards
    for t in tx:
        if t['acct_type'] == 'credit' and t['amount'] < 0 and t['cat'] in ('Card payments', 'Transfers'):
            paid[round(-t['amount'], 2)].append(D.fromisoformat(t['date']))
    def take(t):
        ds = paid.get(round(t['amount'], 2))
        hit = next((d for d in ds or [] if 0 <= (d - D.fromisoformat(t['date'])).days <= 6), None)
        if hit:
            ds.remove(hit)
        return hit
    out = sorted((t for t in tx if t['acct_type'] == 'depository' and t['amount'] > 0), key=lambda t: t['date'])
    for t in out:  # real card payments claim their card credits first
        if t['cat'] == 'Card payments':
            take(t)
    for t in out:  # then payments to a card you've since linked (or that came in as a plain transfer)
        if not t['user_category'] and (is_unlinked_card(t['cat']) or t['cat'] in ('Transfers', 'Other')) and take(t):
            t['was'], t['cat'] = t['cat'], 'Card payments'
    return tx


def spending(t):
    """Money spent in a real category (card purchases and checking bills); refunds count against it."""
    return t['cat'] not in NOT_SPENDING and not is_pay(t['cat']) and t['acct_type'] in ('credit', 'depository')


def everyday(t):
    return spending(t) and not is_lumpy(t['cat'])


def bill_dates(b, start, end):
    for y, m in months_between(start, end):
        d = D(y, m, min(int(b['day'] or 1), calendar.monthrange(y, m)[1]))
        if start < d <= end:
            yield d


def forecast(con, today, until, checking, pace, accts, everyday_est=True, extra=()):
    """Checking balance day by day: paychecks, bills, card payments, one-time costs, and estimates for everyday
    spending and cards that aren't linked. A row Twofold can't read is skipped, never fatal."""
    ev = []
    for p in store.rows(con, 'select * from pay'):
        try:
            ev += [(d, p['name'], float(p['amount']), 'Pay') for d in pay_dates(p, today, until)]
        except (ValueError, TypeError):
            pass
    for b in store.rows(con, 'select * from bills'):
        try:
            ev += [(d, b['name'], -float(b['amount']), 'Bill') for d in bill_dates(b, today, until)]
        except (ValueError, TypeError):
            pass
    for p in store.rows(con, 'select * from planned'):
        try:
            d = D.fromisoformat(p['date'])
            if today < d <= until:
                ev.append((d, p['item'], -float(p['amount']), 'Planned'))
        except (ValueError, TypeError):
            pass
    for a in accts:  # card balances already spent: the statement on its due date, the rest a month later
        if a['type'] != 'credit' or not a.get('due_date') or not (a['current'] or 0) > 0:
            continue
        due, rest = D.fromisoformat(a['due_date']), a['current']
        if due > today and (a['statement'] or 0) > 0:
            amt = min(a['statement'], rest)
            ev.append((due, f"{a['name']} payment", -amt, 'Card'))
            rest -= amt
        nxt = add_months(due, 1) if due <= today or (a['statement'] or 0) > 0 else due
        if rest > 1 and nxt <= until:
            ev.append((nxt, f"{a['name']} payment", -round(rest, 2), 'Card'))
    weekly = ([('Everyday spending (estimate)', pace)] if everyday_est and pace else []) + list(extra)
    for name, per_month in weekly:
        d = today + dt.timedelta(days=7)
        while d <= until + dt.timedelta(days=6):
            days = 7 - max(0, (d - until).days)
            ev.append((min(d, until), name, -round(per_month * days / 30.44, 2), 'Estimate'))
            d += dt.timedelta(days=7)
    bal = checking
    rows = [{'date': today.isoformat(), 'item': 'Checking today', 'amount': 0, 'kind': 'Balance', 'balance': round(bal, 2)}]
    for d, name, amt, kind in sorted(ev, key=lambda e: (e[0], -e[2])):
        bal += amt
        rows.append({'date': d.isoformat(), 'item': name, 'amount': round(amt, 2), 'kind': kind, 'balance': round(bal, 2)})
    return rows


def goal_status(g, accts, today):
    try:
        ids = json.loads(g['accounts'] or '[]')
    except ValueError:
        ids = []
    linked = [a for a in accts if a['account_id'] in ids]
    saved = sum(a['current'] or 0 for a in linked) if linked else (g['saved'] or 0)
    target, monthly = g['target'] or 0, g['monthly'] or 0
    left = max(0, target - saved)
    out = dict(g, accounts=ids, saved_now=round(saved, 2), left=round(left, 2),
               pct=min(1, saved / target) if target else 0, projected=None, needed=None, state='done' if not left else None)
    if left and monthly > 0:
        out['projected'] = add_months(today, int(-(-left // monthly))).isoformat()
    if g['target_date']:
        td = D.fromisoformat(g['target_date'])
        months = max(1, (td.year - today.year) * 12 + td.month - today.month)
        out['needed'] = round(left / months, 2)
        if left:
            out['state'] = 'on track' if out['projected'] and out['projected'] <= g['target_date'] else 'behind'
    elif left:
        out['state'] = 'on track' if monthly > 0 else 'not started'
    return out


def compute(con, today=None, preview=None, viewer=None):
    today = preview or today or D.today()  # ?date= previews any day (as if later transactions hadn't happened yet)
    S = lambda k, d=None: store.setting(con, k, d)
    all_accts = store.rows(con, 'select * from accounts order by type, name')
    accts = [a for a in all_accts if not a['hidden']]
    manual = store.rows(con, 'select * from manual order by kind, name')
    checking = sum(a['available'] if a['available'] is not None else a['current'] or 0
                   for a in accts if a['type'] == 'depository' and a['subtype'] == 'checking')
    savings = sum(a['current'] or 0 for a in accts if a['type'] == 'depository' and a['subtype'] != 'checking')
    owed = sum(a['current'] or 0 for a in accts if a['type'] == 'credit')
    invest = sum(a['current'] or 0 for a in accts if a['type'] == 'investment')
    loans = sum(a['current'] or 0 for a in accts if a['type'] == 'loan')
    cash = sum(a['current'] or 0 for a in accts if a['type'] == 'depository')
    assets = cash + invest + sum(m['balance'] or 0 for m in manual if m['kind'] == 'Asset')
    liabilities = owed + loans + sum(m['balance'] or 0 for m in manual if m['kind'] == 'Liability')

    all_tx = txns(con, (today - dt.timedelta(days=430)).isoformat(), viewer, today.isoformat() if preview else None)
    tx = [t for t in all_tx if not t['hidden']]  # hidden ones count nowhere

    # Spending and pay by month
    monthly = defaultdict(lambda: defaultdict(float))
    for t in tx:
        if t['pending']:
            continue
        m = t['date'][:7]
        if spending(t):
            monthly[m][t['cat']] += t['amount']
        elif t['amount'] < 0 and is_pay(t['cat']):
            monthly[m]['_in'] += -t['amount']
    # Saving, the way the plan counts it: investing = money sent to the brokerage; savings = money moved in (minus out) of the
    # high-yield savings account, not counting card payments made from it or interest
    for t in tx:
        if t['pending']:
            continue
        if t.get('subtype') == 'checking' and t['amount'] > 0 and (S('saved_match') or 'BROKERAGE').upper() in (t['name'] or '').upper():
            monthly[t['date'][:7]]['_saved'] += t['amount']
        elif t.get('subtype') == 'savings' and (S('hysa_match') or 'SAVINGS').upper() in (t['acct_name'] or '').upper() and t['cat'] in ('Transfers', 'Saving & investing'):
            monthly[t['date'][:7]]['_hysa'] -= t['amount']

    first = today.replace(day=1)
    full = full_months(today, 6)
    last3 = full[:3]
    # Everyday spending (not housing, utilities or payments to cards you haven't linked): a typical month is the
    # middle value of the last 6 full months, so one odd month doesn't skew it. Used everywhere "typical" appears.
    # A card linked recently: its payments from before the link are the only record of what was spent on it then
    linked = {t['was'] for t in tx if t.get('was') and is_unlinked_card(t['was'])}
    every6 = [sum(v for c, v in monthly[m].items() if not c.startswith('_') and (not is_lumpy(c) or c in linked))
              for m in full if m in monthly]
    pace_auto = statistics.median(every6) if every6 else 0
    pace = S('everyday_month') or pace_auto
    paid = [m for m in full if m in monthly and monthly[m].get('_in')]  # typical month of all spending and pay
    typical_spend = statistics.median(sum(v for c, v in monthly[m].items() if not c.startswith('_')) for m in paid) if paid else 0
    typical_pay = statistics.median(monthly[m]['_in'] for m in paid) if paid else 0
    unlinked = defaultdict(list)
    for m in full:
        for c, v in monthly.get(m, {}).items():
            if is_unlinked_card(c):
                unlinked[c].append(v)
    card_est = [(f"{c[5:].strip()} (estimate)", statistics.median(v + [0] * (len(full) - len(v))))
                for c, v in unlinked.items() if c not in linked]
    card_est = [(n, v) for n, v in card_est if v > 0]

    # Agreed spending limits: spent so far plus a typical rest-of-month gives the projection
    this = today.strftime('%Y-%m')
    dim = calendar.monthrange(today.year, today.month)[1]
    rest = 1 - today.day / dim
    now_spent = defaultdict(float)  # this month, pending charges included
    for t in tx:
        if t['date'][:7] == this and spending(t):
            now_spent[t['cat']] += t['amount']
    rl = dict(DEFAULT_RULES, **{r['match']: r['category'] for r in store.rows(con, 'select * from rules')})
    month_end = today.replace(day=dim)
    due, has_bill = defaultdict(float), set()  # bills still to come this month, by category (set on the bill, else guessed)
    for b in store.rows(con, 'select * from bills'):
        try:
            c = b['category'] or categorize({'name': b['name'], 'amount': b['amount']}, rl)
            has_bill.add(c)
            due[c] += float(b['amount']) * len(list(bill_dates(b, today, month_end)))
        except (ValueError, TypeError):
            pass
    budgets = []
    for b in store.rows(con, 'select * from budget order by target desc'):
        spent = now_spent.get(b['category'], 0)
        avg = sum(monthly[m].get(b['category'], 0) for m in last3 if m in monthly) / 3
        # bills come once a month: spent so far plus bills still due; everything else: plus a typical rest-of-month
        if is_lumpy(b['category']):
            projected = spent + due[b['category']] if b['category'] in has_bill else max(spent, avg)
        else:
            projected = spent + avg * rest
        pct = spent / b['target'] if b['target'] else 0
        risky = pct >= .8 or (projected > b['target'] * 1.02 and not is_lumpy(b['category']))
        state = 'over' if spent > b['target'] else 'risk' if risky else 'ok'
        budgets.append(dict(b, spent=round(spent, 2), avg=round(avg, 2), projected=round(projected, 2), pct=pct,
                            state=state, left=round(b['target'] - spent, 2)))

    # Cash forecast through plan_until; the 30-day low with and without the everyday estimate
    until = D.fromisoformat(S('plan_until') or (today + dt.timedelta(days=60)).isoformat())
    until = max(until, today + dt.timedelta(days=30))
    cushion = S('cushion', 500)
    funds = store.rows(con, 'select * from funds')
    cash_extra = sum(f['amount'] or 0 for f in funds if f['kind'] == 'Cash')
    credit = sum(f['amount'] or 0 for f in funds if f['kind'] == 'Store credit')
    plan = forecast(con, today, until, checking + cash_extra, pace, accts, extra=card_est)
    in30 = (today + dt.timedelta(days=30)).isoformat()
    low = min(plan, key=lambda r: r['balance'])
    low30 = min((r for r in plan if r['date'] <= in30), key=lambda r: r['balance'])
    free = plan[-1]['balance']

    # Safe to spend: the lowest checking gets in the next 30 days from known money in and out, minus your cushion
    known = forecast(con, today, today + dt.timedelta(days=30), checking, 0, accts, everyday_est=False, extra=card_est)
    klow = min(known, key=lambda r: r['balance'])
    pays = [r for r in known if r['kind'] == 'Pay']  # (unlinked-card estimates count as known: that money is spoken for)
    nxt = pays[0] if pays else None
    days = (D.fromisoformat(nxt['date']) - today).days if nxt else 30
    safe_amt = max(0, klow['balance'] - cushion)
    safe = {'amount': round(safe_amt, 2), 'per_day': round(safe_amt / 30, 2), 'usual_day': round(pace / 30.44, 2),
            'days_to_pay': days, 'next_pay': nxt, 'low': klow}

    # Wish list verdicts
    wishes, cash_left, credit_left = [], free, credit
    bonus = max(0, cushion - free)
    for w in store.rows(con, 'select * from wishes order by bought, rank'):
        w = dict(w, price=float(w['price'] or 0), saved=float(w['original'] or w['price'] or 0) - float(w['price'] or 0), bonus_needed=None)
        if w['bought']:
            w['verdict'] = 'Bought'
        elif w['grp'] == 'Not on sale':
            w['verdict'] = 'Wait'
        elif w['pay_with'] == 'Store credit' and w['price'] <= credit_left:
            credit_left -= w['price']
            w['verdict'] = 'Buy now · store credit'
        elif cash_left - w['price'] >= cushion:
            cash_left -= w['price']
            w['verdict'] = 'Buy now · cash'
        else:
            bonus += w['price']
            w['verdict'] = 'Wait'
            w['bonus_needed'] = round(bonus, 2)
        wishes.append(w)

    # Detected paychecks and bills you haven't added yet
    rtx = [t for t in tx if t['acct_type'] in ('credit', 'depository')]
    pay_rows, bill_rows = store.rows(con, 'select * from pay'), store.rows(con, 'select * from bills')
    dismissed = set(S('dismissed', []))
    near = lambda a, b, tol: a and b and abs(a - b) <= tol * max(a, b)
    words = lambda s: {w for w in (s or '').lower().replace('&', ' ').split() if len(w) > 3}
    detected = {
        'pay': [p for p in recurring.detect_pay(rtx, today) if f"pay-{p['name']}" not in dismissed
                and not any(near(p['amount'], r['amount'], .15) for r in pay_rows)],
        'bills': [b for b in recurring.detect_bills(rtx, today) if f"bill-{b['name']}" not in dismissed
                  and not any(near(b['amount'], r['amount'], .2) or words(b['name']) & words(r['name']) for r in bill_rows)],
    }
    subs = recurring.subscriptions(rtx, today)

    # Goals
    goals = [goal_status(g, all_accts, today) for g in store.rows(con, 'select * from goals order by id')]

    # Net worth history (one row a day from the sync), with today's numbers
    hist = store.rows(con, 'select * from snapshots order by date')
    if not hist or hist[-1]['date'] != today.isoformat():
        hist.append({'date': today.isoformat(), 'assets': assets, 'liabilities': liabilities,
                     'net': assets - liabilities, 'cash': cash})
    else:
        hist[-1].update(assets=assets, liabilities=liabilities, net=assets - liabilities, cash=cash)

    # Reports: top merchants over 12 months
    since12 = (first - dt.timedelta(days=365)).isoformat()
    merch = defaultdict(lambda: [0.0, 0, ''])
    for t in tx:
        if spending(t) and not t['pending'] and t['date'] >= since12 and not is_lumpy(t['cat']):
            k = recurring.merchant_key(t)
            merch[k][0] += t['amount']
            merch[k][1] += 1
            merch[k][2] = merch[k][2] or recurring.display_name(t)
    top = [{'name': v[2], 'total': round(v[0], 2), 'count': v[1]} for v in sorted(merch.values(), key=lambda v: -v[0])[:15]]

    used = {t['cat'] for t in tx} | {b['category'] for b in budgets} | {r['category'] for r in store.rows(con, 'select category from rules')}
    categories = SPENDING + sorted(c for c in used if c not in SPENDING and c not in OTHER) + OTHER

    items = store.rows(con, 'select * from items')
    rules = store.rows(con, 'select * from rules order by match')
    names = S('names', [])
    has_keys = bool(store.secret('plaid_client_id') and store.secret('plaid_secret'))
    setup = [
        {'key': 'names', 'label': 'Add your names', 'done': len(names) >= 1, 'go': 'settings/household'},
        {'key': 'keys', 'label': 'Enter your Plaid keys', 'done': has_keys, 'go': 'settings/data'},
        {'key': 'banks', 'label': 'Connect your banks', 'done': bool(items), 'go': 'accounts'},
        {'key': 'pay', 'label': 'Confirm your paychecks', 'done': bool(pay_rows), 'go': 'settings/pay'},
        {'key': 'bills', 'label': 'Confirm your bills', 'done': bool(bill_rows), 'go': 'settings/bills'},
        {'key': 'limits', 'label': 'Agree on spending limits', 'done': bool(budgets), 'go': 'limits'},
        {'key': 'goal', 'label': 'Add a savings goal', 'done': bool(goals), 'go': 'goals'},
    ]

    out = {
        'today': today.isoformat(),
        'household': {'names': names, 'phone': S('partner_phone', '')},
        'totals': {'checking': checking, 'savings': savings, 'owed': owed, 'invest': invest, 'loans': loans,
                   'cash': cash, 'assets': assets, 'liabilities': liabilities, 'net': assets - liabilities,
                   'pace': pace, 'pace_auto': pace_auto, 'typical_spend': typical_spend, 'typical_pay': typical_pay, 'card_est': [{'name': n, 'month': round(v, 2)} for n, v in card_est], 'free': free, 'low': low, 'low30': low30, 'cushion': cushion,
                   'credit': credit, 'credit_left': credit_left, 'until': until.isoformat(),
                   'shortfall': max(0, cushion - free)},
        'safe': safe,
        'accounts': accts, 'all_accounts': all_accts, 'manual': manual, 'items': items, 'networth': hist,
        'monthly': [{'month': m, **{k: round(v, 2) for k, v in monthly[m].items()}} for m in sorted(monthly)[-13:]],
        'budgets': budgets, 'agreed': S('limits_agreed'), 'goals': goals,
        'now_linked': sorted(c for c in linked if any(r['category'] == c for r in store.rows(con, 'select category from rules'))),
        'plan': plan, 'wishes': wishes, 'funds': funds, 'bills': bill_rows, 'pay': pay_rows,
        'planned': store.rows(con, 'select * from planned order by date'), 'rules': rules,
        'detected': detected, 'subscriptions': subs[:30], 'top_merchants': top, 'categories': categories,
        'txns': all_tx, 'recent': [t for t in tx if t['date'] >= (today - dt.timedelta(days=7)).isoformat()],
        'last_sync': (store.rows(con, 'select * from syncs order by at desc limit 1') or [None])[0],
        'settings': {'plan_until': until.isoformat(), 'cushion': cushion, 'everyday_month': S('everyday_month'),
                     'notify': S('notify', True), 'big_purchase': S('big_purchase', 500),
                     'setup_hidden': S('setup_hidden', False),
                     'buckets': S('buckets', {}), 'dreams': S('dreams', []), 'efund': S('efund'), 'bonuses': S('bonuses', [])},
        'setup': setup, 'has_keys': has_keys,
    }
    return out
