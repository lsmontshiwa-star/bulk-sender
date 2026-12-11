"""Talks to the control sheet through its Apps Script web app (one URL + one secret token)."""
import json
import os
import requests


def load_env(path='.env'):
    """Reads SHEET_API_URL / SHEET_API_TOKEN from a .env file next to you, if there is one (for running on a laptop)."""
    if os.path.exists(path):
        for line in open(path, encoding='utf-8'):
            if '=' in line and not line.strip().startswith('#'):
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"\''))


class Sheet:
    def __init__(self, url=None, token=None, timeout=90):
        load_env()
        self.url = (url or os.environ.get('SHEET_API_URL', '')).strip()
        self.token = (token or os.environ.get('SHEET_API_TOKEN', '')).strip()
        self.timeout = timeout
        if not self.url or not self.token:
            raise SystemExit('Missing SHEET_API_URL or SHEET_API_TOKEN. In the sheet: Bulk Sender > Connection details.')

    def call(self, action, **payload):
        payload.update(action=action, token=self.token)
        r = requests.post(self.url, data=json.dumps(payload), timeout=self.timeout,
                          headers={'Content-Type': 'text/plain;charset=utf-8'})
        try:
            d = r.json()
        except ValueError:
            raise SystemExit('The sheet did not answer with data (HTTP %s). Is the web app deployed for "Anyone"? %s' % (r.status_code, r.text[:200]))
        if not d.get('ok'):
            raise SystemExit('Sheet said: %s' % d.get('error'))
        return d

    def pull(self, mode='tick'):
        return self.call('pull', mode=mode)

    def report(self, **kw):
        return self.call('report', **kw)
