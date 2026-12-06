"""Passcode lock for access from other devices (your phone over Tailscale). This Mac itself never needs it.
The passcode is stored only as a PBKDF2 hash in the Keychain; sessions are random tokens stored as hashes."""
import datetime as dt, hashlib, hmac, secrets, threading, time
from . import store

ITERS = 310_000
DAYS = 30
COOKIE = 'tf_session'
_fails, _lock, _one = {}, threading.Lock(), threading.Lock()  # ip -> [failures, locked_until]; one check at a time


def _hash(code, salt, iters=ITERS):
    return hashlib.pbkdf2_hmac('sha256', code.encode(), bytes.fromhex(salt), iters).hex()


def has_passcode():
    return bool(store.secret('passcode'))


def set_passcode(code):
    if len(code) < 6 or len(code) > 64:
        raise ValueError('Use at least 6 characters.')
    salt = secrets.token_hex(16)
    store.set_secret('passcode', f'{ITERS}-{salt}-{_hash(code, salt)}')


def check_passcode(code):
    saved = store.secret('passcode')
    if not saved or not code:
        return False
    iters, salt, h = saved.split('-')
    return hmac.compare_digest(_hash(code, salt, int(iters)), h)


def wait_seconds(ip):
    with _lock:
        return max(0, int(max(_fails.get(k, [0, 0])[1] for k in (ip, '*')) - time.time()))


def _fail(key, free):
    n = _fails.get(key, [0, 0])[0] + 1
    _fails[key] = [n, time.time() + (min(3600, 30 * 2 ** (n - free)) if n >= free else 0)]


def login(con, ip, code):
    """Returns a new session token, or raises with a friendly message."""
    verify(ip, code)
    token = secrets.token_urlsafe(32)
    exp = (dt.datetime.now() + dt.timedelta(days=DAYS)).isoformat(timespec='seconds')
    con.execute('delete from sessions where expires < ?', (dt.datetime.now().isoformat(),))
    con.execute('insert into sessions values(?,?)', (hashlib.sha256(token.encode()).hexdigest(), exp))
    con.commit()
    return token


def verify(ip, code):
    """Check a passcode. 5 wrong tries from one device (15 from all devices together), then a wait that doubles.
    Checks run one at a time, so a burst of guesses can't all slip in before the first failure counts."""
    with _one:
        _verify(ip, code)


def _verify(ip, code):
    if wait_seconds(ip):
        raise PermissionError(f'Too many tries. Wait {wait_seconds(ip)} seconds.')
    if not check_passcode(code):
        with _lock:
            _fail(ip, 5)
            _fail('*', 15)
        time.sleep(.5)
        raise PermissionError('That passcode is not right.')
    with _lock:
        _fails.pop(ip, None)
        _fails.pop('*', None)


def valid(con, token):
    if not token:
        return False
    r = con.execute('select expires from sessions where token=?', (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
    return bool(r and r[0] > dt.datetime.now().isoformat())


def logout(con, token=None):
    if token:
        con.execute('delete from sessions where token=?', (hashlib.sha256(token.encode()).hexdigest(),))
    else:
        con.execute('delete from sessions')
    con.commit()
