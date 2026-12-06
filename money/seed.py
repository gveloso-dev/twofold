"""Load starting data (budget, bills, pay, planned costs, funds, wish list, rules) from a JSON file kept out of git."""
import json, sys
from . import store
from .server import TABLES, clean


def seed():
    path = sys.argv[2]
    data = json.load(open(path))
    con = store.db()
    for t, rows in data.items():
        if t == 'settings':
            for k, v in rows.items():
                store.set_setting(con, k, v)
            continue
        cols = list(TABLES[t])
        con.execute(f'delete from {t}')
        con.executemany(f"insert into {t}({','.join(cols)}) values({','.join('?' * len(cols))})",
                        [[r[c] for c in cols] for r in clean(t, rows)])
    con.commit()
    print('Loaded', ', '.join(data))
