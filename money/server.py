"""Web server. Binds to 127.0.0.1 only. Your phone reaches it through `tailscale serve` (HTTPS, your devices only),
and every request that doesn't come straight from this Mac needs the passcode."""
import contextlib, csv, datetime as dt, io, json, os, shutil, subprocess, threading
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, quote, unquote
from . import store, plan, plaid, sync, auth, budget, state, reports

PORT = 8765
STATIC = os.path.join(os.path.dirname(__file__), 'static')
LOCAL_HOSTS = {f'127.0.0.1:{PORT}', f'localhost:{PORT}'}
CSP = ("default-src 'self'; script-src 'self' https://cdn.plaid.com https://*.plaid.com; "
       "frame-src https://cdn.plaid.com https://*.plaid.com; connect-src 'self' https://*.plaid.com; "
       "img-src 'self' data: https://*.plaid.com; style-src 'self' 'unsafe-inline'; base-uri 'none'; "
       "form-action 'self'; frame-ancestors 'none'; object-src 'none'")
TABLES = {  # what the page may edit: column -> type ('text', 'name' = required text, 'money', 'money?', 'day', 'date', 'int', or choices)
    'budget': {'category': 'name', 'target': 'money'},
    'bills': {'name': 'name', 'amount': 'money', 'day': 'day', 'kind': 'text', 'category': 'text'},
    'pay': {'name': 'name', 'amount': 'money', 'schedule': ('semimonthly', 'biweekly', 'monthly'), 'anchor': 'text'},
    'planned': {'date': 'date', 'item': 'name', 'amount': 'signed'},
    'funds': {'item': 'name', 'amount': 'money', 'kind': ('Cash', 'Store credit')},
    'rules': {'match': 'match', 'category': 'name'},
    'wishes': {'item': 'name', 'price': 'money', 'original': 'money?', 'grp': 'text', 'pay_with': ('Cash', 'Store credit'),
               'rank': 'int', 'note': 'text', 'bought': 'int'},
}
LABEL = {'name': 'a name', 'money': 'an amount', 'signed': 'an amount', 'day': 'a day of the month (1-31)', 'date': 'a date',
         'int': 'a whole number', 'match': 'at least 3 letters'}
COLS = {'match': 'Name contains', 'target': 'Monthly limit', 'grp': 'List', 'pay_with': 'Pay with', 'anchor': 'Last paydate or day',
        'schedule': 'How often', 'original': 'Was', 'rank': 'Order', 'item': 'What', 'day': 'Day of month'}
CHOICE = {'semimonthly': 'Twice a month', 'biweekly': 'Every 2 weeks', 'monthly': 'Monthly'}


def clean(table, rows):
    """Check every row before saving, so one bad entry can never break the app. Raises ValueError with a plain message."""
    out = []
    for n, r in enumerate(rows, 1):
        row = {}
        for col, kind in TABLES[table].items():
            v = r.get(col)
            v = v.strip()[:120] if isinstance(v, str) else v
            try:
                if not isinstance(v, (str, int, float, type(None))) or isinstance(v, bool):
                    raise ValueError
                if isinstance(kind, tuple):
                    if v not in kind:
                        raise ValueError
                elif kind == 'signed':
                    v = round(float(v), 2)
                    if not -1e9 < v < 1e9:
                        raise ValueError
                elif kind == 'match':
                    v = ' '.join(str(v or '').split())
                    if len(v) < 3:
                        raise ValueError
                elif kind in ('money', 'money?'):
                    v = None if v in (None, '') and kind == 'money?' else round(float(v), 2)
                    if v is not None and not (0 <= v < 1e9):
                        raise ValueError
                elif kind in ('day', 'int'):
                    v = int(float(v or 0))
                    if kind == 'day' and not 1 <= v <= 31:
                        raise ValueError
                elif kind == 'date':
                    v = dt.date.fromisoformat(v).isoformat()
                elif kind == 'name':
                    if not v:
                        raise ValueError
                else:
                    v = v or ''
            except (ValueError, TypeError, AttributeError):
                what = 'one of: ' + ', '.join(CHOICE.get(k, k) for k in kind) if isinstance(kind, tuple) else LABEL.get(kind, 'a value')
                raise ValueError(f'Row {n}: "{COLS.get(col, col.capitalize())}" needs {what}.')
            row[col] = v
        if table == 'pay':
            try:
                if row['schedule'] == 'biweekly':
                    row['anchor'] = dt.date.fromisoformat(row['anchor']).isoformat()
                elif row['schedule'] == 'monthly':
                    row['anchor'] = str(int(row['anchor']))
                    if not 1 <= int(row['anchor']) <= 31:
                        raise ValueError
                else:
                    row['anchor'] = ''
            except (ValueError, TypeError):
                raise ValueError(f'Row {n}: every 2 weeks needs the date of a recent paycheck; monthly needs the day (1-31).')
        out.append(row)
    return out
SETTINGS = {'plan_until', 'cushion', 'everyday_month', 'notify', 'big_purchase', 'names', 'partner_phone', 'setup_hidden', 'buckets', 'efund',
            'bonuses', 'dreams', 'fun', 'household', 'alerts', 'money_dates', 'onboarded', 'mode', 'income', 'ceiling', 'schedules'}
WHO = 'tf_who'
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml',
         '.png': 'image/png', '.woff2': 'font/woff2', '.webmanifest': 'application/manifest+json'}
PUBLIC = {'/', '/sw.js', '/manifest.webmanifest'}  # no data in these; the app shell asks for the passcode
SLOW = {'/api/sync', '/api/exchange', '/api/link-token', '/api/unlink', '/api/login', '/api/passcode', '/api/remote'}
lock, sync_lock = threading.Lock(), threading.Lock()


def remote_host(con):
    return store.setting(con, 'remote_host')


class H(BaseHTTPRequestHandler):
    server_version, sys_version = 'Twofold', ''

    def log_message(self, *a):  # keep request logs quiet (no data in logs)
        pass

    def send(self, code, body, ctype='application/json', headers=()):
        if not isinstance(body, bytes):
            body = json.dumps(body, default=str).encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Content-Security-Policy', CSP)
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
        self.send_header('Cache-Control', 'no-store')
        if not self.is_local():
            self.send_header('Strict-Transport-Security', 'max-age=31536000')
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    # ---- who is asking ----
    def is_local(self):
        """Straight from this Mac: a localhost Host and no proxy headers (tailscale serve adds them)."""
        fwd = any(self.headers.get(h) for h in ('X-Forwarded-For', 'X-Forwarded-Host', 'Tailscale-User-Login'))
        return self.headers.get('Host') in LOCAL_HOSTS and not fwd

    def host_ok(self, con):
        h = self.headers.get('Host')
        return h in LOCAL_HOSTS or (remote_host(con) and h == remote_host(con))  # blocks DNS rebinding

    def ip(self):
        return (self.headers.get('X-Forwarded-For') or self.client_address[0]).split(',')[-1].strip()  # the proxy adds the real one last

    def token(self):
        c = SimpleCookie(self.headers.get('Cookie') or '')
        return c[auth.COOKIE].value if auth.COOKIE in c else None

    def authed(self, con):
        return store.DEMO or self.is_local() or auth.valid(con, self.token())

    def viewer(self, con):
        c = SimpleCookie(self.headers.get('Cookie') or '')
        who = unquote(c[WHO].value) if WHO in c else None
        return who if who in (store.setting(con, 'names', []) or []) else None

    def preview(self):
        q = parse_qs(self.path.partition('?')[2])
        try:
            return dt.date.fromisoformat((q.get('date') or [''])[0][:10])
        except ValueError:
            return None

    # ---- GET ----
    def do_GET(self):
        path = self.path.split('?')[0]
        with lock:
            con = store.db()
            if not self.host_ok(con):
                return self.send(403, {'error': 'bad host'})
            if path.startswith('/api/') and not self.authed(con):
                return self.send(401, {'error': 'locked', 'passcode': auth.has_passcode()})
            if path in ('/api/state', '/api/reports', '/api/networth', '/api/recurring', '/api/suggest'):
                S = state.build(con, self.preview(), self.viewer(con))
                if path == '/api/reports':
                    return self.send(200, reports.reports(S, (parse_qs(self.path.partition('?')[2]).get('month') or [''])[0]))
                if path == '/api/networth':
                    return self.send(200, reports.networth(con, S))
                if path == '/api/recurring':
                    return self.send(200, S['recurring'])
                if path == '/api/suggest':
                    return self.send(200, budget.suggest({'months': S['months'], 'lines': S['lines']}, dt.date.fromisoformat(S['today'])))
                S['networth'] = reports.networth(con, S)
                return self.send(200, S)
            if path == '/api/whoami':
                return self.send(200, {'local': self.is_local(), 'remote_host': remote_host(con)})
            if path == '/api/export.csv':
                return self.export(con, self.viewer(con))
        name = {'/': 'index.html', '/sw.js': 'sw.js', '/manifest.webmanifest': 'manifest.webmanifest'}.get(path)
        name = name or (path[len('/static/'):] if path.startswith('/static/') else None)
        f = os.path.realpath(os.path.join(STATIC, name or '-'))
        if not name or not f.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(f):
            return self.send(404, {'error': 'not found'})
        with open(f, 'rb') as fh:
            extra = [('Service-Worker-Allowed', '/')] if name == 'sw.js' else []
            self.send(200, fh.read(), TYPES.get(os.path.splitext(f)[1], 'application/octet-stream'), extra)

    def export(self, con, viewer):
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(['Date', 'Name', 'Merchant', 'Account', 'Category', 'Amount', 'Pending', 'Counted in Twofold as'])
        safe = lambda s: "'" + s if s and s[0] in '=+-@\t\r' else s  # no spreadsheet formulas
        counted = {t['id']: t['cat'] for t in plan.txns(con, '0000')}
        for t in store.rows(con, """select t.*, coalesce(t.user_category, t.category) as cat, a.name as acct_name, a.mask
          from txns t join accounts a using(account_id) order by t.date desc, t.id"""):
            if t['fun'] and t['fun'] != viewer:  # the other person's fun money stays private
                t['name'] = t['merchant'] = 'Fun money'
            w.writerow([t['date'], safe(t['name'] or ''), safe(t['merchant'] or ''), safe(f"{t['acct_name']} {t['mask'] or ''}"),
                        safe(t['cat']), -t['amount'], t['pending'], safe(counted.get(t['id'], 'Not counted (account hidden)'))])
        self.send(200, out.getvalue().encode(), 'text/csv; charset=utf-8',
                  [('Content-Disposition', f'attachment; filename="twofold-{dt.date.today()}.csv"')])

    # ---- POST ----
    def do_POST(self):
        # Bank calls and passcode hashing are slow: they run outside the main lock so the app stays responsive
        with (contextlib.nullcontext() if self.path in SLOW else lock):
            con = store.db()
            origins = {f'http://{h}' for h in LOCAL_HOSTS} | ({f'https://{remote_host(con)}'} if remote_host(con) else set())
            # Another website can't send this custom header without a CORS preflight, which we never allow
            if not self.host_ok(con) or self.headers.get('X-Money') != '1' or self.headers.get('Origin') not in (None, *origins):
                return self.send(403, {'error': 'forbidden'})
            n = int(self.headers.get('Content-Length') or 0)
            if n > 1_000_000:
                return self.send(413, {'error': 'too big'})
            try:
                body = json.loads(self.rfile.read(n) or b'{}')
                if self.path == '/api/login':
                    return self.login(con, body)
                if not self.authed(con):
                    return self.send(401, {'error': 'locked', 'passcode': auth.has_passcode()})
                if self.path == '/api/who':  # who's using this device (note authors, fun money, "Mine")
                    who = str(body.get('who') or '')
                    if who not in (store.setting(con, 'names', []) or []):
                        raise ValueError('Pick one of your names.')
                    cookie = f'{WHO}={quote(who)}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict' + ('' if self.is_local() or store.DEMO else '; Secure')
                    return self.send(200, {'ok': True}, headers=[('Set-Cookie', cookie)])
                if self.path == '/api/logout':
                    auth.logout(con, self.token())
                    return self.send(200, {'ok': True}, headers=[('Set-Cookie', f'{auth.COOKIE}=; Path=/; Max-Age=0')])
                self.send(200, self.route(self.path, body, con))
            except plaid.PlaidError as e:
                self.send(400, {'error': str(e), 'code': e.code})
            except (ValueError, KeyError, PermissionError, RuntimeError) as e:
                self.send(400, {'error': str(e) if not isinstance(e, KeyError) else 'Something is missing. Try again.'})
            except Exception as e:
                print('error:', type(e).__name__, e)
                self.send(500, {'error': 'Something went wrong. Try again.'})

    def login(self, con, b):
        if not auth.has_passcode():
            return self.send(403, {'error': 'Set a passcode on your Mac first (Settings → Security).'})
        try:
            token = auth.login(con, self.ip(), str(b.get('passcode') or ''))
        except PermissionError as e:
            return self.send(401, {'error': str(e)})
        cookie = f'{auth.COOKIE}={token}; Path=/; Max-Age={auth.DAYS * 86400}; HttpOnly; SameSite=Strict' + \
            ('' if self.is_local() else '; Secure')
        self.send(200, {'ok': True}, headers=[('Set-Cookie', cookie)])

    def unlink(self, con, b):
        tok = store.secret('item_' + b['item_id'])
        if tok:
            try:
                plaid.call('/item/remove', {'access_token': tok})
            except plaid.PlaidError:
                pass
        store.del_secret('item_' + b['item_id'])
        ids = [a['account_id'] for a in store.rows(con, 'select account_id from accounts where item_id=?', b['item_id'])]
        con.executemany('delete from txns where account_id=?', [(i,) for i in ids])
        con.executemany('update accounts set hidden=0, dup_of=null where dup_of=?', [(i,) for i in ids])  # its twins count again
        for t in ('accounts', 'items', 'cursors'):
            con.execute(f'delete from {t} where item_id=?', (b['item_id'],))
        con.commit()
        return {'ok': True}

    def local_only(self):
        if not self.is_local():
            raise PermissionError('You can only do this on the Mac that runs Twofold.')

    def route(self, path, b, con):
        ok = {'ok': True}
        if store.DEMO and path in ('/api/link-token', '/api/exchange', '/api/sync', '/api/unlink', '/api/plaid-keys', '/api/passcode', '/api/remote', '/api/notify-test'):
            raise PermissionError('That is off in the demo.')
        if path == '/api/link-token':
            tok = store.secret('item_' + b['item_id']) if b.get('item_id') else None
            return {'link_token': plaid.link_token(tok)}
        if path == '/api/exchange':
            r = plaid.exchange(b['public_token'])
            store.set_secret('item_' + r['item_id'], r['access_token'])
            con.execute('insert or replace into items values(?,?,?,null)',
                        (r['item_id'], str(b.get('institution') or 'Bank')[:60], sync.now()))
            con.commit()
            with sync_lock:
                sync.run()
            return ok
        if path == '/api/sync':
            with sync_lock:
                good, msgs = sync.run()
            return {'ok': good, 'msgs': msgs}
        if path == '/api/unlink':
            with sync_lock:
                return self.unlink(con, b)
        if path == '/api/txn':  # change the line, mark fun money, big one-off, or hide
            if 'category' in b:
                con.execute('update txns set user_category=? where id=?', (b.get('category') or None, b['id']))
            if 'fun' in b:
                who = b['fun'] or None
                if who and who != self.viewer(con):
                    raise PermissionError('Only the person who spent it can mark it as their fun money.')
                con.execute('update txns set fun=? where id=? and (fun is null or fun=?)', (who, b['id'], self.viewer(con)))
                if who and b.get('always'):
                    fun = store.setting(con, 'fun') or {}
                    match = ' '.join(str(b['always']).upper().split())[:60]
                    if len(match) >= 3:
                        fun.setdefault('rules', {})[match] = who
                        store.set_setting(con, 'fun', fun)
            for k in ('big', 'hidden'):
                if k in b:
                    con.execute(f'update txns set {k}=? where id=?', (None if b[k] is None else int(b[k]), b['id']))
        elif path == '/api/rule':  # "always use this category for <merchant>"
            match = ' '.join(str(b['match']).upper().split())[:60]
            if len(match) < 3:
                raise ValueError('Use at least 3 letters of the name.')
            con.execute('insert or replace into rules values(?,?)', (match, b['category']))
            con.execute("update txns set user_category=null where upper(name || ' ' || coalesce(merchant, '')) like ?",
                        (f'%{match}%',))
            sync.recategorize(con)
        elif path == '/api/account':
            if 'owner' in b:  # whose account: one of your names, or blank for joint
                owner = str(b['owner'] or '').strip()[:40]
                if owner and owner not in store.setting(con, 'names', []):
                    raise ValueError('Pick one of your names, or Joint.')
                con.execute('update accounts set owner=? where account_id=?', (owner or None, b['account_id']))
            else:
                con.execute('update accounts set hidden=? where account_id=?', (int(b['hidden']), b['account_id']))
        elif path == '/api/settings':
            if isinstance(b.get('fun'), dict):  # each person sees only their own fun rules: keep the other person's
                me, old = self.viewer(con), (store.setting(con, 'fun') or {}).get('rules') or {}
                b['fun']['rules'] = dict({m: w for m, w in old.items() if w != me}, **{m: w for m, w in (b['fun'].get('rules') or {}).items() if w == me})
            for k, v in b.items():
                if k in SETTINGS:
                    store.set_setting(con, k, v)
            if 'household' in b:  # renamed people: names follow
                store.set_setting(con, 'names', [p['name'] for p in b['household'].get('people', [])][:2] or store.setting(con, 'names', []))
            if 'fun' in b or 'household' in b:
                budget.fun_lines(con)
        elif path == '/api/limits':
            rows = [r for r in clean('budget', b['rows']) if r['target'] > 0]
            con.execute('delete from budget')
            con.executemany('insert or replace into budget values(?,?)', [(r['category'], float(r['target'])) for r in rows])
            if b.get('agreed'):
                store.set_setting(con, 'limits_agreed', dt.date.today().isoformat())
            con.commit()
            from . import notify
            notify.check_limits(con)
        elif path == '/api/plaid-keys':
            self.local_only()
            store.set_secret('plaid_client_id', str(b['client_id']).strip())
            store.set_secret('plaid_secret', str(b['secret']).strip())
        elif path == '/api/passcode':
            if auth.has_passcode() and not self.is_local():
                auth.verify(self.ip(), str(b.get('current') or ''))  # same tries limit as signing in
            auth.set_passcode(str(b['passcode']))
            auth.logout(con)  # sign out every phone
        elif path == '/api/signout-all':
            auth.logout(con)
        elif path == '/api/remote':
            self.local_only()
            return {'ok': True, 'host': enable_remote(con)}
        elif path == '/api/notify-test':
            from . import notify
            con.execute('delete from alerts where key=?', ('test',))
            notify.send(con, 'test', 'Twofold', 'Notifications are on. You will hear from us on Sundays and about low balances.')
        elif path in ROUTES:
            r = ROUTES[path](con, b, self)
            con.commit()
            return r or ok
        elif path == '/api/review':  # "looks right": mark charges as checked (undo clears the mark)
            ids = [str(i) for i in b['ids']][:500]
            con.executemany('update txns set reviewed=? where id=?', [(None if b.get('undo') else dt.date.today().isoformat(), i) for i in ids])
        elif path.startswith('/api/table/'):
            t = path.rsplit('/', 1)[1]
            if t not in TABLES:
                raise ValueError('unknown table')
            rows, cols = clean(t, b['rows']), list(TABLES[t])
            con.execute(f'delete from {t}')
            con.executemany(f"insert into {t}({','.join(cols)}) values({','.join('?' * len(cols))})",
                            [[r[c] for c in cols] for r in rows])
            if t == 'rules':
                con.commit()
                sync.recategorize(con)
        else:
            raise ValueError('unknown path')
        con.commit()
        return ok


# ---------- v5 routes: the plan, transactions, recurring, household ----------
def money_in(v, what='an amount'):
    try:
        v = round(float(v), 2)
    except (TypeError, ValueError):
        raise ValueError(f'Enter {what}.')
    if not -1e8 < v < 1e8:
        raise ValueError(f'Enter {what}.')
    return v


def line_names(con):
    return {r['name'] for r in store.rows(con, 'select name from lines')}


def r_plan(con, b, h):
    """Change lines. Plan numbers apply from next month (this month is locked), unless it's the first setup."""
    this = dt.date.today().strftime('%Y-%m')
    if b.get('lines') is not None:  # many at once: suggest-a-plan "Use these", or onboarding
        rows = b['lines']
        if b.get('new'):  # first setup: the whole set of lines
            con.execute('delete from lines')
            con.execute('delete from line_months where month=?', (this,))
            for i, r in enumerate(rows):
                con.execute('insert into lines(name, grp, amount, kind, sort, src) values(?,?,?,?,?,?)',
                            (str(r['name'])[:40], r['grp'] if r['grp'] in ('needs', 'wants', 'saved') else 'wants', max(0, money_in(r['amount'])),
                             'monthly', i, r.get('src')))
        else:
            budget.lock(con, budget.lines(con), this)
            for r in rows:
                con.execute("update lines set amount=? where name=? and kind='monthly'", (max(0, money_in(r['amount'])), r['name']))
        if b.get('now'):
            con.executemany('insert or replace into line_months(month, line, amount, moved) values(?,?,?,0)',
                            [(this, r['name'], max(0, money_in(r['amount']))) for r in rows])
        budget.lock(con, budget.lines(con), this)
        return
    name = b['line']
    if name not in line_names(con):
        raise ValueError('That line is gone. Reload.')
    budget.lock(con, budget.lines(con), this)  # this month keeps its number
    if 'amount' in b:
        con.execute('update lines set amount=? where name=?', (max(0, money_in(b['amount'])), name))
        if b.get('now'):  # "put it in savings": this month too
            con.execute('update line_months set amount=? where month=? and line=?', (max(0, money_in(b['amount'])), this, name))
    if 'rollover' in b:
        con.execute('update lines set rollover=? where name=?', (int(this.replace('-', '')) if b['rollover'] else 0, name))
    if b.get('kind') == 'saveup':
        by = dt.date.fromisoformat(str(b['target_by'])).isoformat()
        target = money_in(b['target'], 'a target')
        if target <= 0 or by[:7] < this:
            raise ValueError('Pick a target above $0 and a date from this month on.')
        old = con.execute('select kind, start from lines where name=?', (name,)).fetchone()
        start = old['start'] if old['kind'] == 'saveup' and old['start'] else budget.next_m(this)
        con.execute("update lines set kind='saveup', target=?, target_by=?, every=?, start=? where name=?",
                    (target, by, int(b.get('every') or 0), start, name))
    elif b.get('kind') == 'monthly':
        con.execute("update lines set kind='monthly' where name=?", (name,))


def r_move(con, b, h):
    """Move money between lines for one month (YNAB's cover overspending): this month only; the total stays the same."""
    m = str(b.get('month') or dt.date.today().strftime('%Y-%m'))[:7]
    src, dst, amt = b['from'], b['to'], money_in(b['amount'])
    names = line_names(con)
    if src not in names or dst not in names or src == dst or amt <= 0:
        raise ValueError('Pick two different lines and an amount.')
    budget.lock(con, budget.lines(con), dt.date.today().strftime('%Y-%m'))
    for line, d in ((src, -amt), (dst, amt)):
        con.execute("""insert into line_months(month, line, amount, moved) values(?, ?, (select amount from lines where name=?), ?)
          on conflict(month, line) do update set moved=coalesce(moved, 0) + ?""", (m, line, line, d, d))


def r_split(con, b, h):
    parts = [p for p in b.get('parts') or [] if p.get('line')]
    t = con.execute('select amount from txns where id=?', (b['id'],)).fetchone()
    if not t:
        raise ValueError('That charge is gone.')
    con.execute('delete from splits where txn_id=?', (b['id'],))
    if not parts:
        return
    names = line_names(con)
    vals = [(b['id'], p['line'], money_in(p['amount'])) for p in parts]
    if len(vals) < 2 or any(l not in names for _, l, _ in vals) or abs(sum(v for _, _, v in vals) - t['amount']) > .009:
        raise ValueError(f"The parts need to add up to ${t['amount']:,.2f}.")
    con.executemany('insert into splits values(?,?,?)', vals)


def r_note(con, b, h):
    note = ' '.join(str(b.get('note') or '').split())[:280]
    who = h.viewer(con) or 'Us'
    con.execute('delete from txn_notes where txn_id=? and who=?', (b['id'], who))
    if note:
        con.execute('insert into txn_notes values(?,?,?,?)', (b['id'], who, note, dt.datetime.now().isoformat(timespec='minutes')))


def r_manual(con, b, h):
    """Add (or delete) a transaction by hand: the free tier's way in, and cash anywhere."""
    if b.get('delete'):
        con.execute('delete from txns where id=? and manual=1', (b['id'],))
        return
    names = store.setting(con, 'names', []) or []
    who = b.get('who') if b.get('who') in names else None
    aid = 'manual-' + (who or 'joint').lower()
    con.execute("""insert or ignore into accounts(account_id, item_id, name, type, subtype, current, owner, hidden)
      values(?, 'manual', ?, 'depository', 'cash', 0, ?, 0)""", (aid, f"{who + chr(39) + 's' if who else 'Joint'} cash & manual", who))
    amt = money_in(b['amount'])
    if amt == 0:
        raise ValueError('Enter an amount.')
    merchant = ' '.join(str(b.get('merchant') or '').split())[:60]
    if not merchant:
        raise ValueError('Add who it was paid to.')
    date = dt.date.fromisoformat(str(b.get('date') or dt.date.today().isoformat())).isoformat()
    income = bool(b.get('income'))
    cat = ('Pay: ' + who if who else 'Income') if income else budget.LINE_CAT.get(b.get('line'), 'Shopping')
    tid = 'manual-' + os.urandom(6).hex()
    con.execute("""insert into txns(id, account_id, date, name, merchant, amount, category, pending, user_category, manual, reviewed)
      values(?,?,?,?,?,?,?,0,?,1,?)""", (tid, aid, date, merchant, merchant, -abs(amt) if income else amt, cat, cat, dt.date.today().isoformat()))
    return {'ok': True, 'id': tid}


def r_recurring(con, b, h):
    con.execute('insert into recurring_state(key, ignored) values(?, ?) on conflict(key) do update set ignored=excluded.ignored',
                (str(b['key'])[:60], int(bool(b.get('ignored')))))


def r_cancelled(con, b, h):
    at = dt.date.today().isoformat() if b.get('cancelled', True) else None
    con.execute('insert into recurring_state(key, cancelled_at) values(?, ?) on conflict(key) do update set cancelled_at=excluded.cancelled_at',
                (str(b['key'])[:60], at))


def r_extra(con, b, h):
    m = str(b['month'])[:7]
    ex = store.setting(con, 'extra', {}) or {}
    if b.get('to') is None:  # "Change": pick again
        ex.pop(m, None)
        return store.set_setting(con, 'extra', ex)
    if b.get('to') not in ('efund', 'goal', 'next'):
        raise ValueError('Pick where it goes.')
    ex[m] = {'to': b['to'], 'goal': b.get('goal'), 'amount': b.get('amount'), 'at': dt.date.today().isoformat()}
    store.set_setting(con, 'extra', ex)


def r_networth(con, b, h):
    """Manual accounts (home value, a mortgage, a loan) and the APR + payment of any debt, for the payoff planner."""
    if 'terms' in b:
        t = b['terms']
        terms = store.setting(con, 'debt_terms', {}) or {}
        if str(t['id']).startswith('m'):
            con.execute('update manual set apr=?, payment=? where id=?', (money_in(t['apr'], 'an APR'), money_in(t['payment'], 'a payment'), int(t['id'][1:])))
        else:
            terms[t['id']] = {'apr': money_in(t['apr'], 'an APR'), 'payment': money_in(t['payment'], 'a payment')}
            store.set_setting(con, 'debt_terms', terms)
        return
    m = b['manual']
    if m.get('delete'):
        con.execute('delete from manual where id=?', (int(str(m['id']).lstrip('m')),))
        return
    grp = m.get('grp') if m.get('grp') in ('Home', 'Cash', 'Investments', 'Loan', 'Mortgage') else 'Home'
    kind = 'Liability' if grp in ('Loan', 'Mortgage') else 'Asset'
    vals = (str(m['name'])[:40] or grp, kind, abs(money_in(m['balance'], 'a balance')), dt.date.today().isoformat(),
            money_in(m['apr'], 'an APR') if m.get('apr') not in (None, '') else None,
            money_in(m['payment'], 'a payment') if m.get('payment') not in (None, '') else None, grp)
    if m.get('id'):
        con.execute('update manual set name=?, kind=?, balance=?, updated=?, apr=?, payment=?, grp=? where id=?', vals + (int(str(m['id']).lstrip('m')),))
    else:
        con.execute('insert into manual(name, kind, balance, updated, apr, payment, grp) values(?,?,?,?,?,?,?)', vals)


ROUTES = {'/api/plan': r_plan, '/api/move': r_move, '/api/split': r_split, '/api/note': r_note, '/api/manual-txn': r_manual,
          '/api/recurring': r_recurring, '/api/cancelled': r_cancelled, '/api/extra': r_extra, '/api/networth': r_networth,
          '/api/suggest': lambda con, b, h: r_plan(con, {'lines': b['lines'], 'now': b.get('now')}, h)}


def tailscale():
    for p in (shutil.which('tailscale'), '/Applications/Tailscale.app/Contents/MacOS/Tailscale', '/usr/local/bin/tailscale'):
        if p and os.path.exists(p):
            return p
    return None


def enable_remote(con):
    """Share the app with your own devices over Tailscale (HTTPS), and remember the name it uses."""
    if not auth.has_passcode():
        raise PermissionError('Set a passcode first.')
    ts = tailscale()
    if not ts:
        raise PermissionError('Install Tailscale on this Mac first (tailscale.com/download), then sign in.')
    st = subprocess.run([ts, 'status', '--json'], capture_output=True, text=True, timeout=20)
    if st.returncode:
        raise PermissionError('Open Tailscale on this Mac and sign in first.')
    host = json.loads(st.stdout)['Self']['DNSName'].rstrip('.')
    r = subprocess.run([ts, 'serve', '--bg', f'http://127.0.0.1:{PORT}'], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise PermissionError('Tailscale could not share the app: ' + (r.stderr or r.stdout).strip()[:200] +
                              ' (In the Tailscale admin page, turn on MagicDNS and HTTPS certificates.)')
    store.set_setting(con, 'remote_host', host)
    con.commit()
    return host


def alert_loop():
    """Alerts that came up in quiet hours (or between syncs) go out once quiet hours end."""
    import time
    from . import notify
    while True:
        time.sleep(900)
        try:
            with lock:
                notify.run(store.db())
        except Exception as e:
            print('alerts failed:', type(e).__name__, e)


def serve(port=PORT):
    global PORT, LOCAL_HOSTS
    PORT, LOCAL_HOSTS = port, {f'127.0.0.1:{port}', f'localhost:{port}'}
    print(f'Twofold is running at http://127.0.0.1:{PORT}' + (' (demo)' if store.DEMO else ''))
    if not store.DEMO:
        threading.Thread(target=alert_loop, daemon=True).start()
    ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
