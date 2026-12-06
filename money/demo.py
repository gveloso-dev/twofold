"""A made-up household ("Alex & Sam") with 6 months of realistic data, for the demo server, screenshots and the landing page.
It has its own database and never touches money.db, the Keychain or Plaid."""
import calendar, datetime as dt, json, os, random
from . import store, cats
from .plan import last_business_day

PFC = {'Groceries': 'FOOD_AND_DRINK_GROCERIES', 'Dining': 'FOOD_AND_DRINK_RESTAURANT', 'Coffee': 'FOOD_AND_DRINK_COFFEE',
       'Gas': 'TRANSPORTATION_GAS', 'Tolls': 'TRANSPORTATION_TOLLS', 'Shopping': 'GENERAL_MERCHANDISE_OTHER_GENERAL_MERCHANDISE',
       'Clothes': 'GENERAL_MERCHANDISE_CLOTHING_AND_ACCESSORIES', 'Electronics': 'GENERAL_MERCHANDISE_ELECTRONICS',
       'Home': 'HOME_IMPROVEMENT_HARDWARE', 'Utilities': 'RENT_AND_UTILITIES_GAS_AND_ELECTRICITY', 'Water': 'RENT_AND_UTILITIES_WATER',
       'Internet': 'RENT_AND_UTILITIES_INTERNET_AND_CABLE', 'Mortgage': 'LOAN_PAYMENTS_MORTGAGE_PAYMENT', 'Insurance': 'GENERAL_SERVICES_INSURANCE',
       'Stream': 'ENTERTAINMENT_TV_AND_MOVIES', 'Music': 'ENTERTAINMENT_MUSIC_AND_AUDIO', 'Gym': 'PERSONAL_CARE_GYMS_AND_FITNESS_CENTERS',
       'Pharmacy': 'MEDICAL_PHARMACIES_AND_SUPPLEMENTS', 'Pay': 'INCOME_WAGES', 'Interest': 'INCOME_INTEREST_EARNED',
       'CardPay': 'LOAN_PAYMENTS_CREDIT_CARD_PAYMENT', 'Xfer': 'TRANSFER_OUT_ACCOUNT_TRANSFER', 'XferIn': 'TRANSFER_IN_ACCOUNT_TRANSFER',
       'Invest': 'TRANSFER_OUT_INVESTMENT_AND_RETIREMENT_FUNDS', 'Games': 'ENTERTAINMENT_VIDEO_GAMES', 'Beauty': 'PERSONAL_CARE_HAIR_AND_BEAUTY',
       'Sports': 'GENERAL_MERCHANDISE_SPORTING_GOODS'}
RULES = {'ACME CORP': 'Pay: Alex', 'NORTHWIND HEALTH': 'Pay: Sam', 'TARGET': 'Groceries', 'COSTCO': 'Groceries', 'PEACOCK': 'Subscriptions',
         'PARAMOUNT': 'Subscriptions', 'CITY ELECTRIC': 'Utilities', 'COUNTY WATER': 'Utilities', 'SPECTRUM': 'Utilities'}


def path(empty=False):
    return os.path.join(store.HOME, 'demo-empty.db' if empty else 'demo.db')


def build(empty=False, today=None):
    assert store.DEMO and os.path.basename(store.DB).startswith('demo'), 'the demo only writes its own database'
    for suffix in ('', '-wal', '-shm', '-journal'):
        if os.path.exists(store.DB + suffix):
            os.remove(store.DB + suffix)
    con = store.db()
    if empty:
        con.commit()
        return con
    today = today or dt.date.today()
    rnd = random.Random(42)
    start = (today.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    for _ in range(5):
        start = (start - dt.timedelta(days=1)).replace(day=1)  # 6 full months back
    S = lambda k, v: store.set_setting(con, k, v)
    S('names', ['Alex', 'Sam'])
    S('cushion', 2500)
    S('big_purchase', 500)
    S('efund', 18000)
    S('hysa_match', 'HIGH-YIELD')
    S('saved_match', 'VANGUARD')
    S('onboarded', True)
    S('mode', 'bank')
    S('fun', {'on': True, 'amounts': {'Alex': 150, 'Sam': 150}, 'rules': {'SEPHORA': 'Sam'}})
    S('dreams', [{'id': 'couch', 'name': 'New couch', 'price': 2400, 'added': (today - dt.timedelta(days=60)).isoformat(), 'by': next_month(today, 3)},
                 {'id': 'japan', 'name': 'Japan trip', 'price': 8000, 'added': (today - dt.timedelta(days=40)).isoformat(), 'by': next_month(today, 2)}])
    S('household', {'Alex': {'color': '#0A84FF'}, 'Sam': {'color': '#FF375F'}})
    S('alerts_seeded', True)
    for k, v in RULES.items():
        con.execute('insert into rules values(?,?)', (k, v))
    rules = dict(cats.DEFAULT_RULES, **RULES)
    now = f'{today.isoformat()}T06:30:00'
    items = [('demo-harbor', 'Harbor Bank'), ('demo-summit', 'Summit Card'), ('demo-north', 'Northstar Investments')]
    con.executemany('insert into items values(?,?,?,null)', [(i, n, now) for i, n in items])
    accts = [('chk', 'demo-harbor', 'Everyday Checking', '4412', 'depository', 'checking', 3140.18, None, None, None),
             ('sav', 'demo-harbor', 'High-Yield Savings', '8820', 'depository', 'savings', 21450.62, None, None, None),
             ('ca', 'demo-summit', 'Cash Back Card', '1093', 'credit', 'credit card', 1486.40, 'Alex', (today + dt.timedelta(days=3)).isoformat(), 1240.15),
             ('cs', 'demo-summit', 'Travel Card', '7765', 'credit', 'credit card', 1702.33, 'Sam', (today + dt.timedelta(days=16)).isoformat(), 455.80),
             ('k401', 'demo-north', '401(k)', '2201', 'investment', '401k', 48210.55, 'Alex', None, None),
             ('roth', 'demo-north', 'Roth IRA', '5530', 'investment', 'roth', 22318.07, 'Sam', None, None)]
    for a in accts:
        con.execute("""insert into accounts(account_id, item_id, name, mask, type, subtype, current, available, updated, hidden, owner, due_date, statement)
          values(?,?,?,?,?,?,?,?,?,0,?,?,?)""", (a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[6] if a[4] == 'depository' else None, now, a[7], a[8], a[9]))
    con.executemany('insert into manual(name, kind, balance, updated, apr, payment, grp) values(?,?,?,?,?,?,?)', [
        ('Home value', 'Asset', 410000, today.isoformat(), None, None, 'Home'),
        ('Mortgage', 'Liability', 286400, today.isoformat(), 6.25, 1890, 'Mortgage'),
        ('Car loan', 'Liability', 14200, today.isoformat(), 5.9, 389, 'Loan')])
    con.executemany('insert into pay(name, amount, schedule, anchor) values(?,?,?,?)',
                    [('Alex (Acme Corp)', 2350, 'semimonthly', ''), ('Sam (Northwind Health)', 2150, 'biweekly', 'ANCHOR')])

    tx, n = [], [0]
    mstart = lambda k: dt.date((today.year * 12 + today.month - 1 - k) // 12, (today.month - 1 - k) % 12 + 1, 1)  # 1st of k months ago
    price_up, new_sub, paramount_end = mstart(2), mstart(1), mstart(3)
    anchor = next(f for f in (start + dt.timedelta(days=i) for i in range(200)) if f.weekday() == 4 and f.day <= 3 and f < mstart(1))
    water_day = (today + dt.timedelta(days=2)).day
    ago = lambda n: today - dt.timedelta(days=n)

    def add(d, acct, name, amount, kind, merchant=None, **extra):
        if d > today or d < start:
            return
        n[0] += 1
        row = {'id': f'demo{n[0]:05d}', 'account_id': acct, 'date': d.isoformat(), 'name': name, 'merchant': merchant,
               'amount': round(amount, 2), 'pfc': PFC[kind].split('_')[0], 'pfc_detail': PFC[kind], 'pending': 0}
        row['category'] = cats.categorize(row, rules)
        row.update(extra)
        tx.append(row)
        return row

    card = lambda who: 'ca' if who == 'Alex' else 'cs'
    d = start
    while d <= today:
        y, m, day = d.year, d.month, d.day
        last = calendar.monthrange(y, m)[1]
        # Pay: Alex on the 15th and the last business day; Sam every other Friday (October has three)
        if d in (last_business_day(y, m, 15), last_business_day(y, m, 31)):
            add(d, 'chk', 'ACME CORP DES:PAYROLL ID:XXXXX4471', -2350, 'Pay', 'Acme Corp')
        if (d - anchor).days % 14 == 0:
            add(d, 'chk', 'NORTHWIND HEALTH DES:PAYROLL ID:XXXXX0912', -2150, 'Pay', 'Northwind Health')
        if day == last:
            add(d, 'sav', 'INTEREST PAYMENT', -round(58 + rnd.random() * 9, 2), 'Interest')
        # Bills from checking
        if day == 1:
            add(d, 'chk', 'SUNRISE HOME LOANS DES:MORTGAGE ID:XXXXX2290', 1890, 'Mortgage', 'Sunrise Home Loans')
            add(d, 'cs', 'HULU 877-8244858', 11.99, 'Stream', 'Hulu')
        if day == 2:
            add(d, 'ca', 'NETFLIX.COM', 15.49 if d < price_up else 17.49, 'Stream', 'Netflix')
            add(d, 'chk', 'TRANSFER TO HIGH-YIELD SAVINGS XXXXX8820', 3400, 'Xfer')
            add(d, 'sav', 'TRANSFER FROM EVERYDAY CHECKING XXXXX4412', -3400, 'XferIn')
        if day == 3:
            add(d, 'cs', 'APPLE.COM/BILL', 2.99, 'Stream', 'Apple')
            if d >= new_sub:
                add(d, 'ca', 'PEACOCK PREMIUM', 7.99, 'Stream', 'Peacock')
            if m in (start.month, today.month):
                add(d, 'chk', 'GEICO DES:INSURANCE ID:XXXXX5521', 1020, 'Insurance', 'GEICO')
        if day == 17:
            add(d, 'ca', 'PLANET FITNESS', 24.99, 'Gym', 'Planet Fitness')
        if day == 14:
            add(d, 'ca', 'SPOTIFY USA', 16.99, 'Music', 'Spotify')
        if day == 23:
            add(d, 'cs', 'DISNEY PLUS', 9.99, 'Stream', 'Disney+')
        if day == water_day:
            add(d, 'chk', 'COUNTY WATER DES:WEB PMT', 64.20, 'Water', 'County Water')
        if day == 9 and d < paramount_end:
            add(d, 'cs', 'PARAMOUNT+', 11.99, 'Stream', 'Paramount+')
        if day == 12:
            add(d, 'chk', 'SPECTRUM DES:INTERNET', 69.99, 'Internet', 'Spectrum')
        if day == 16:
            add(d, 'chk', 'VANGUARD BUY DES:ROTH IRA', 600, 'Invest', 'Vanguard')
        if day == 22:
            add(d, 'chk', 'CITY ELECTRIC DES:AUTOPAY', round(118 + 40 * abs(6.5 - m) / 6 + rnd.random() * 20, 2), 'Utilities', 'City Electric')
        if day == 8:  # last month's card bills, paid from checking
            for acct, nm in (('ca', 'CASH BACK CARD'), ('cs', 'TRAVEL CARD')):
                prev = [t['amount'] for t in tx if t['account_id'] == acct and t['amount'] > 0 and t['date'][:7] == prev_month(d)]
                if prev:
                    add(d, 'chk', f'SUMMIT {nm} DES:PAYMENT', sum(prev), 'CardPay')
                    add(d, acct, 'PAYMENT THANK YOU', -sum(prev), 'CardPay')
        # Everyday spending
        w = d.weekday()
        if w == 5:
            add(d, card('Sam'), 'TARGET 00012345', rnd.uniform(70, 150), 'Groceries', 'Target')
        if w == 1 and rnd.random() < .8:
            add(d, card('Alex'), "TRADER JOE'S #552", rnd.uniform(35, 75), 'Groceries', "Trader Joe's")
        if w == 6 and (d - start).days // 7 % 2 == 0:
            add(d, card('Alex'), 'COSTCO WHSE #0418', rnd.uniform(150, 240), 'Groceries', 'Costco')
        if w in (0, 2, 4) and rnd.random() < .75:
            add(d, card(rnd.choice(['Alex', 'Sam'])), 'STARBUCKS STORE 08812', rnd.uniform(5.25, 11.5), 'Coffee', 'Starbucks')
        if w == 3:
            add(d, card('Alex'), 'SHELL OIL 57442', rnd.uniform(34, 52), 'Gas', 'Shell')
        if w == 0 and rnd.random() < .5:
            add(d, card('Sam'), 'WAWA 8123', rnd.uniform(30, 45), 'Gas', 'Wawa')
        if day == 20:
            add(d, card('Sam'), 'SUNPASS AUTO REPLENISH', 25, 'Tolls', 'SunPass')
        if w == 4 and rnd.random() < .7:
            place = rnd.choice([('CHIPOTLE 2210', 'Chipotle', 22, 38), ('BLUE DOOR CAFE', 'Blue Door Cafe', 48, 92), ('PIZZA PALACE', 'Pizza Palace', 28, 44)])
            add(d, card(rnd.choice(['Alex', 'Sam'])), place[0], rnd.uniform(place[2], place[3]), 'Dining', place[1])
        if w == 5 and day > 7 and rnd.random() < .5:
            add(d, card('Sam'), 'SUSHI ZEN', rnd.uniform(55, 95), 'Dining', 'Sushi Zen')
        if w in (1, 3) and rnd.random() < .45:
            add(d, card(rnd.choice(['Alex', 'Sam'])), 'AMAZON MKTPL*2K4LP', rnd.uniform(14, 68), 'Shopping', 'Amazon')
        if day in (11, 25) and rnd.random() < .7:
            add(d, card('Alex'), 'THE HOME DEPOT #6614', rnd.uniform(25, 110), 'Home', 'The Home Depot')
        if day == 18 and rnd.random() < .6:
            add(d, card('Sam'), 'OLD NAVY 3321', rnd.uniform(30, 85), 'Clothes', 'Old Navy')
        if day == 14 and rnd.random() < .5:
            add(d, card('Sam'), 'CVS/PHARMACY #4401', rnd.uniform(12, 40), 'Pharmacy', 'CVS Pharmacy')
        d += dt.timedelta(days=1)
    # A few one-offs: a TV kept out of the plan, a bonus, fun money, a split Costco trip, notes
    add(max(ago(3), today.replace(day=1)), 'cs', 'BEST BUY 00041', 1149.99, 'Electronics', 'Best Buy')
    add(max(ago(1), today.replace(day=1)), 'chk', 'ACME CORP DES:BONUS ID:XXXXX4471', -4000, 'Pay', 'Acme Corp')
    add(mstart(1).replace(day=12), 'ca', 'STEAM GAMES', 19.99, 'Games', 'Steam', fun='Alex')
    add(ago(9), 'ca', 'GOLF GALAXY 118', 54.00, 'Sports', 'Golf Galaxy', fun='Alex')
    add(mstart(1).replace(day=20), 'cs', 'SEPHORA 0391', 38.00, 'Beauty', 'Sephora', fun='Sam')
    add(max(ago(1), today.replace(day=1)), 'cs', 'ETSY INC', 27.50, 'Shopping', 'Etsy', fun='Sam')
    split = add(mstart(1).replace(day=28), 'ca', 'COSTCO WHSE #0418', 246.30, 'Groceries', 'Costco')
    gift = add(mstart(1).replace(day=14), 'cs', 'AMAZON MKTPL*7H2QZ', 64.99, 'Shopping', 'Amazon')
    paint = add(mstart(2).replace(day=25), 'ca', 'THE HOME DEPOT #6614', 132.18, 'Home', 'The Home Depot')
    con.execute("update pay set anchor=? where anchor='ANCHOR'", (anchor.isoformat(),))
    logos = logo_index()
    for t in tx:
        key = (t.get('merchant') or '').upper()
        t['logo'] = logos.get(key)
        t['reviewed'] = None if t['date'] >= (today - dt.timedelta(days=2)).isoformat() else today.isoformat()
    cols = ['id', 'account_id', 'date', 'name', 'merchant', 'amount', 'pfc', 'pfc_detail', 'category', 'pending', 'logo', 'reviewed', 'fun']
    con.executemany(f"insert into txns({','.join(cols)}) values({','.join('?' * len(cols))})", [[t.get(c) for c in cols] for t in tx])
    if split:
        con.executemany('insert into splits values(?,?,?)', [(split['id'], 'Groceries & household', 181.30), (split['id'], 'Shopping', 65.00)])
    for t, who, note in ((gift, 'Sam', "Birthday gift for Alex's mom"), (paint, 'Alex', 'Paint for the guest room'), (split, 'Alex', 'Includes a new lamp')):
        if t:
            con.execute('insert into txn_notes values(?,?,?,?)', (t['id'], who, note, t['date'] + 'T19:12'))
    # Recurring: Paramount+ cancelled (and quiet since); Hulu cancelled but charged again
    con.executemany('insert into recurring_state(key, cancelled_at) values(?,?)',
                    [('PARAMOUNT', (paramount_end - dt.timedelta(days=10)).isoformat()), ('HULU', mstart(1).replace(day=15).isoformat())])
    # The plan
    lines = [('Mortgage', 'needs', 1890, None), ('Utilities', 'needs', 290, None), ('Gas & tolls', 'needs', 180, None),
             ('Groceries & household', 'needs', 1000, None), ('Car insurance', 'needs', 170, None), ('Health', 'needs', 0, None),
             ('Other bills', 'needs', 0, None), ('Shopping', 'wants', 620, None), ('Dining', 'wants', 450, None), ('Subscriptions', 'wants', 100, None),
             ("Alex's fun money", 'wants', 150, None), ("Sam's fun money", 'wants', 150, None),
             ('High-yield savings', 'saved', 3400, 'hysa'), ('Retirement (IRA)', 'saved', 600, 'invest')]
    for i, (name, grp, amt, src) in enumerate(lines):
        con.execute('insert into lines(name, grp, amount, kind, sort, src, owner) values(?,?,?,?,?,?,?)',
                    (name, grp, amt, 'monthly', i, src, name.split("'")[0] if 'fun money' in name else None))
    con.execute("update lines set kind='saveup', target=1020, target_by=?, every=6, start=? where name='Car insurance'",
                (today.replace(day=3).isoformat(), next_month(start, 1)))
    con.execute("update lines set rollover=? where name='Dining'", (int(prev_month(today).replace('-', '')),))
    m = start.strftime('%Y-%m')
    while m <= today.strftime('%Y-%m'):
        for name, grp, amt, src in lines:
            con.execute('insert into line_months(month, line, amount, moved) values(?,?,?,0)', (m, name, 1020 if name == 'Car insurance' and m[5:] == '06' else amt))
        m = next_month_m(m)
    pm = prev_month(today)
    con.execute("update line_months set moved=45 where month=? and line='Dining'", (pm,))
    con.execute("update line_months set moved=-45 where month=? and line='Shopping'", (pm,))
    # Investment contributions this year (for the IRS limits) and a year of net worth
    k = 0
    for mm in range(1, 13):
        for dd in (15, 28):
            d = dt.date(today.year, mm, dd)
            if d <= today:
                k += 1
                con.execute('insert into inv_txns values(?,?,?,?,?,?,?)', (f'inv{k}', 'k401', d.isoformat(), 'CONTRIBUTION EMPLOYEE PRE-TAX', -282, 'cash', 'contribution'))
        d = dt.date(today.year, mm, 16)
        if d <= today:
            k += 1
            con.execute('insert into inv_txns values(?,?,?,?,?,?,?)', (f'inv{k}', 'roth', d.isoformat(), 'CASH CONTRIBUTION CURRENT YEAR', -600, 'cash', 'contribution'))
    net = sum(a[6] for a in accts if a[4] in ('depository', 'investment')) + 410000 - sum(a[6] for a in accts if a[4] == 'credit') - 286400 - 14200
    d = today
    while d >= today - dt.timedelta(days=365):  # a year of daily net worth, walking back from today's real total
        con.execute('insert into snapshots(date, assets, liabilities, net, cash, invest) values(?,?,?,?,?,?)',
                    (d.isoformat(), net + 302000, 302000, round(net, 2), 24000, 68000))
        net -= 38 + rnd.uniform(-150, 140)
        d -= dt.timedelta(days=1)
    con.execute('insert into syncs values(?,?,?)', (now, 1, 'Harbor Bank: 4 new; Summit Card: 9 new; Northstar Investments: 0 new'))
    con.commit()
    return con


def logo_index():
    """Merchant logos already saved by a real sync (public brand logos, no personal data): name -> file."""
    try:
        return json.load(open(os.path.join(store.HOME, 'logos.json')))
    except (OSError, ValueError):
        return {}


def prev_month(d):
    return (d.replace(day=1) - dt.timedelta(days=1)).strftime('%Y-%m')


def next_month_m(m):
    y, mo = int(m[:4]), int(m[5:]) + 1
    return f'{y + (mo > 12)}-{(mo - 1) % 12 + 1:02d}'


def next_month(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    return f'{d.year + y}-{m + 1:02d}'
