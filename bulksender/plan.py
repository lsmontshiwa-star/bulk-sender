"""Decides who gets an email this tick, from which inbox. Pure logic, no network.

Rules
- A campaign sends only on its days and between its Start and End, in its own time zone.
- An inbox sends at most PER_TICK emails per tick, never sooner than MIN_GAP_MIN after its last email,
  and never more than its cap for the day (Daily max, or less while it warms up).
- A campaign never goes over its Daily limit.
- Follow-ups go out from the inbox that sent email 1, so they land in the same thread.
- Follow-ups come before new contacts.
"""
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, date
from zoneinfo import ZoneInfo

DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[a-z]{2,}$', re.I)


def truthy(v):
    return str(v).strip().lower() in ('true', 'yes', 'y', '1', 'on')


def num(v, default):
    try:
        s = str(v).strip()
        return int(float(s)) if s != '' else default
    except (TypeError, ValueError):
        return default


def parse_dt(v):
    """ISO text from the sheet -> aware datetime (UTC if no offset). Empty -> None."""
    s = str(v or '').strip()
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def zone(name, fallback='Africa/Johannesburg'):
    try:
        return ZoneInfo(str(name or '').strip() or fallback)
    except Exception:
        return ZoneInfo(fallback)


def parse_days(s):
    s = str(s or 'Mon-Fri').lower().replace(' ', '')
    if s in ('every', 'all', 'daily', 'everyday', 'mon-sun'):
        return set(range(7))
    out = set()
    for part in s.split(','):
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            i, j = DAYS.index(a[:3]), DAYS.index(b[:3])
            while True:
                out.add(i)
                if i == j:
                    break
                i = (i + 1) % 7
        else:
            out.add(DAYS.index(part[:3]))
    return out


def minutes(v, default):
    """'08:00', '8', 8, '17:30' -> minutes after midnight. Times the sheet sends as ISO dates are read for their clock."""
    s = str(v if v is not None else '').strip()
    if not s:
        return default
    m = re.search(r'(\d{1,2}):(\d{2})', s)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    try:
        return int(float(s) * 60)
    except ValueError:
        return default


def in_hours(c, now, default_tz='Africa/Johannesburg'):
    local = now.astimezone(zone(c.get('tz'), default_tz))
    if local.weekday() not in parse_days(c.get('days')):
        return False
    t = local.hour * 60 + local.minute
    return minutes(c.get('start'), 8 * 60) <= t < minutes(c.get('end'), 17 * 60)


def local_day(now, tz_name):
    return now.astimezone(zone(tz_name)).strftime('%Y-%m-%d')


def count_today(count, sent_date, today):
    return num(count, 0) if str(sent_date or '')[:10] == today else 0


def inbox_cap(ib, today):
    """Today's cap for an inbox. With 'Warm-up from' set: start, +step every N days, up to Daily max."""
    top = num(ib.get('daily_max'), 30)
    start = str(ib.get('warmup_from') or '')[:10]
    if not start:
        return top
    try:
        days = (date.fromisoformat(today) - date.fromisoformat(start)).days
    except ValueError:
        return top
    if days < 0:
        return 0
    cap = num(ib.get('warmup_start'), 5) + num(ib.get('warmup_step'), 5) * (days // max(1, num(ib.get('warmup_every'), 3)))
    return max(0, min(top, cap))


def listed(cell):
    return [x.strip().lower() for x in re.split(r'[,;\n]', str(cell or '')) if x.strip()]


@dataclass
class Job:
    contact: dict
    campaign: dict
    inbox: str
    step: int            # 0 = first email, 1 = first follow-up, ...
    kind: str = 'SEND'   # SEND or SKIP
    reason: str = ''
    fields: dict = field(default_factory=dict)


def plan(data, now, blocked=()):
    """Returns (jobs, release_rows). blocked = emails that just replied/bounced/unsubscribed."""
    S = data.get('settings', {})
    tz = S.get('TZ') or 'Africa/Johannesburg'
    today = local_day(now, tz)
    per_tick = max(1, num(S.get('PER_TICK'), 1))
    gap = timedelta(minutes=num(S.get('MIN_GAP_MIN'), 8))
    max_total = num(S.get('MAX_PER_TICK'), 60)
    blocked = {e.lower() for e in blocked}
    supp = {str(x).strip().lower() for x in data.get('suppress', []) if str(x).strip()}

    camps = {}
    for c in data.get('campaigns', []):
        if str(c.get('status', '')).upper() != 'RUN' or not in_hours(c, now, tz):
            continue
        steps = [s for s in c.get('steps', []) if str(s.get('body', '')).strip()]
        if not steps or not str(c.get('subject', '')).strip():
            continue
        c_today = local_day(now, c.get('tz') or tz)
        lim = num(c.get('daily_limit'), 0) or 10 ** 6
        c['_left'] = max(0, lim - count_today(c.get('sent_today'), c.get('sent_date'), c_today))
        c['_steps'] = steps
        camps[str(c.get('name', '')).strip()] = c

    slots, inboxes = {}, {}
    for ib in data.get('inboxes', []):
        em = str(ib.get('email', '')).strip().lower()
        if not em or str(ib.get('status', 'ACTIVE')).upper() != 'ACTIVE' or not ib.get('password'):
            continue
        left = inbox_cap(ib, today) - count_today(ib.get('sent_today'), ib.get('sent_date'), today)
        last = parse_dt(ib.get('last_sent'))
        if left <= 0 or (last and now - last < gap):
            continue
        slots[em] = min(per_tick, left)
        inboxes[em] = ib

    def allowed(c, em):
        want = listed(c.get('inboxes'))
        if want and em not in want:
            return False
        only = listed(inboxes[em].get('campaigns'))
        return not only or str(c.get('name', '')).strip().lower() in only

    contacts = sorted(data.get('contacts', []), key=lambda ct: (0 if num(ct.get('step'), 0) > 0 else 1, num(ct.get('row'), 0)))
    jobs, used, rr = [], set(), 0
    for ct in contacts:
        if len([j for j in jobs if j.kind == 'SEND']) >= max_total:
            break
        c = camps.get(str(ct.get('campaign', '')).strip())
        if not c or c['_left'] <= 0:
            continue
        em = str(ct.get('email', '')).strip().lower()
        step = num(ct.get('step'), 0)
        if step >= len(c['_steps']):
            continue
        dom = em.split('@')[-1]
        if not EMAIL_RE.match(em):
            jobs.append(Job(ct, c, '', step, 'SKIP', 'Not a valid email address')); used.add(ct['row']); continue
        if em in supp or dom in supp or ('@' + dom) in supp:
            jobs.append(Job(ct, c, '', step, 'SKIP', 'On the Suppression list')); used.add(ct['row']); continue
        if em in blocked:
            continue
        if step > 0:
            ib = str(ct.get('sent_from', '')).strip().lower()
            if slots.get(ib, 0) <= 0:
                continue
        else:
            pool = [e for e in slots if slots[e] > 0 and allowed(c, e)]
            if not pool:
                continue
            pool.sort(key=lambda e: -slots[e])
            ib = pool[rr % len(pool)] if len(pool) > 1 and slots[pool[0]] == slots[pool[-1]] else pool[0]
            rr += 1
        slots[ib] -= 1
        c['_left'] -= 1
        jobs.append(Job(ct, c, ib, step))
        used.add(ct['row'])
    release = [ct['row'] for ct in data.get('contacts', []) if ct.get('row') not in used]
    return jobs, release, inboxes
