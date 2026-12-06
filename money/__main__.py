"""python3 -m money [serve [--demo | --demo-empty] | demo | sync | logos | alerts [--demo] [--date=YYYY-MM-DD] | setup | seed <file> | install | passcode | remote]"""
import getpass, os, sys
from . import store

LABEL = 'app.twofold'
AGENTS = os.path.expanduser('~/Library/LaunchAgents')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(store.HOME, 'money.log')

PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>{label}</string>
<key>ProgramArguments</key><array><string>/usr/bin/python3</string><string>-m</string><string>money</string><string>{cmd}</string></array>
<key>WorkingDirectory</key><string>{root}</string>
<key>StandardOutPath</key><string>{log}</string><key>StandardErrorPath</key><string>{log}</string>
{extra}
</dict></plist>
"""


def install():
    """Keep the app running, and sync at 6:30 and 18:30 (or when the Mac next wakes)."""
    os.makedirs(store.HOME, mode=0o700, exist_ok=True)
    jobs = {'serve': '<key>RunAtLoad</key><true/><key>KeepAlive</key><true/>',
            'sync': '<key>StartCalendarInterval</key><array>'  # 6:30 and 18:30
                    '<dict><key>Hour</key><integer>6</integer><key>Minute</key><integer>30</integer></dict>'
                    '<dict><key>Hour</key><integer>18</integer><key>Minute</key><integer>30</integer></dict></array>'}
    for cmd, extra in jobs.items():
        label = f'{LABEL}.{cmd}'
        path = os.path.join(AGENTS, label + '.plist')
        os.system(f'launchctl unload "{path}" 2>/dev/null')
        with open(path, 'w') as f:
            f.write(PLIST.format(label=label, cmd=cmd, root=ROOT, log=LOG, extra=extra))
        os.system(f'launchctl load "{path}"')
    print('Installed. Open http://127.0.0.1:8765')


def setup():
    print('Paste your Plaid keys (dashboard.plaid.com > Developers > Keys). They go into the macOS Keychain only.')
    store.set_secret('plaid_client_id', input('Plaid client_id: ').strip())
    store.set_secret('plaid_secret', getpass.getpass('Plaid Production secret (hidden): ').strip())
    print('Saved to Keychain.')


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'serve'
    if cmd == 'serve':
        from .server import serve
        if '--demo' in sys.argv or '--demo-empty' in sys.argv:
            from . import demo
            store.use(demo.path(empty='--demo-empty' in sys.argv))
            if '--demo-empty' in sys.argv:
                demo.build(empty=True)
            elif not os.path.exists(store.DB):
                demo.build()
            return serve(8767 if '--demo-empty' in sys.argv else 8766)
        serve()
    elif cmd == 'demo':
        from . import demo
        store.use(demo.path())
        demo.build()
        print('Built', store.DB, '- run: python3 -m money serve --demo  (http://127.0.0.1:8766)')
    elif cmd == 'alerts':
        import datetime as dt
        from . import state
        if '--demo' in sys.argv:
            from . import demo
            store.use(demo.path())
        when = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--date=')), None)
        S = state.build(store.db(), preview=dt.date.fromisoformat(when) if when else None)
        for a in S['alerts']:
            print(f"{a['kind']:14} {a['text']}")
    elif cmd == 'logos':
        from . import sync
        print(sync.backfill_logos(), 'transactions got a logo')
    elif cmd == 'sync':
        from . import sync
        ok, msgs = sync.run()
        print(sync.now(), 'ok' if ok else 'PROBLEM', '; '.join(msgs))
    elif cmd == 'setup':
        setup()
    elif cmd == 'seed':
        from .seed import seed
        seed()
    elif cmd == 'install':
        install()
    elif cmd == 'passcode':
        from . import auth
        code = getpass.getpass('New passcode for your phone (6+ characters, hidden): ')
        if code != getpass.getpass('Again: '):
            sys.exit("They didn't match.")
        auth.set_passcode(code)
        print('Saved (only a hash, in the Keychain).')
    elif cmd == 'remote':
        from .server import enable_remote
        print('Open on your phone: https://' + enable_remote(store.db()))
    else:
        print(__doc__)


main()
