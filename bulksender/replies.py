"""Reads each inbox (read-only, nothing is marked as read) and reports replies, "stop" requests and bounces,
so the sheet stops the sequence for that person and keeps bounced or unsubscribed addresses on the Suppression list."""
import email
import imaplib
import re
from datetime import timedelta
from email.utils import parseaddr

STOP = re.compile(r'^\s*(stop|unsubscribe|remove( me)?|opt[ -]?out|take me off|do not (contact|email)|don\'?t (contact|email))\b', re.I | re.M)
AUTO = re.compile(r'(out of (the )?office|automatic reply|auto[- ]?reply|autoreply|on leave|away from (the )?office)', re.I)
DAEMON = re.compile(r'(mailer-daemon|postmaster|mail delivery (subsystem|system)|microsoftexchange)', re.I)
ADDR = re.compile(r'[A-Za-z0-9._%+\'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')

IMAP_HOSTS = {'smtp.gmail.com': 'imap.gmail.com', 'smtp.office365.com': 'outlook.office365.com',
              'smtp-mail.outlook.com': 'outlook.office365.com', 'smtp.zoho.com': 'imap.zoho.com',
              'smtppro.zoho.com': 'imappro.zoho.com'}


def text_of(msg, limit=6000):
    out = []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        ct = part.get_content_type()
        if ct == 'message/delivery-status':
            out.append(''.join(str(x) for x in (part.get_payload() if isinstance(part.get_payload(), list) else [part.get_payload()])))
            continue
        if ct in ('text/plain', 'text/rfc822-headers') or (ct == 'text/html' and not out):
            try:
                p = part.get_payload(decode=True)
                if p is None and part.is_multipart() is False:
                    p = str(part.get_payload()).encode()
                if p:
                    s = p.decode(part.get_content_charset() or 'utf-8', 'replace')
                    out.append(re.sub(r'<[^>]+>', ' ', s) if ct == 'text/html' else s)
            except Exception:
                pass
    return '\n'.join(out)[:limit]


def classify(msg, me):
    """-> list of (type, email, detail). type: reply | stop | bounce."""
    frm = parseaddr(msg.get('From', ''))[1].lower()
    subj = str(msg.get('Subject', ''))
    if not frm or frm == me:
        return []
    body = text_of(msg)
    if DAEMON.search(frm) or DAEMON.search(msg.get('From', '')) or re.search(r'(undeliverable|delivery status notification|failure notice|returned mail|delivery has failed|address not found)', subj, re.I):
        found = re.findall(r'(?:final-recipient|original-recipient)\s*:\s*rfc822\s*;\s*(\S+)', body, re.I)
        if not found:
            found = [a for a in ADDR.findall(body) if a.lower() != me and not DAEMON.search(a)]
        return [('bounce', a.strip('<>').lower(), subj[:120]) for a in dict.fromkeys(found[:3])]
    auto = str(msg.get('Auto-Submitted', 'no')).lower() not in ('', 'no') or msg.get('X-Autoreply') or AUTO.search(subj)
    if auto:
        return []
    first = '\n'.join(l for l in body.splitlines() if not l.startswith('>'))[:600]
    if STOP.search(first) or STOP.search(subj.replace('Re:', '').replace('RE:', '')):
        return [('stop', frm, first.strip()[:120])]
    return [('reply', frm, first.strip()[:160])]


def check(ib, since, timeout=30):
    host = str(ib.get('imap_host') or '').strip() or IMAP_HOSTS.get(str(ib.get('smtp_host') or 'smtp.gmail.com').strip().lower(), '')
    if not host:
        return []
    port = int(float(ib.get('imap_port') or 993))
    me = ib['email'].strip().lower()
    M = imaplib.IMAP4_SSL(host, port, timeout=timeout)
    try:
        M.login(ib['email'].strip(), ib['password'])
        M.select('INBOX', readonly=True)
        day = (since - timedelta(days=1)).strftime('%d-%b-%Y')
        typ, data = M.search(None, 'SINCE', day)
        ids = (data[0] or b'').split()[-300:]
        events = []
        for i in ids:
            typ, parts = M.fetch(i, '(BODY.PEEK[]<0.40000>)')
            raw = next((p[1] for p in parts if isinstance(p, tuple)), b'')
            if not raw:
                continue
            msg = email.message_from_bytes(raw)
            for ev in classify(msg, me):
                events.append({'type': ev[0], 'email': ev[1], 'inbox': me, 'detail': ev[2]})
        return events
    finally:
        try:
            M.logout()
        except Exception:
            pass
