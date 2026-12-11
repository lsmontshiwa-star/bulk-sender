"""One run: read the sheet, check inboxes for replies, decide, personalise, send, write back."""
import re
import random
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta

from . import enrich, replies
from .mailer import Box, SendError
from .plan import plan, truthy, num, parse_dt, local_day
from .render import fields_for, compose, problems


_EMAIL = re.compile(r'([A-Za-z0-9._%+-]{1,2})[A-Za-z0-9._%+-]*@([A-Za-z0-9-]{1,2})[A-Za-z0-9.-]*\.([A-Za-z]{2,})')


def private(log):
    """Run logs on a public GitHub repo can be read by anyone, so email addresses are masked: th***@bi***.com"""
    return lambda *a: log(*[_EMAIL.sub(lambda m: '%s***@%s***.%s' % m.groups(), str(x)) for x in a])


def now_iso(d=None):
    return (d or datetime.now(timezone.utc)).isoformat(timespec='seconds')


def check_replies(data, now, log):
    S = data['settings']
    every = timedelta(minutes=num(S.get('IMAP_EVERY_MIN'), 30))
    todo = [ib for ib in data.get('inboxes', []) if ib.get('password') and str(ib.get('status', 'ACTIVE')).upper() in ('ACTIVE', 'PAUSED')
            and (not parse_dt(ib.get('last_checked')) or now - parse_dt(ib['last_checked']) >= every)]
    events, checked = [], []

    def one(ib):
        since = parse_dt(ib.get('last_checked')) or now - timedelta(days=7)
        try:
            evs = replies.check(ib, since)
            return ib, evs, ''
        except Exception as e:
            return ib, [], 'Reply check failed: %s' % str(e)[:150]

    with ThreadPoolExecutor(8) as pool:
        for ib, evs, err in pool.map(one, todo):
            events += evs
            checked.append({'email': ib['email'], 'checked': now_iso(now), 'error': err})
            if err:
                log(ib['email'], err)
    return events, checked


def run(sheet, mode='tick', now=None, log=lambda *a: print(*a, flush=True), sleep=time.sleep):
    now = now or datetime.now(timezone.utc)
    log = private(log)
    data = sheet.pull(mode)
    S = data.get('settings', {})
    if mode == 'test':
        return test_inboxes(sheet, data, log)
    if truthy(S.get('PAUSE')):
        log('Paused in Settings. Nothing sent.')
        return {'sent': 0}
    dry = truthy(S.get('DRY_RUN', 'TRUE'))
    keys = data.get('keys', {})

    # a campaign whose template still has [placeholders] or a broken {{tag}} is held back and flagged in the sheet
    camp_errors = []
    for c in data.get('campaigns', []):
        if str(c.get('status', '')).upper() != 'RUN':
            continue
        c2 = dict(c, _steps=[st for st in c.get('steps', []) if str(st.get('body', '')).strip()])
        f = fields_for({'first_name': 'Sam', 'company': 'Acme', 'email': 'sam@acme.com', 'ai_line': 'Line.'}, {'email': 'me@x.com', 'name': 'Me'}, S)
        bad = '' if c2['_steps'] else 'No Email 1 written'
        for k in range(len(c2['_steps'])):
            bad = bad or problems(*compose(c2, k, f, S, 'check'))
        if bad:
            c['status'] = 'CHECK'
            camp_errors.append({'name': c['name'], 'error': bad})
            log('Campaign "%s" held back: %s' % (c['name'], bad))

    events, checked = check_replies(data, now, log)
    blocked = {e['email'] for e in events}
    jobs, release, inboxes = plan(data, now, blocked)
    log('%d campaigns running, %d inboxes free this tick, %d emails to send%s' % (
        len({j.campaign['name'] for j in jobs}), len(inboxes), sum(j.kind == 'SEND' for j in jobs), ' (DRY RUN: nothing is really sent)' if dry else ''))

    results = []
    for j in jobs:
        if j.kind == 'SKIP':
            results.append({'row': j.contact['row'], 'email': j.contact.get('email'), 'campaign': j.campaign['name'], 'inbox': '',
                            'step': j.step, 'kind': 'SKIP', 'error': j.reason, 'at': now_iso(now)})
    sends = [j for j in jobs if j.kind == 'SEND']

    # 1. personal opening line (only for email 1, only if the campaign has an AI prompt)
    def personalise(j):
        line = str(j.contact.get('ai_line') or '').strip()
        if not line and j.step == 0 and str(j.campaign.get('ai_prompt') or '').strip():
            line = enrich.ai_line(j.campaign, j.contact, keys, S)
        j.contact['ai_line'] = line
        return j
    with ThreadPoolExecutor(4) as pool:
        sends = list(pool.map(personalise, sends))

    # 2. send, one connection per inbox, inboxes in parallel
    by_inbox = defaultdict(list)
    for j in sends:
        by_inbox[j.inbox].append(j)
    inbox_report = {c['email'].lower(): dict(c) for c in checked}

    def send_all(em, js):
        ib = inboxes[em]
        out, box, rep = [], None, {'email': ib['email']}
        try:
            if not dry:
                box = Box(ib).open()
            for n, j in enumerate(js):
                f = fields_for(j.contact, ib, S)
                seed = str(j.contact.get('email', '')).lower()
                subject, body = compose(j.campaign, j.step, f, S, seed)
                if j.step > 0 and j.contact.get('subject_sent'):
                    subject = 'Re: ' + str(j.contact['subject_sent']).replace('Re: ', '', 1)
                r = {'row': j.contact['row'], 'email': j.contact['email'], 'campaign': j.campaign['name'], 'inbox': ib['email'],
                     'step': j.step, 'subject': subject, 'ai_line': j.contact.get('ai_line', ''), 'at': now_iso()}
                bad = problems(subject, body)
                if bad:
                    r.update(kind='ERROR', error=bad, fatal=True)
                elif dry:
                    r.update(kind='DRY', preview=body[:600])
                else:
                    try:
                        if n:
                            sleep(random.uniform(1, 3))
                        mid = box.send(box.message(j.contact['email'], subject, body, j.contact.get('message_id', '') if j.step else ''))
                        r.update(kind='SENT', message_id=mid)
                    except SendError as e:
                        r.update(kind='BOUNCE' if e.kind == 'BOUNCE' else 'ERROR', error=str(e))
                        if e.kind in ('AUTH', 'LIMIT'):
                            rep['error'] = str(e)
                            rep['status'] = 'ERROR' if e.kind == 'AUTH' else 'ACTIVE'
                            rep['limit_hit'] = e.kind == 'LIMIT'
                            out.append(r)
                            break
                out.append(r)
        except SendError as e:
            rep['error'] = str(e)
            if e.kind == 'AUTH':
                rep['status'] = 'ERROR'
            out += [{'row': j.contact['row'], 'email': j.contact['email'], 'campaign': j.campaign['name'], 'inbox': ib['email'],
                     'step': j.step, 'kind': 'ERROR', 'error': 'Inbox could not connect: ' + str(e)[:120], 'at': now_iso()} for j in js]
        finally:
            if box:
                box.close()
        return out, rep

    with ThreadPoolExecutor(8) as pool:
        for out, rep in pool.map(lambda kv: send_all(*kv), by_inbox.items()):
            results += out
            if 'error' in rep:
                inbox_report.setdefault(rep['email'].lower(), {'email': rep['email']}).update(rep)
                log(rep['email'], rep['error'])

    used = {r['row'] for r in results}
    for r in results:
        if r['kind'] in ('ERROR', 'BOUNCE'):
            log('  ', r['kind'], r['email'], '-', r.get('error', ''))
    sheet.report(results=results, inboxes=list(inbox_report.values()), events=events,
                 campaign_errors=camp_errors, release=[x for x in release if x not in used] + [j.contact['row'] for j in sends if j.contact['row'] not in used],
                 mode=mode, dry=dry)
    sent = sum(r['kind'] in ('SENT', 'DRY') for r in results)
    log('Done: %d %s, %d replies/stops/bounces found.' % (sent, 'previewed' if dry else 'sent', len(events)))
    return {'sent': sent, 'results': results, 'events': events}


def test_inboxes(sheet, data, log):
    """Logs into every inbox (sending and reading) and emails each inbox a test message to itself."""
    rep = []
    for ib in data.get('inboxes', []):
        if not ib.get('password'):
            rep.append({'email': ib['email'], 'error': 'No password saved. Use Bulk Sender > Add or update an inbox.', 'tested': True})
            continue
        err = ''
        try:
            box = Box(ib).open()
            box.send(box.message(ib['email'], 'Bulk Sender test', 'This inbox can send. You can delete this email.'))
            box.close()
        except SendError as e:
            err = 'Sending: ' + str(e)
        try:
            replies.check(ib, datetime.now(timezone.utc))
        except Exception as e:
            err = (err + ' | ' if err else '') + 'Reading replies: ' + str(e)[:150]
        log(ib['email'], 'OK' if not err else err)
        rep.append({'email': ib['email'], 'error': err, 'tested': True, 'status': 'ERROR' if err.startswith('Sending: Login') else ''})
    sheet.report(results=[], inboxes=rep, events=[], release=[], mode='test', dry=False)
    return {'tested': len(rep)}
