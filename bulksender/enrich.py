"""Optional helpers that make each email personal. Add your own: write a function and register it in WRITERS or RESEARCH.

research: looks the contact's company up on the web (Tavily) and returns a short summary.
writers:  turn the campaign's "AI line prompt" + the contact's details + the research into ONE opening sentence.
          gemini  = Google AI Studio key (free tier available)
          openai  = any OpenAI-compatible API: OpenAI, Groq, OpenRouter, Mistral, Together, DeepSeek, a local Ollama...
                    set AI_BASE_URL (e.g. https://api.groq.com/openai/v1) and AI_MODEL in Settings, the key under "AI".
Every failure returns '' so the email still goes out, using the template's fallback text.
"""
import re
import requests

TIMEOUT = 25

RULES = ('You write ONE opening sentence for a short, personal email. Max 28 words. Plain, warm, specific, no flattery, '
         'no greeting, no sign-off, no quotes, no emojis, no exclamation marks, no made-up facts. '
         'If you have nothing true and specific to say, reply with exactly: NONE')


def tavily(contact, keys, settings):
    k = keys.get('tavily')
    if not k:
        return ''
    q = ' '.join(str(contact.get(x) or '') for x in ('company', 'website')).strip()
    if not q:
        return ''
    try:
        r = requests.post('https://api.tavily.com/search', timeout=TIMEOUT,
                          json={'api_key': k, 'query': q + ' business what they do', 'max_results': 3,
                                'include_answer': True, 'search_depth': 'basic'})
        d = r.json()
        txt = d.get('answer') or ' '.join(x.get('content', '')[:300] for x in d.get('results', [])[:2])
        return re.sub(r'\s+', ' ', txt).strip()[:900]
    except Exception:
        return ''


def _prompt(task, contact, research):
    facts = '\n'.join('%s: %s' % (k, v) for k, v in contact.items()
                      if v not in ('', None) and not str(k).startswith('_') and k not in ('row', 'status', 'step', 'message_id', 'locked_until'))
    return '%s\n\nWhat this email is for: %s\n\nAbout the person:\n%s\n\nWeb research:\n%s' % (RULES, task, facts, research or '(none)')


def gemini(task, contact, research, keys, settings):
    k = keys.get('gemini')
    if not k:
        return ''
    model = str(settings.get('AI_MODEL') or 'gemini-flash-lite-latest').strip()
    r = requests.post('https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent' % model,
                      params={'key': k}, timeout=TIMEOUT,
                      json={'contents': [{'parts': [{'text': _prompt(task, contact, research)}]}],
                            'generationConfig': {'temperature': 0.7, 'maxOutputTokens': 120}})
    d = r.json()
    return d['candidates'][0]['content']['parts'][0]['text']


def openai_compatible(task, contact, research, keys, settings):
    k = keys.get('ai')
    base = str(settings.get('AI_BASE_URL') or 'https://api.openai.com/v1').rstrip('/')
    if not k:
        return ''
    r = requests.post(base + '/chat/completions', timeout=TIMEOUT, headers={'Authorization': 'Bearer ' + k},
                      json={'model': str(settings.get('AI_MODEL') or 'gpt-4o-mini'), 'temperature': 0.7, 'max_tokens': 120,
                            'messages': [{'role': 'user', 'content': _prompt(task, contact, research)}]})
    return r.json()['choices'][0]['message']['content']


RESEARCH = {'tavily': tavily}
WRITERS = {'gemini': gemini, 'openai': openai_compatible}


def clean(line):
    line = re.sub(r'\s+', ' ', str(line or '')).strip().strip('"\'“”').strip()
    if not line or line.upper().startswith('NONE') or len(line) < 12:
        return ''
    return line[:300]


def ai_line(campaign, contact, keys, settings):
    task = str(campaign.get('ai_prompt') or '').strip()
    if not task:
        return ''
    research = ''
    if str(campaign.get('research', '')).strip().lower() in ('true', 'yes', '1'):
        research = RESEARCH['tavily'](contact, keys, settings)
    writer = WRITERS.get(str(settings.get('AI_PROVIDER') or 'gemini').strip().lower())
    if not writer:
        return ''
    try:
        return clean(writer(task, contact, research, keys, settings))
    except Exception:
        return ''
