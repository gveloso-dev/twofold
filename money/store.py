"""SQLite storage and macOS Keychain secrets. Bank tokens never touch disk outside the Keychain."""
import json, os, sqlite3, subprocess

HOME = os.path.expanduser('~/Library/Application Support/Money')
DB = os.path.join(HOME, 'money.db')
KC = 'money-app'  # Keychain service name
DEMO = False  # demo mode: its own database; never the Keychain, Plaid or Mac notifications


def use(path):
    """Switch to another database (the demo). Call before anything opens a connection."""
    global DB, DEMO
    DB, DEMO = path, True

SCHEMA = """
create table if not exists items(item_id text primary key, institution text, added text, error text);
create table if not exists accounts(account_id text primary key, item_id text, name text, mask text, type text,
  subtype text, current real, available real, limit_ real, updated text, hidden int default 0);
create table if not exists txns(id text primary key, account_id text, date text, name text, merchant text,
  amount real, pfc text, pfc_detail text, category text, pending int, user_category text);
create table if not exists cursors(item_id text primary key, cursor text);
create table if not exists budget(category text primary key, target real);
create table if not exists rules(match text primary key, category text);
create table if not exists bills(id integer primary key, name text, amount real, day int, kind text default 'Bill');
create table if not exists pay(id integer primary key, name text, amount real, schedule text, anchor text);
create table if not exists planned(id integer primary key, date text, item text, amount real);
create table if not exists funds(id integer primary key, item text, amount real, kind text);
create table if not exists wishes(id integer primary key, item text, price real, original real, grp text,
  pay_with text, rank int, note text, bought int default 0);
create table if not exists goals(id integer primary key, name text, target real, saved real, monthly real,
  target_date text, accounts text, color text);
create table if not exists manual(id integer primary key, name text, kind text, balance real, updated text);
create table if not exists snapshots(date text primary key, assets real, liabilities real, net real, cash real);
create table if not exists settings(key text primary key, value text);
create table if not exists syncs(at text, ok int, msg text);
create table if not exists notes(key text primary key, status text, note text, at text);
create table if not exists alerts(key text primary key, at text);
create table if not exists sessions(token text primary key, expires text);
create table if not exists inv_txns(id text primary key, account_id text, date text, name text, amount real, type text, subtype text);
create table if not exists scenarios(id integer primary key, name text, kind text, inputs text, updated text);
create table if not exists lines(name text primary key, grp text, amount real, kind text default 'monthly', target real,
  target_by text, every int, start text, rollover int default 0, sort int, hidden int default 0, owner text, src text);
create table if not exists line_months(month text, line text, amount real, moved real default 0, primary key(month, line));
create table if not exists splits(txn_id text, line text, amount real);
create table if not exists txn_notes(txn_id text, who text, note text, at text);
create table if not exists recurring_state(key text primary key, cancelled_at text, ignored int default 0);
"""
NEW_COLS = (('accounts', 'due_date text'), ('accounts', 'statement real'), ('bills', 'category text'), ('accounts', 'dup_of text'),
            ('accounts', 'owner text'), ('snapshots', 'invest real'), ('txns', 'reviewed text'), ('txns', 'logo text'),
            ('txns', 'fun text'), ('txns', 'manual int'), ('txns', 'big int'), ('txns', 'hidden int'), ('manual', 'apr real'),
            ('manual', 'payment real'), ('manual', 'grp text'))


def db():
    os.makedirs(HOME, mode=0o700, exist_ok=True)
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    have = {(t, r[1]) for t in {t for t, _ in NEW_COLS} for r in con.execute(f'pragma table_info({t})')}
    for table, col in NEW_COLS:  # added later
        if (table, col.split()[0]) in have:
            continue
        try:
            con.execute(f'alter table {table} add column {col}')
            if col == 'reviewed text':  # first run: only the last 7 days start out new
                con.execute("update txns set reviewed=date('now') where date < date('now', '-7 day')")
                con.commit()
        except sqlite3.OperationalError:
            pass
    os.chmod(DB, 0o600)
    return con


def rows(con, sql, *args):
    return [dict(r) for r in con.execute(sql, args)]


def setting(con, key, default=None):
    r = con.execute('select value from settings where key=?', (key,)).fetchone()
    return json.loads(r[0]) if r else default


def set_setting(con, key, value):
    con.execute('insert or replace into settings values(?,?)', (key, json.dumps(value)))


def secret(name):
    if DEMO:
        return None
    r = subprocess.run(['security', 'find-generic-password', '-s', KC, '-a', name, '-w'], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def set_secret(name, value):
    # Sent over stdin (security -i) so the secret never shows up in the process list
    if DEMO:
        raise ValueError('Not in the demo.')
    if not value or not all(c.isalnum() or c in '-_' for c in name + value):
        raise ValueError('That key has unexpected characters. Copy it again from Plaid.')
    subprocess.run(['security', '-i'], input=f'add-generic-password -U -s {KC} -a {name} -w {value}\n',
                   text=True, check=True, capture_output=True)


def del_secret(name):
    if DEMO:
        return
    subprocess.run(['security', 'delete-generic-password', '-s', KC, '-a', name], capture_output=True)
