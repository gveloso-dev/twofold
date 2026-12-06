"""Pull balances and new transactions for every linked bank, plus merchant logos (saved locally) and investment
contributions (for the yearly limits)."""
import datetime, hashlib, json, os, urllib.parse, urllib.request
from . import store, plaid, cats

LOGOS = os.path.join(os.path.dirname(__file__), 'static', 'logos')


def logo_url(t):
    return t.get('logo_url') or next((c.get('logo_url') for c in t.get('counterparties') or [] if c.get('logo_url')), None)


def fetch_logo(url):
    """Download a merchant logo once into static/logos/<sha1>.png, so the page only ever loads images from itself."""
    if not url:
        return None
    u = urllib.parse.urlparse(url)
    if u.scheme != 'https' or not (u.hostname or '').endswith('plaid.com'):
        return None
    name = hashlib.sha1(url.encode()).hexdigest() + '.png'
    path = os.path.join(LOGOS, name)
    if os.path.exists(path):
        return name
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            data = r.read(300_000)
        if not data.startswith(b'\x89PNG'):
            return None
        os.makedirs(LOGOS, exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data)
        return name
    except Exception:
        return None


def now():
    return datetime.datetime.now().isoformat(timespec='seconds')


def rules(con):
    r = dict(cats.DEFAULT_RULES)
    r.update({x['match']: x['category'] for x in store.rows(con, 'select * from rules')})
    return r


def twin(con, item_id, name, mask, type_):
    """The same account already linked through another login (both of you can link a joint account)."""
    r = con.execute("""select a.account_id from accounts a join items i using(item_id) where a.item_id != ? and a.mask is ?
      and a.type = ? and a.name = ? and a.dup_of is null and i.institution = (select institution from items where item_id = ?)""",
                    (item_id, mask, type_, name, item_id)).fetchone()
    return r[0] if r else None


def save_accounts(con, item_id, accounts):
    for a in accounts:
        b, name = a['balances'], a.get('official_name') or a['name']
        new = not con.execute('select 1 from accounts where account_id=?', (a['account_id'],)).fetchone()
        dup = twin(con, item_id, name, a.get('mask'), a['type']) if new else None
        con.execute("""insert into accounts(account_id,item_id,name,mask,type,subtype,current,available,limit_,updated,hidden,dup_of)
          values(?,?,?,?,?,?,?,?,?,?,?,?) on conflict(account_id) do update set name=excluded.name, current=excluded.current,
          available=excluded.available, limit_=excluded.limit_, updated=excluded.updated""",
                    (a['account_id'], item_id, name, a.get('mask'), a['type'], a.get('subtype'), b.get('current'),
                     b.get('available'), b.get('limit'), now(), int(bool(dup)), dup))


def save_txn(con, t, rl):
    pfc = t.get('personal_finance_category') or {}
    row = {'id': t['transaction_id'], 'account_id': t['account_id'], 'date': t['date'], 'name': t['name'],
           'merchant': t.get('merchant_name'), 'amount': t['amount'], 'pfc': pfc.get('primary'),
           'pfc_detail': pfc.get('detailed'), 'pending': int(t['pending']), 'logo': fetch_logo(logo_url(t))}
    row['category'] = cats.categorize(row, rl)
    con.execute("""insert into txns(id,account_id,date,name,merchant,amount,pfc,pfc_detail,category,pending,logo)
      values(:id,:account_id,:date,:name,:merchant,:amount,:pfc,:pfc_detail,:category,:pending,:logo)
      on conflict(id) do update set date=excluded.date, name=excluded.name, merchant=excluded.merchant,
      amount=excluded.amount, pfc=excluded.pfc, pfc_detail=excluded.pfc_detail, category=excluded.category,
      pending=excluded.pending, logo=coalesce(excluded.logo, txns.logo)""", row)


def sync_item(con, item_id, token, rl):
    cur = (con.execute('select cursor from cursors where item_id=?', (item_id,)).fetchone() or [None])[0]
    n = 0
    while True:
        body = {'access_token': token, 'count': 500}
        if cur:
            body['cursor'] = cur
        r = plaid.call('/transactions/sync', body)
        save_accounts(con, item_id, r['accounts'])
        for t in r['added'] + r['modified']:
            save_txn(con, t, rl)
            n += 1
        for t in r['removed']:
            con.execute('delete from txns where id=?', (t['transaction_id'],))
        cur = r['next_cursor']
        if not r['has_more']:
            break
    con.execute('insert or replace into cursors values(?,?)', (item_id, cur))
    # Card due dates and loan details when the bank offers them; ignore if not supported
    try:
        r = plaid.call('/liabilities/get', {'access_token': token})
        save_accounts(con, item_id, r['accounts'])
        for c in r['liabilities'].get('credit') or []:  # card statement and due date, for the forecast
            con.execute('update accounts set due_date=?, statement=? where account_id=?',
                        (c.get('next_payment_due_date'), c.get('last_statement_balance'), c['account_id']))
    except plaid.PlaidError:
        pass
    # Investment contributions (for the yearly limits); only investment banks answer
    try:
        start, off = (datetime.date.today() - datetime.timedelta(days=730)).isoformat(), 0
        while True:
            r = plaid.call('/investments/transactions/get', {'access_token': token, 'start_date': start,
                                                             'end_date': datetime.date.today().isoformat(), 'options': {'count': 500, 'offset': off}})
            for t in r['investment_transactions']:
                con.execute('insert or replace into inv_txns values(?,?,?,?,?,?,?)', (t['investment_transaction_id'], t['account_id'], t['date'],
                            t['name'], t['amount'], t['type'], t['subtype']))
            off += len(r['investment_transactions'])
            if not r['investment_transactions'] or off >= r['total_investment_transactions']:
                break
    except plaid.PlaidError:
        pass
    return n


def backfill_logos():
    """Once: logos for transactions synced before logos were saved. Reads the history again but only writes the logo."""
    con, n = store.db(), 0
    for it in store.rows(con, 'select * from items'):
        token, cur = store.secret('item_' + it['item_id']), None
        try:
            while True:
                r = plaid.call('/transactions/sync', dict({'access_token': token, 'count': 500}, **({'cursor': cur} if cur else {})))
                for t in r['added'] + r['modified']:
                    name = fetch_logo(logo_url(t))
                    if name:
                        n += con.execute('update txns set logo=? where id=? and logo is null', (name, t['transaction_id'])).rowcount
                cur = r['next_cursor']
                if not r['has_more']:
                    break
        except plaid.PlaidError as e:
            print(it['institution'], e.code)
        con.commit()
    logo_index(con)
    return n


def logo_index(con):
    """Brand name -> saved logo file, kept next to the database (not served), so the demo can show the same public logos."""
    rows = con.execute("select upper(merchant), logo from txns where logo is not null and merchant is not null and merchant != '' group by upper(merchant)").fetchall()
    with open(os.path.join(store.HOME, 'logos.json'), 'w') as f:
        json.dump({m: l for m, l in rows}, f)


def run():
    con = store.db()
    rl = rules(con)
    msgs, ok = [], True
    for it in store.rows(con, 'select * from items'):
        token = store.secret('item_' + it['item_id'])
        try:
            n = sync_item(con, it['item_id'], token, rl)
            con.execute('update items set error=null where item_id=?', (it['item_id'],))
            msgs.append(f"{it['institution']}: {n} new or changed")
        except plaid.PlaidError as e:
            ok = False
            con.execute('update items set error=? where item_id=?', (e.code, it['item_id']))
            msgs.append(f"{it['institution']}: {e.code}")
        con.commit()
    con.execute('insert into syncs values(?,?,?)', (now(), int(ok), '; '.join(msgs) or 'No banks linked yet'))
    snapshot(con)
    con.commit()
    try:
        from . import notify
        notify.after_sync(con)
    except Exception as e:  # a notification problem must never break syncing
        print('notify failed:', e)
    logo_index(con)
    return ok, msgs


def snapshot(con):
    """One row per day of totals, so net worth can be charted over time."""
    a = store.rows(con, 'select type, current from accounts where hidden=0')  # twins of a joint account are hidden
    m = store.rows(con, 'select kind, balance from manual')
    cash = sum(x['current'] or 0 for x in a if x['type'] == 'depository')
    assets = cash + sum(x['current'] or 0 for x in a if x['type'] == 'investment') + \
        sum(x['balance'] or 0 for x in m if x['kind'] == 'Asset')
    debts = sum(x['current'] or 0 for x in a if x['type'] in ('credit', 'loan')) + \
        sum(x['balance'] or 0 for x in m if x['kind'] == 'Liability')
    invest = sum(x['current'] or 0 for x in a if x['type'] == 'investment')
    con.execute('insert or replace into snapshots(date,assets,liabilities,net,cash,invest) values(?,?,?,?,?,?)',
                (datetime.date.today().isoformat(), assets, debts, assets - debts, cash, invest))


def recategorize(con):
    rl = rules(con)
    for t in store.rows(con, 'select * from txns'):
        con.execute('update txns set category=? where id=?', (cats.categorize(t, rl), t['id']))
    con.commit()
