"""End to end: real Code.gs in a mock sheet <-> Python runner <-> fake SMTP server. Run: python3 tests/test_end_to_end.py"""
import json, os, re, subprocess, sys, time, tempfile
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aiosmtpd.controller import Controller
from bulksender import replies, tick as T
from bulksender.sheet import Sheet

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(tempfile.mkdtemp(), 'state.json')
PORT = 8791


class Catch:
    def __init__(self): self.got = []
    async def handle_DATA(self, server, session, envelope):
        self.got.append((envelope.mail_from, envelope.rcpt_tos, envelope.content.decode('utf8', 'replace'))); return '250 OK'


def gas(fn, *args):
    return json.loads(subprocess.check_output(['node', HERE + '/gas_mock.js', 'call', STATE, fn, json.dumps(list(args))]).decode().strip().splitlines()[-1])


def load():
    return json.load(open(STATE))


def save(st):
    json.dump(st, open(STATE, 'w'))


def head(st, tab):
    return st['sheets'][tab][0]


def rows(st, tab):
    h = head(st, tab)
    return [dict(zip(h, r + [''] * (len(h) - len(r)))) for r in st['sheets'][tab][1:]]


def setrow(st, tab, values):
    h = head(st, tab)
    st['sheets'][tab].append([values.get(x, '') for x in h])


def setting(st, k, v):
    for r in st['sheets']['Settings'][1:]:
        if r[0] == k: r[1] = v


def cell(st, tab, email_col, email, col, v=None):
    h = head(st, tab)
    for r in st['sheets'][tab][1:]:
        while len(r) < len(h): r.append('')
        if str(r[h.index(email_col)]).lower() == email.lower():
            if v is None: return r[h.index(col)]
            r[h.index(col)] = v


ok = lambda cond, msg: print(('PASS ' if cond else 'FAIL ') + msg) or (cond or sys.exit(1))

# ---- build the sheet with the real setup function
gas('bsSetup')
st = load()
token = st['props']['API_TOKEN']
setting(st, 'DRY_RUN', 'FALSE'); setting(st, 'MIN_GAP_MIN', '8'); setting(st, 'SENDER_ADDRESS', '1 Test Street, Joburg')
for i, em in enumerate(['a@sender.test', 'b@sender.test', 'c@sender.test']):
    setrow(st, 'Inboxes', {'Email': em, 'From name': 'Sender %s' % 'ABC'[i], 'SMTP host': '127.0.0.1', 'SMTP port': 8026, 'IMAP host': 'x', 'Status': 'ACTIVE',
                           'Daily max': 40, 'Warm-up from': '', 'Total sent': 0})
    st['props']['PW:' + em] = '-'
# inbox c warms up from today: cap 2
h = head(st, 'Inboxes'); st['sheets']['Inboxes'][3][h.index('Warm-up from')] = datetime.now(timezone.utc).strftime('%Y-%m-%d')
st['sheets']['Inboxes'][3][h.index('Warm-up start')] = 2; st['sheets']['Inboxes'][3][h.index('Warm-up step')] = 2; st['sheets']['Inboxes'][3][h.index('Warm-up every (days)')] = 3
setrow(st, 'Campaigns', {'Campaign': 'Clients', 'Status': 'RUN', 'Time zone': 'Africa/Johannesburg', 'Days': 'every', 'Start': '00:00', 'End': '23:59', 'Daily limit': 100,
                         'Subject': 'Quick question, {{first_name|there}}', 'Email 1': '{Hi|Hello} {{first_name|there}},\n\n{{ai_line|}}\n\nWe help {{company}} grow.\n\n{{sender_first}}',
                         'Wait 2 (days)': 3, 'Email 2': 'Hi {{first_name|there}}, following up.\n\n{{sender_first}}'})
setrow(st, 'Campaigns', {'Campaign': 'Broken', 'Status': 'RUN', 'Days': 'every', 'Start': '00:00', 'End': '23:59', 'Subject': 'Hi', 'Email 1': 'I offer [your service].'})
setrow(st, 'Campaigns', {'Campaign': 'Night', 'Status': 'RUN', 'Time zone': 'Pacific/Kiritimati', 'Days': 'every', 'Start': '03:00', 'End': '03:01', 'Subject': 'Hi', 'Email 1': 'Hello'})
for i in range(12):
    setrow(st, 'Contacts', {'Campaign': 'Clients', 'Email': 'p%d@client.test' % i, 'First name': ['Thandi', '', 'Sipho'][i % 3], 'Company': 'Biz %d' % i})
setrow(st, 'Contacts', {'Campaign': 'Clients', 'Email': 'not-an-email', 'First name': 'X'})
setrow(st, 'Contacts', {'Campaign': 'Clients', 'Email': 'boss@blocked.test', 'First name': 'Y'})
setrow(st, 'Contacts', {'Campaign': 'Broken', 'Email': 'q@client.test'})
setrow(st, 'Contacts', {'Campaign': 'Night', 'Email': 'n@client.test'})
st['sheets']['Suppression'].append(['blocked.test', 'test', ''])
save(st)

srv = subprocess.Popen(['node', HERE + '/gas_mock.js', str(PORT), STATE], stdout=subprocess.PIPE); time.sleep(0.8)
catch = Catch(); ctl = Controller(catch, hostname='127.0.0.1', port=8026); ctl.start()
events = []
replies.check = lambda ib, since, timeout=30: [e for e in events if e['inbox'] == ib['email']]
sheet = Sheet('http://127.0.0.1:%d' % PORT, token)
quiet = lambda *a: None
try:
    # ---- run 1: each inbox sends one email
    r = T.run(sheet, log=quiet, sleep=lambda s: None)
    st = load()
    ok(len(catch.got) == 3, 'run 1 sent 3 emails, one per inbox (got %d)' % len(catch.got))
    msg = catch.got[0][2]
    ok('Subject: Quick question, ' in msg and 'We help Biz' in msg and 'Not interested? Reply "stop"' in msg and '1 Test Street' in msg, 'email filled in, with footer and address')
    ok('List-Unsubscribe' in msg and 'Message-ID' in msg, 'unsubscribe header and Message-ID present')
    stat = {r['Email']: r['Status'] for r in rows(st, 'Contacts')}
    ok(stat['not-an-email'] == 'SKIPPED' and stat['boss@blocked.test'] == 'SKIPPED', 'invalid and suppressed contacts skipped')
    ok(stat['q@client.test'] == '' and rows(st, 'Campaigns')[1]['Status'] == 'CHECK TEMPLATE', 'campaign with a [placeholder] held back and flagged, nothing sent')
    ok(stat['n@client.test'] == '', 'campaign outside its hours sent nothing')
    ok(sum(1 for v in stat.values() if v == 'SENT') == 3, '3 contacts marked SENT')
    ok(all(not r['Locked until'] for r in rows(st, 'Contacts')), 'all locks released after the run')
    ok(sum(int(r['Sent today'] or 0) for r in rows(st, 'Inboxes')) == 3, 'inbox counters updated')
    ok(int(rows(st, 'Campaigns')[0]['Sent today']) == 3, 'campaign counter updated')

    # ---- run 2 straight away: min gap blocks
    T.run(sheet, log=quiet, sleep=lambda s: None)
    ok(len(catch.got) == 3, 'run 2 straight after: min gap respected (nothing sent)')

    # ---- runs 3-5 later: warm-up cap of 2 holds for inbox c
    for k in range(3):
        T.run(sheet, now=datetime.now(timezone.utc) + timedelta(minutes=10 * (k + 1)), log=quiet, sleep=lambda s: None)
        st = load(); h = head(st, 'Inboxes')
        for r in st['sheets']['Inboxes'][1:]: r[h.index('Last sent')] = ''   # pretend time passed
        save(st)
    st = load()
    by = {r['Email']: int(r['Sent today'] or 0) for r in rows(st, 'Inboxes')}
    ok(by['c@sender.test'] == 2 and by['a@sender.test'] == 4, 'warm-up cap: c stopped at 2, a sent 4 (%s)' % by)

    # ---- follow-up: back-date one contact 4 days; it goes from the same inbox, threaded
    first = next(r for r in rows(st, 'Contacts') if r['Status'] == 'SENT')
    cell(st, 'Contacts', 'Email', first['Email'], 'Last sent', 'D:' + (datetime.now(timezone.utc) - timedelta(days=4)).isoformat().replace('+00:00', 'Z'))
    for r in st['sheets']['Inboxes'][1:]: r[head(st, 'Inboxes').index('Last sent')] = ''
    save(st)
    n0 = len(catch.got)
    T.run(sheet, log=quiet, sleep=lambda s: None)
    fu = [m for m in catch.got[n0:] if first['Email'] in m[1]]
    ok(len(fu) == 1 and 'Subject: Re: Quick question' in fu[0][2] and 'In-Reply-To: ' + first['Message ID'] in fu[0][2] and fu[0][0] == first['Sent from'],
       'follow-up sent from the same inbox, threaded (Re: + In-Reply-To)')
    st = load()
    ok(cell(st, 'Contacts', 'Email', first['Email'], 'Status') == 'DONE', 'contact DONE after the last email')

    # ---- replies, stop, bounce found in the inboxes stop the sequence
    sent = [r for r in rows(st, 'Contacts') if r['Status'] == 'SENT'][:3]
    events += [{'type': 'reply', 'email': sent[0]['Email'], 'inbox': sent[0]['Sent from'], 'detail': 'Yes please call me'},
               {'type': 'stop', 'email': sent[1]['Email'], 'inbox': sent[1]['Sent from'], 'detail': 'stop'},
               {'type': 'bounce', 'email': sent[2]['Email'], 'inbox': sent[2]['Sent from'], 'detail': 'Address not found'}]
    for r in st['sheets']['Inboxes'][1:]: r[head(st, 'Inboxes').index('Last checked')] = ''
    save(st)
    T.run(sheet, log=quiet, sleep=lambda s: None)
    st = load()
    s = [cell(st, 'Contacts', 'Email', x['Email'], 'Status') for x in sent]
    ok(s == ['REPLIED', 'STOPPED', 'BOUNCED'], 'reply / stop / bounce recorded: %s' % s)
    supp = [r[0] for r in st['sheets']['Suppression'][1:]]
    ok(sent[1]['Email'] in supp and sent[2]['Email'] in supp and sent[0]['Email'] not in supp, 'stop + bounce added to Suppression, reply not')
    c = rows(st, 'Campaigns')[0]
    ok(int(c['Replies']) == 1 and int(c['Bounces']) == 1 and int(c['Stopped']) == 1, 'campaign reply/bounce/stop counters')

    # ---- DRY RUN sends nothing, previews in the Log
    setting(st, 'DRY_RUN', 'TRUE')
    for r in st['sheets']['Inboxes'][1:]: r[head(st, 'Inboxes').index('Last sent')] = ''
    save(st); n0 = len(catch.got)
    T.run(sheet, log=quiet, sleep=lambda s: None)
    st = load()
    ok(len(catch.got) == n0 and any('DRY RUN' in str(r[5]) for r in st['sheets']['Log'][1:]), 'dry run: nothing sent, preview in Log')

    # ---- PAUSE
    setting(st, 'PAUSE', 'TRUE'); save(st)
    ok(T.run(sheet, log=quiet)['sent'] == 0, 'PAUSE stops everything')

    # ---- wrong token refused
    try:
        Sheet('http://127.0.0.1:%d' % PORT, 'wrong').pull(); ok(False, 'wrong token refused')
    except SystemExit as e:
        ok('token' in str(e), 'wrong token refused')
finally:
    ctl.stop(); srv.kill()
print('ALL PASSED')
