"""Fills an email template.

{{first_name}}            a contact column (any column works: "Custom 1" -> {{custom_1}})
{{first_name|there}}      with a fallback when the cell is empty
{{ai_line|}}              the AI-written opening line (empty if none, and the blank line is tidied away)
{Hi|Hello|Hey}            spintax: one option is picked per contact (the same one every time for that contact)
"""
import random
import re

TAG = re.compile(r'{{\s*([A-Za-z0-9_ ]+?)\s*(?:\|([^}]*))?}}')
SPIN = re.compile(r'\{([^{}]*\|[^{}]*)\}')
PLACEHOLDER = re.compile(r'\[[A-Za-z][^\]\n]{2,80}\]')

DEFAULT_FOOTER = '--\n{{sender_name}}{{address_line}}\nNot interested? Reply "stop" and I won\'t email you again.'


def key(k):
    return re.sub(r'[^a-z0-9]+', '_', str(k).strip().lower()).strip('_')


def fill(text, fields, seed):
    rnd = random.Random(seed)

    def tag(m):
        v = str(fields.get(key(m.group(1))) or '').strip()
        return v if v else (m.group(2) or '').strip()

    out = TAG.sub(tag, str(text or ''))
    for _ in range(20):
        if not SPIN.search(out):
            break
        out = SPIN.sub(lambda m: rnd.choice(m.group(1).split('|')), out)
    out = out.replace('\r\n', '\n')
    out = re.sub(r'[ \t]+\n', '\n', out)
    out = re.sub(r'\n{3,}', '\n\n', out)
    return out.strip()


def fields_for(contact, inbox, settings):
    f = {key(k): v for k, v in contact.items() if not str(k).startswith('_')}
    name = str(inbox.get('name') or '').strip() or inbox.get('email', '').split('@')[0]
    f.setdefault('first_name', '')
    if not f.get('first_name') and f.get('name'):
        f['first_name'] = str(f['name']).split()[0]
    f['sender_name'] = name
    f['sender_first'] = name.split()[0] if name else ''
    f['sender_email'] = inbox.get('email', '')
    addr = str(settings.get('SENDER_ADDRESS') or '').strip()
    f['address'] = addr
    f['address_line'] = ('\n' + addr) if addr else ''
    return f


def compose(campaign, step, fields, settings, seed):
    """Returns (subject, body). Follow-ups reuse the first subject as 'Re: ...' so they thread."""
    subject = fill(campaign.get('subject'), fields, seed)
    if step > 0:
        subject = 'Re: ' + subject
    body = fill(campaign['_steps'][step]['body'], fields, seed + ':' + str(step))
    footer = settings.get('FOOTER')
    footer = DEFAULT_FOOTER if footer in (None, '') else footer
    if str(footer).strip().lower() != 'none':
        body = body + '\n\n' + fill(footer, fields, seed)
    return subject, body


def problems(subject, body):
    """Stops an email that still has template placeholders like [your service] in it."""
    bad = PLACEHOLDER.findall(subject + '\n' + body)
    if bad:
        return 'The template still has a placeholder to fill in: ' + bad[0]
    if '{{' in subject + body:
        return 'The template has a broken {{tag}}'
    if not subject.strip() or not body.strip():
        return 'Empty subject or email'
    return ''
