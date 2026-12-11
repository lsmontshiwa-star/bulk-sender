"""Sends through any normal mailbox over SMTP (Gmail, Google Workspace, Outlook/Microsoft 365, Zoho, cPanel hosting...)."""
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid


class SendError(Exception):
    def __init__(self, kind, msg):
        super().__init__(msg)
        self.kind = kind          # AUTH (inbox login), LIMIT (inbox hit a provider limit), BOUNCE (address refused), ERROR


def classify(e):
    text = str(e)
    low = text.lower()
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return SendError('AUTH', 'Login failed: ' + text[:200])
    if 'limit' in low or 'quota' in low or 'rate' in low and '4.7' in low:
        return SendError('LIMIT', 'Provider sending limit: ' + text[:200])
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return SendError('BOUNCE', 'Address refused: ' + text[:200])
    code = getattr(e, 'smtp_code', 0) or 0
    if code in (550, 551, 553) and 'recipient' in low or 'user unknown' in low or 'does not exist' in low:
        return SendError('BOUNCE', 'Address refused: ' + text[:200])
    return SendError('ERROR', text[:300] or e.__class__.__name__)


class Box:
    def __init__(self, ib, timeout=30):
        self.ib = ib
        self.email = ib['email'].strip()
        self.timeout = timeout
        self.s = None

    def open(self):
        host = str(self.ib.get('smtp_host') or 'smtp.gmail.com').strip()
        port = int(float(self.ib.get('smtp_port') or 587))
        try:
            if port == 465:
                self.s = smtplib.SMTP_SSL(host, port, timeout=self.timeout, context=ssl.create_default_context())
            else:
                self.s = smtplib.SMTP(host, port, timeout=self.timeout)
                self.s.ehlo()
                if self.s.has_extn('starttls'):
                    self.s.starttls(context=ssl.create_default_context())
                    self.s.ehlo()
            if self.ib.get('password') != '-':
                self.s.login(self.email, self.ib['password'])
        except Exception as e:
            raise classify(e)
        return self

    def message(self, to, subject, body, reply_to_id=''):
        m = EmailMessage()
        m['From'] = formataddr((str(self.ib.get('name') or '').strip(), self.email))
        m['To'] = to
        m['Subject'] = subject
        m['Date'] = formatdate(localtime=False)
        m['Message-ID'] = make_msgid(domain=self.email.split('@')[-1])
        m['List-Unsubscribe'] = '<mailto:%s?subject=unsubscribe>' % self.email
        if reply_to_id:
            m['In-Reply-To'] = reply_to_id
            m['References'] = reply_to_id
        m.set_content(body)
        return m

    def send(self, m):
        try:
            self.s.send_message(m)
        except Exception as e:
            raise classify(e)
        return m['Message-ID']

    def close(self):
        try:
            if self.s:
                self.s.quit()
        except Exception:
            pass
