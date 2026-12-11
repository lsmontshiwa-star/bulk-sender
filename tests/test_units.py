import os, sys, email
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bulksender import replies, plan, enrich, render
from bulksender.mailer import Box, SendError

ok = lambda c, m: print(('PASS ' if c else 'FAIL ') + m) or (c or sys.exit(1))
me = 'me@x.com'
m = lambda raw: email.message_from_string(raw)

# --- reading replies
ok(replies.classify(m('From: Thandi <t@biz.co.za>\nSubject: Re: Quick question\n\nYes, call me tomorrow.\n\n> old text'), me)[0][0] == 'reply', 'normal reply')
ok(replies.classify(m('From: t@biz.co.za\nSubject: Re: hi\n\nSTOP\n'), me)[0][0] == 'stop', '"STOP" is a stop')
ok(replies.classify(m('From: t@biz.co.za\nSubject: Re: hi\n\nPlease remove me from your list'), me)[0][0] == 'reply', '"please remove me" mid-sentence is read as a reply (a person reads it)')
ok(replies.classify(m('From: t@biz.co.za\nSubject: unsubscribe\n\n'), me)[0][0] == 'stop', 'subject "unsubscribe" is a stop')
ok(replies.classify(m('From: t@biz.co.za\nSubject: Automatic reply: Quick question\n\nI am out of office'), me) == [], 'out-of-office ignored')
ok(replies.classify(m('From: t@biz.co.za\nAuto-Submitted: auto-replied\nSubject: Re: x\n\nThanks'), me) == [], 'Auto-Submitted ignored')
b = replies.classify(m('From: Mail Delivery Subsystem <mailer-daemon@googlemail.com>\nSubject: Delivery Status Notification (Failure)\n\nAddress not found\nYour message wasn\'t delivered to nobody@gone.co.za because the address couldn\'t be found.'), me)
ok(b and b[0][0] == 'bounce' and b[0][1] == 'nobody@gone.co.za', 'Gmail bounce: failed address found (%s)' % b)
b2 = replies.classify(m('From: postmaster@outlook.com\nSubject: Undeliverable: hi\nContent-Type: multipart/report; boundary=X\n\n--X\nContent-Type: text/plain\n\nfailed\n--X\nContent-Type: message/delivery-status\n\nFinal-Recipient: rfc822; gone@corp.com\nAction: failed\n--X--'), me)
ok(b2 and b2[0][1] == 'gone@corp.com', 'Outlook bounce via Final-Recipient (%s)' % b2)
ok(replies.classify(m('From: me@x.com\nSubject: hi\n\nmy own'), me) == [], 'own emails ignored')

# --- hours across time zones
c = {'tz': 'America/New_York', 'days': 'Mon-Fri', 'start': '09:00', 'end': '17:00'}
fri_15_sa = datetime(2026, 12, 11, 13, 0, tzinfo=timezone.utc)   # Fri 15:00 SA = 08:00 New York
fri_17_sa = datetime(2026, 12, 11, 15, 0, tzinfo=timezone.utc)   # Fri 17:00 SA = 10:00 New York
ok(not plan.in_hours(c, fri_15_sa) and plan.in_hours(c, fri_17_sa), 'US campaign follows New York hours')
sat = datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc)
ok(not plan.in_hours(c, sat), 'no sending on Saturday for Mon-Fri')
ok(plan.parse_days('Fri-Mon') == {4, 5, 6, 0} and plan.parse_days('mon,wed') == {0, 2}, 'day ranges and lists')
ok(plan.inbox_cap({'daily_max': 40, 'warmup_from': '2026-12-01', 'warmup_start': 5, 'warmup_step': 5, 'warmup_every': 3}, '2026-12-11') == 20, 'warm-up after 10 days: 5 + 5*3 = 20')
ok(plan.inbox_cap({'daily_max': 40, 'warmup_from': '2026-10-01'}, '2026-12-11') == 40, 'warm-up never above Daily max')

# --- templates
f = render.fields_for({'first_name': '', 'company': 'Acme'}, {'email': 'lebo@x.com', 'name': 'Lebo M'}, {})
ok(render.fill('{{first_name|there}} at {{company}} from {{sender_first}}', f, 's') == 'there at Acme from Lebo', 'tags and fallbacks')
ok(render.fill('{Hi|Hello}', f, 'a') == render.fill('{Hi|Hello}', f, 'a'), 'spintax stable per contact')
ok(render.fill('A\n\n{{ai_line|}}\n\nB', f, 's') == 'A\n\nB', 'empty AI line leaves no gap')
ok(render.problems('Hi', 'I offer [your service]') != '', 'placeholder caught')

# --- AI line: provider is called, bad output dropped, failure never blocks
enrich.WRITERS['gemini'] = lambda *a: '"We noticed Acme just opened a second branch in Soweto."'
ok(enrich.ai_line({'ai_prompt': 'x'}, {}, {}, {}) == 'We noticed Acme just opened a second branch in Soweto.', 'AI line cleaned')
enrich.WRITERS['gemini'] = lambda *a: 'NONE'
ok(enrich.ai_line({'ai_prompt': 'x'}, {}, {}, {}) == '', 'AI "NONE" gives no line')
def boom(*a): raise RuntimeError('down')
enrich.WRITERS['gemini'] = boom
ok(enrich.ai_line({'ai_prompt': 'x'}, {}, {}, {}) == '', 'AI failure gives no line, email still goes')

# --- wrong password is reported as AUTH (inbox set to ERROR): a tiny server that refuses every login, like Gmail does
import socket, threading
srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); srv.bind(('127.0.0.1', 8029)); srv.listen(1)
def serve():
    c, _ = srv.accept(); f = c.makefile('rwb')
    c.sendall(b'220 test\r\n')
    for line in f:
        cmd = line.strip().upper()
        if cmd.startswith(b'EHLO'): c.sendall(b'250-test\r\n250 AUTH PLAIN LOGIN\r\n')
        elif cmd.startswith(b'AUTH'): c.sendall(b'535 5.7.8 Username and Password not accepted\r\n')
        elif cmd.startswith(b'QUIT'): c.sendall(b'221 bye\r\n'); break
        else: c.sendall(b'250 ok\r\n')
    c.close()
threading.Thread(target=serve, daemon=True).start()
try:
    Box({'email': 'a@x.com', 'password': 'bad', 'smtp_host': '127.0.0.1', 'smtp_port': 8029}, timeout=5).open(); ok(False, 'bad password')
except SendError as e:
    ok(e.kind == 'AUTH', 'wrong app password reported as a login failure (%s)' % e)
print('ALL PASSED')
