"""Minimal Plaid client over HTTPS (no SDK). Keys come from the Keychain."""
import json, urllib.request, urllib.error
from . import store

HOST = 'https://production.plaid.com'


class PlaidError(Exception):
    def __init__(self, body):
        self.code = body.get('error_code')
        super().__init__(f"{body.get('error_code')}: {body.get('error_message')}")


def call(path, body):
    body = dict(body, client_id=store.secret('plaid_client_id'), secret=store.secret('plaid_secret'))
    if not body['client_id'] or not body['secret']:
        raise RuntimeError('Plaid keys missing: run  python3 -m money setup')
    req = urllib.request.Request(HOST + path, json.dumps(body).encode(), {'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise PlaidError(json.load(e))


def link_token(access_token=None):
    body = {'user': {'client_user_id': 'household'}, 'client_name': 'Twofold', 'language': 'en',
            'country_codes': ['US']}
    if access_token:  # update mode: re-login for an item that needs it
        body['access_token'] = access_token
    else:
        body['products'] = ['transactions']
        body['optional_products'] = ['liabilities', 'investments']
        body['transactions'] = {'days_requested': 730}
    return call('/link/token/create', body)['link_token']


def exchange(public_token):
    return call('/item/public_token/exchange', {'public_token': public_token})
