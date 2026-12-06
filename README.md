# Twofold

A budgeting app for couples that runs on your own Mac. It pulls every bank, card and investment account through
Plaid twice a day, stores everything in a local SQLite database, and turns it into one number: what's left to spend
this month.

This is a public snapshot of an app I built and use at home. It ships with a demo household, so you can run it
without a bank account. Nothing personal is in this repo.

<p>
  <img src="site/img/home.webp" width="240" alt="Home: left to spend, pace, needs, wants and saved">
  <img src="site/img/plan.webp" width="240" alt="Plan: every dollar gets a job">
  <img src="site/img/savings.webp" width="240" alt="Savings: emergency fund and goals">
</p>

## What it shows

- **A real data pipeline.** Incremental sync with Plaid's `/transactions/sync` cursors (added, modified and removed
  rows), plus liabilities and investment transactions. Runs on a schedule with launchd at 6:30 and 18:30.
- **Cleaning messy bank data.** Merchant rules, recategorizing, spotting card payments and transfers so they don't
  count twice, finding duplicate accounts, detecting paychecks, bills and subscriptions (including price changes).
- **A budgeting engine on the server.** Monthly plan lines that lock on the 1st, rollover, moving money between lines,
  saving up for a bill by a date, a pace line, and a cash-flow forecast that warns before checking dips too low.
- **Security by default.** Binds to 127.0.0.1 only, Host and Origin checks, a required header on every POST, a
  Content Security Policy, passcode hashed with PBKDF2, and every secret (Plaid keys, bank tokens) in the
  macOS Keychain, never on disk.
- **No dependencies.** The app is Python 3.9 standard library and vanilla JavaScript. No build step, no framework.

## How it fits together

```
launchd ──> sync.py ──> Plaid API (transactions, balances, liabilities, investments)
                │
                v
           SQLite (store.py, ~26 tables, one local file)
                │
   budget.py / plan.py / recurring.py / reports.py   <- the money logic
                │
           server.py (JSON API) ──> static/ (installable web app: Home, Plan, Activity, Savings)
```

## Run the demo

```sh
python3 -m money serve --demo        # demo household on http://127.0.0.1:8766
python3 -m money serve --demo-empty  # first-run onboarding on :8767
```

`?date=YYYY-MM-DD` on any page shows the app as of another day.

## Use it with your own banks

```sh
python3 -m money setup     # Plaid keys to the Keychain
python3 -m money install   # run at login + sync twice a day (launchd)
python3 -m money sync      # sync now
python3 -m money remote    # reach it from your phone over Tailscale (passcode required)
```

Data lives in `~/Library/Application Support/Money`. `site/` is a landing page; `tools/` has Playwright screenshot
and color-contrast checks that run against the demo.
