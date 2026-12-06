"""Alerts: Mac notifications after each sync (once per key, never in quiet hours), and the same list for the To do card."""
import calendar, datetime as dt, subprocess
from . import store

KINDS = {  # kind -> label in Settings
    'bill_soon': 'Bill due soon', 'low_balance': 'Low balance', 'big_charge': 'Big charge', 'line_almost': 'Line almost out',
    'line_over': 'Line over', 'price_up': 'Price went up', 'new_recurring': 'New recurring charge', 'after_cancel': 'Charged after cancel',
    'extra_income': 'Extra income', 'card_due': 'Card payment due', 'money_date': 'Sunday money date', 'bank_fix': 'Bank needs sign-in',
    'late_bill': 'Late bill',
}
QUIET = (21, 8)  # no notifications from 9pm to 8am; they wait for the next run


def quiet(now=None):
    h = (now or dt.datetime.now()).hour
    return h >= QUIET[0] or h < QUIET[1]


def send(con, key, title, msg, now=None):
    """One Mac notification per key. In quiet hours nothing is sent or recorded, so it goes out at the next run."""
    if store.DEMO or not store.setting(con, 'notify', True) or quiet(now):
        return False
    if con.execute('select 1 from alerts where key=?', (key,)).fetchone():
        return False
    # Title and text go in as arguments, never as AppleScript code
    subprocess.run(['osascript', '-e', 'on run argv', '-e',
                    'display notification (item 2 of argv) with title (item 1 of argv)', '-e', 'end run',
                    title, msg], capture_output=True, timeout=10)
    con.execute('insert or replace into alerts values(?,?)', (key, dt.datetime.now().isoformat(timespec='seconds')))
    con.commit()
    return True


def money(v):
    return f"${v:,.2f}" if abs(v) < 100 else f"${v:,.0f}"


def weekday(d):
    return dt.date.fromisoformat(d).strftime('%A')


def weekly(P, B, today):
    """Sunday summary: (key, title, text). The week is the 7 days ending on the last Sunday."""
    from .budget import is_spend
    sun = today - dt.timedelta(days=(today.weekday() + 1) % 7)
    mon = sun - dt.timedelta(days=6)
    from .budget import FIXED
    skip = {l['name'] for l in B['lines'] if l['kind'] == 'saveup' or l['grp'] == 'saved' or l['name'] in FIXED}  # everyday spending only, like the money date sheet
    week = sum(t['amount'] for t in P['txns'] if is_spend(t) and t.get('line') and t['line'] not in skip and mon.isoformat() <= t['date'] <= sun.isoformat())
    M = B['months'][today.strftime('%Y-%m')]
    left = f"${M['left']:,.0f} left for {today:%B}." if M['left'] >= 0 else f"${-M['left']:,.0f} over the plan for {today:%B}."
    pace = 'Over the plan.' if M['left'] < 0 else 'Spending a bit fast.' if M['fast'] else 'On track.'
    return (f"weekly-{sun.isocalendar()[0]}-W{sun.isocalendar()[1]:02d}", f"Twofold · week of {mon:%b} {mon.day}",
            f"${week:,.0f} spent this week. {left} {pace}")


def build(con, P, B, R, today):
    """Every alert that's true today: dicts with kind, key, title, text, at (when it happened) and go (what to open)."""
    out, iso = [], today.isoformat()
    T, cushion = P['totals'], P['totals']['cushion']
    add = lambda kind, key, title, text, at=iso, go=None: out.append({'kind': kind, 'key': key, 'title': title, 'text': text, 'at': at, 'go': go})
    acct = {a['account_id']: a for a in P['all_accounts']}
    # Checking day by day from the forecast (pay, bills, card payments, typical spending)
    has_checking = any(a['type'] == 'depository' and not a.get('hidden') and a.get('item_id') != 'manual' for a in P['all_accounts'])
    fc = [r for r in P['plan'] if r['date'] >= iso] if has_checking else []  # manual mode: no checking to forecast
    low_by = lambda d: min((r['balance'] for r in fc if r['date'] <= d), default=T['checking'])

    in2 = (today + dt.timedelta(days=2)).isoformat()
    for b in R['bills']:
        if b['kind'] == 'bill' and b['next'] == in2:
            text = f"{b['name']} {money(b['amount'])} due {weekday(b['next'])}."
            if low_by(in2) < cushion:
                text += f" Checking would drop to {money(low_by(in2))}."
            add('bill_soon', f"bill-{b['key']}-{b['next']}", 'Bill due soon', text, go='#activity/recurring')
    week = [r for r in fc if r['date'] <= (today + dt.timedelta(days=7)).isoformat()]
    if week:
        low = min(week, key=lambda r: r['balance'])
        if low['balance'] < cushion:
            d = dt.date.fromisoformat(low['date'])
            add('low_balance', f"low-{low['date']}", 'Checking is running low', f"Checking may dip to {money(low['balance'])} on {d:%b} {d.day}.",
                go='#activity/recurring')
    big = store.setting(con, 'big_purchase', 500) or 500
    from .budget import FIXED
    saved = {l['name'] for l in B['lines'] if l['grp'] == 'saved'}  # moving money to savings or investing isn't a charge
    for t in P['recent']:
        if (t.get('line') and t['line'] not in FIXED and t['line'] not in saved) or t.get('isbig'):
            if t['amount'] >= big and not t['pending']:
                a = acct.get(t['account_id']) or {}
                whose = f"on {a['owner']}'s card" if a.get('type') == 'credit' and a.get('owner') else 'from checking' if a.get('type') == 'depository' else 'on a card'
                place = 'a fun money purchase' if t.get('private') else (t['merchant'] or t['name'] or '')[:30]
                add('big_charge', f"big-{t['id']}", 'Big charge', f"{money(t['amount'])} at {place} {whose}.".replace('at a fun', 'for a fun'),
                    t['date'], f"txn:{t['id']}")
    M = B['months'].get(today.strftime('%Y-%m'))
    if M:
        n = calendar.monthrange(today.year, today.month)[1]
        days_left = n - today.day
        for l in M['lines']:
            if l['grp'] not in ('needs', 'wants') or l['avail'] <= 0 or l['kind'] == 'saveup' or (l['fixed'] and l['spent'] <= l['avail'] + .5):
                continue
            pct = l['spent'] / l['avail']
            if l['spent'] > l['avail'] + .5:
                add('line_over', f"over-{l['name']}-{M['m']}", f"{l['name']} is over",
                    f"{l['name']} is over the plan: {money(l['spent'])} of {money(l['avail'])}.", go=f"line:{l['name']}")
            elif pct >= .9 and days_left >= 7:
                add('line_almost', f"almost-{l['name']}-{M['m']}", f"{l['name']} is almost out",
                    f"{l['name']} is {int(pct * 100)}% used with {days_left} days left.", go=f"line:{l['name']}")
        if M['income']['extra'] > 0 and not M['income']['choice']:
            add('extra_income', f"extra-{M['m']}", 'Extra income', f"Extra {money(M['income']['extra'])} came in. Give it a job.",
                max(c['date'] for c in M['income']['extra_items']), '#plan')
    for s in R['subs']:
        c = s.get('change')
        if c and c['delta'] > 0:
            add('price_up', f"price-{s['key']}-{c['since']}", 'Price went up', f"{s['name']} went up {money(c['delta'])} (now {money(s['amount'])}).",
                c['since'], f"sub:{s['key']}")
        if s.get('new') and s['every'] == 'month':
            add('new_recurring', f"new-{s['key']}", 'New recurring charge', f"New monthly charge: {s['name']} {money(s['amount'])}.",
                s['last'], f"sub:{s['key']}")
    for c in R['cancelled']:
        if c['charged_after']:
            add('after_cancel', f"cancel-{c['key']}-{c['charged_after']['date']}", 'Charged after cancel',
                f"{c['name']} charged again after you cancelled.", c['charged_after']['date'], '#activity/recurring')
    for b in R['late']:
        add('late_bill', f"late-{b['key']}-{b['due']}", 'Late bill', f"{b['name']} hasn't posted yet.", b['due'], '#activity/recurring')
    in3 = (today + dt.timedelta(days=3)).isoformat()
    for b in R['bills']:
        if b['kind'] == 'card' and iso <= b['next'] <= in3:
            add('card_due', f"card-{b['key']}-{b['next']}", 'Card payment due', f"{b['name']} {money(b['amount'])} due {weekday(b['next'])}.",
                go='#activity/recurring')
    for i in P['items']:
        if i['error']:
            add('bank_fix', f"reconnect-{i['item_id']}-{iso}", 'Twofold', f"{i['institution']} needs you to sign in again.", go='settings')
    if today.weekday() == 6 and M:
        key, title, text = weekly(P, B, today)
        add('money_date', key, title, text, go='moneydate')
    on = store.setting(con, 'alerts', {}) or {}
    for a in out:
        a['on'] = on.get(a['kind'], True)
    return sorted(out, key=lambda a: a['at'], reverse=True)


def deliver(con, alerts, now=None):
    """Send each alert that's on and hasn't gone out yet. Returns the ones sent. The very first run only takes note of what's
    already true, so switching to this version doesn't fire a burst of old news."""
    if not store.DEMO and not store.setting(con, 'alerts_seeded'):
        con.executemany('insert or ignore into alerts values(?,?)', [(a['key'], dt.datetime.now().isoformat(timespec='seconds')) for a in alerts])
        store.set_setting(con, 'alerts_seeded', True)
        con.commit()
        return []
    return [a for a in alerts if a['on'] and send(con, a['key'], a['title'], a['text'], now)]


def check_limits(con, P=None):
    """Lines that went over (kept for the old /api/limits route)."""
    run(con)


def run(con, preview=None):
    from . import state
    S = state.build(con, preview=preview)
    return deliver(con, S['alerts'])


def after_sync(con):
    run(con)
