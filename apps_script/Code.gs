/**
 * BULK SENDER: control sheet
 * Paste this whole file into the sheet's Extensions > Apps Script (replace what is there), Save, reload the sheet,
 * then use the "Bulk Sender" menu. Passwords and API keys are kept in this script's private storage, never in the sheet.
 * The Python runner reads and writes the sheet only through doPost below, with a secret token.
 */

var BS_TABS = {
  'Settings': ['Setting', 'Value', 'What it does'],
  'Inboxes': ['Email', 'From name', 'SMTP host', 'SMTP port', 'IMAP host', 'IMAP port', 'Status', 'Daily max', 'Warm-up from',
              'Warm-up start', 'Warm-up step', 'Warm-up every (days)', 'Campaigns', 'Sent today', 'Sent date', 'Last sent',
              'Last checked', 'Total sent', 'Last error'],
  'Campaigns': ['Campaign', 'Status', 'Goal', 'Time zone', 'Days', 'Start', 'End', 'Daily limit', 'Inboxes', 'Subject',
                'Email 1', 'Wait 2 (days)', 'Email 2', 'Wait 3 (days)', 'Email 3', 'Research (Tavily)', 'AI line prompt',
                'Sent today', 'Sent date', 'Total sent', 'Replies', 'Bounces', 'Stopped'],
  'Contacts': ['Campaign', 'Email', 'First name', 'Company', 'Website', 'Custom 1', 'Custom 2', 'Status', 'Step', 'Last sent',
               'Sent from', 'Message ID', 'Subject sent', 'AI line', 'Locked until', 'Note'],
  'Suppression': ['Email or domain', 'Reason', 'Added'],
  'Log': ['Time', 'Campaign', 'Contact', 'Inbox', 'Step', 'Result', 'Detail'],
  'Recipes': ['Recipe', 'Goal', 'Subject', 'Email 1', 'Wait 2 (days)', 'Email 2', 'Wait 3 (days)', 'Email 3', 'AI line prompt', 'Tips']
};

var BS_SETTINGS = [
  ['PAUSE', 'FALSE', 'TRUE stops all sending at once.'],
  ['DRY_RUN', 'TRUE', 'TRUE = practise run: emails are written and shown in the Log but NOT sent. Set FALSE to send for real.'],
  ['TZ', 'Africa/Johannesburg', 'Time zone used to count "today" for each inbox. Each campaign has its own time zone for sending hours.'],
  ['RUNNER', 'github', 'github = the sheet starts the runner on GitHub (free). computer = you run it yourself on a computer or server (loop mode).'],
  ['GITHUB_REPO', '', 'owner/repo of your copy of the runner, e.g. yourname/bulk-sender.'],
  ['TICK_MINUTES', '10', 'How often the sheet starts a run: 5, 10, 15 or 30. After changing it, use "Start sending automatically" again.'],
  ['PER_TICK', '1', 'Emails each inbox sends per run. Keep 1: it spaces emails out like a person would.'],
  ['MIN_GAP_MIN', '8', 'Minimum minutes between two emails from the same inbox.'],
  ['MAX_PER_TICK', '60', 'Most emails sent in one run, across all inboxes.'],
  ['IMAP_EVERY_MIN', '30', 'How often each inbox is checked for replies, "stop" and bounces.'],
  ['SENDER_ADDRESS', '', 'Your postal address, added under every email (the law in the US and good practice everywhere).'],
  ['FOOTER', '', 'Leave empty for the standard footer (your name, address, reply "stop" line). Type none for no footer.'],
  ['AI_PROVIDER', 'gemini', 'gemini (Google AI Studio key) or openai (any OpenAI-compatible API: OpenAI, Groq, OpenRouter, Mistral...).'],
  ['AI_MODEL', 'gemini-flash-lite-latest', 'Model name for the AI line. Copy the exact name from your provider.'],
  ['AI_BASE_URL', '', 'Only for openai: the API address, e.g. https://api.groq.com/openai/v1'],
  ['DAILY_TARGET', '1500', 'For your eyes only: the Dashboard shows how far your inboxes get you to this number.']
];

var BS_RECIPES = [
  ['Job hunting', 'Find a job: email hiring managers or recruiters directly',
   'Question about {{company}}',
   '{Hi|Hello} {{first_name|there}},\n\n{{ai_line|}}\n\nI\'m a [your role, e.g. bookkeeper with 4 years in retail] and I\'d love to be considered for any [role] openings at {{company}}. In my last role I [one result with a number].\n\nMy CV is here: [link to your CV]. Would you be open to a short call, or could you point me to the right person?\n\nThank you,\n{{sender_first}}',
   '4', '{Hi|Hello} {{first_name|there}}, just bringing this back to the top of your inbox in case it got buried. Happy to send anything else that helps.\n\n{{sender_first}}',
   '7', 'Hi {{first_name|there}}, last note from me. If the timing isn\'t right I completely understand, and thank you for reading.\n\n{{sender_first}}',
   'One sentence linking this person\'s company to the kind of work I do, based on something true about the company.',
   'Send to a named person, not jobs@ addresses. Keep the CV as a link, not an attachment (attachments hurt delivery).'],
  ['Client outreach', 'Win clients for a service you sell to businesses',
   'Quick question, {{first_name|there}}',
   '{Hi|Hello} {{first_name|there}},\n\n{{ai_line|}}\n\nI help businesses like {{company}} [the result you give, e.g. get more customers from Google]. [One proof line, e.g. Last month we did X for Y.]\n\nWould it be worth a 10-minute chat this week?\n\n{{sender_first}}',
   '3', 'Hi {{first_name|there}}, following up on my note below. Would a quick example for {{company}} help?\n\n{{sender_first}}',
   '6', 'Hi {{first_name|there}}, I\'ll leave it here. If it ever becomes useful, just reply and I\'ll pick it up.\n\n{{sender_first}}',
   'One specific, true sentence about this business that shows I looked at them, linked to how my service could help.',
   'Business addresses only. One clear ask. No links in email 1 if you can avoid it.'],
  ['Partnerships', 'Find partners, sponsors or collaborators',
   'Idea for {{company}} and [your organisation]',
   'Hi {{first_name|there}},\n\n{{ai_line|}}\n\nI run [your organisation], and I think there\'s a simple way we could [shared goal] together: [the idea in one line].\n\nWould you be open to a short call to see if it fits?\n\n{{sender_first}}',
   '5', 'Hi {{first_name|there}}, just checking this reached you. Happy to send a one-page outline instead of a call.\n\n{{sender_first}}',
   '', '', 'One sentence on something this organisation has done recently that connects to a partnership.', 'Lead with what is in it for them.'],
  ['Event invite', 'Invite people to an event, launch or webinar',
   '{{first_name|You}}\'re invited: [event name]',
   'Hi {{first_name|there}},\n\nI\'d love you to join us at [event] on [date] at [place or link]. [One line on why it is worth their time.]\n\nYou can save your seat here: [link]\n\n{{sender_first}}',
   '3', 'Hi {{first_name|there}}, a quick reminder: [event] is on [date]. Seats are still open: [link]\n\n{{sender_first}}',
   '', '', '', 'Send 1 to 3 weeks before the event.'],
  ['Reconnect', 'Reconnect with past customers or contacts',
   'Been a while, {{first_name|there}}',
   'Hi {{first_name|there}},\n\nIt\'s been a while since we [worked together / last spoke]. [What\'s new, in one line.]\n\nWould it be useful to catch up?\n\n{{sender_first}}',
   '7', 'Hi {{first_name|there}}, just floating this back up. No pressure at all.\n\n{{sender_first}}',
   '', '', '', 'People who already know you: you can usually send more from each inbox.']
];

// ---------- menu ----------
function onOpen() {
  SpreadsheetApp.getUi().createMenu('Bulk Sender')
    .addItem('1. Set up this sheet', 'bsSetup')
    .addItem('2. Add or update an inbox', 'bsAddInbox')
    .addItem('3. Save an API key (Tavily, Gemini, AI, GitHub)', 'bsAddKey')
    .addItem('4. Connection details (for the runner)', 'bsConnection')
    .addSeparator()
    .addItem('New campaign from a recipe', 'bsRecipe')
    .addItem('Test my inboxes', 'bsTestNow')
    .addItem('Run once now', 'bsRunNow')
    .addSeparator()
    .addItem('Start sending automatically', 'bsStart')
    .addItem('Stop sending automatically', 'bsStop')
    .addToUi();
}

function bsSetup() {
  var ss = SpreadsheetApp.getActive();
  Object.keys(BS_TABS).forEach(function (name) {
    var sh = ss.getSheetByName(name) || ss.insertSheet(name);
    var want = BS_TABS[name];
    var have = sh.getLastColumn() ? sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].map(String) : [];
    want.forEach(function (h) {
      if (have.indexOf(h) === -1) { sh.getRange(1, have.length + 1).setValue(h); have.push(h); }
    });
    sh.setFrozenRows(1);
  });
  var set = ss.getSheetByName('Settings'), cur = bsSettings();
  BS_SETTINGS.forEach(function (r) { if (!(r[0] in cur)) set.appendRow(r); });
  var rec = ss.getSheetByName('Recipes');
  if (rec.getLastRow() < 2) rec.getRange(2, 1, BS_RECIPES.length, BS_RECIPES[0].length).setValues(BS_RECIPES);
  var p = PropertiesService.getScriptProperties();
  if (!p.getProperty('API_TOKEN')) p.setProperty('API_TOKEN', Utilities.getUuid().replace(/-/g, '') + Utilities.getUuid().replace(/-/g, '').slice(0, 12));
  bsToast('Sheet ready. Next: add an inbox, then follow the setup guide.');
}

function bsAddInbox() {
  var ui = SpreadsheetApp.getUi();
  var a = ui.prompt('Add an inbox', 'Email address of the inbox:', ui.ButtonSet.OK_CANCEL);
  if (a.getSelectedButton() !== ui.Button.OK) return;
  var email = a.getResponseText().trim().toLowerCase();
  if (email.indexOf('@') < 1) return ui.alert('That is not an email address.');
  var b = ui.prompt('App password for ' + email, 'Paste the APP PASSWORD (not your normal password). Gmail: myaccount.google.com/apppasswords. It is stored privately in this script, never in the sheet.', ui.ButtonSet.OK_CANCEL);
  if (b.getSelectedButton() !== ui.Button.OK) return;
  var pw = b.getResponseText().replace(/\s+/g, '');
  var c = ui.prompt('Provider', 'Type gmail, outlook, zoho, or the SMTP host (e.g. mail.yourdomain.co.za). Leave empty for gmail.', ui.ButtonSet.OK_CANCEL);
  if (c.getSelectedButton() !== ui.Button.OK) return;
  var prov = c.getResponseText().trim().toLowerCase() || 'gmail';
  var hosts = { gmail: ['smtp.gmail.com', 587, 'imap.gmail.com', 993], outlook: ['smtp.office365.com', 587, 'outlook.office365.com', 993],
                zoho: ['smtp.zoho.com', 465, 'imap.zoho.com', 993] };
  var h = hosts[prov] || [prov, 465, prov.replace(/^smtp\./, 'imap.').replace(/^mail\./, 'mail.'), 993];
  PropertiesService.getScriptProperties().setProperty('PW:' + email, pw);
  var sh = SpreadsheetApp.getActive().getSheetByName('Inboxes'), H = bsHead(sh), rows = sh.getDataRange().getValues();
  var r = 0;
  for (var i = 1; i < rows.length; i++) if (String(rows[i][H['Email']]).trim().toLowerCase() === email) r = i + 1;
  var today = Utilities.formatDate(new Date(), bsSettings().TZ || 'Africa/Johannesburg', 'yyyy-MM-dd');
  if (!r) {
    var row = BS_TABS['Inboxes'].map(function () { return ''; });
    sh.appendRow(row); r = sh.getLastRow();
    bsSet(sh, r, H, { 'Email': email, 'From name': '', 'SMTP host': h[0], 'SMTP port': h[1], 'IMAP host': h[2], 'IMAP port': h[3],
      'Status': 'ACTIVE', 'Daily max': 40, 'Warm-up from': today, 'Warm-up start': 5, 'Warm-up step': 5, 'Warm-up every (days)': 3, 'Total sent': 0 });
  } else {
    bsSet(sh, r, H, { 'Status': 'ACTIVE', 'Last error': '' });
  }
  ui.alert('Saved ' + email + '. Type the name people should see in "From name", then use "Test my inboxes".');
}

function bsAddKey() {
  var ui = SpreadsheetApp.getUi();
  var a = ui.prompt('Save an API key', 'Which key? Type one: TAVILY, GEMINI, AI (any OpenAI-compatible key), GITHUB', ui.ButtonSet.OK_CANCEL);
  if (a.getSelectedButton() !== ui.Button.OK) return;
  var k = a.getResponseText().trim().toUpperCase();
  if (['TAVILY', 'GEMINI', 'AI', 'GITHUB'].indexOf(k) === -1) return ui.alert('Type TAVILY, GEMINI, AI or GITHUB.');
  var b = ui.prompt('Paste the ' + k + ' key', 'Stored privately in this script. Leave empty to delete it.', ui.ButtonSet.OK_CANCEL);
  if (b.getSelectedButton() !== ui.Button.OK) return;
  var v = b.getResponseText().trim(), p = PropertiesService.getScriptProperties();
  if (v) p.setProperty('KEY:' + k, v); else p.deleteProperty('KEY:' + k);
  ui.alert(k + (v ? ' key saved.' : ' key removed.'));
}

function bsConnection() {
  var p = PropertiesService.getScriptProperties(), url = '';
  try { url = ScriptApp.getService().getUrl() || ''; } catch (e) {}
  var html = '<div style="font:14px sans-serif;line-height:1.5"><p><b>SHEET_API_URL</b><br><code style="word-break:break-all">' +
    (url || 'Not deployed yet: Deploy > New deployment > Web app (Execute as: Me, Who has access: Anyone), then open this again.') +
    '</code></p><p><b>SHEET_API_TOKEN</b><br><code>' + (p.getProperty('API_TOKEN') || 'Run "1. Set up this sheet" first') +
    '</code></p><p>Put both into GitHub: your repo > Settings > Secrets and variables > Actions > New repository secret.<br>Keep the token private: anyone with it and the URL can read your contacts.</p></div>';
  SpreadsheetApp.getUi().showModalDialog(HtmlService.createHtmlOutput(html).setWidth(560).setHeight(300), 'Connection details');
}

function bsRecipe() {
  var ui = SpreadsheetApp.getUi(), ss = SpreadsheetApp.getActive();
  var rec = bsRows('Recipes');
  var a = ui.prompt('New campaign', 'Which recipe? ' + rec.map(function (r) { return r['Recipe']; }).join(', '), ui.ButtonSet.OK_CANCEL);
  if (a.getSelectedButton() !== ui.Button.OK) return;
  var pick = rec.filter(function (r) { return String(r['Recipe']).toLowerCase() === a.getResponseText().trim().toLowerCase(); })[0];
  if (!pick) return ui.alert('No recipe with that name.');
  var b = ui.prompt('Campaign name', 'Give this campaign a short unique name (contacts use it in their Campaign column):', ui.ButtonSet.OK_CANCEL);
  if (b.getSelectedButton() !== ui.Button.OK || !b.getResponseText().trim()) return;
  var sh = ss.getSheetByName('Campaigns'), H = bsHead(sh);
  sh.appendRow(BS_TABS['Campaigns'].map(function () { return ''; }));
  bsSet(sh, sh.getLastRow(), H, { 'Campaign': b.getResponseText().trim(), 'Status': 'PAUSE', 'Goal': pick['Goal'], 'Time zone': 'Africa/Johannesburg',
    'Days': 'Mon-Fri', 'Start': "'08:00", 'End': "'17:00", 'Daily limit': 200, 'Subject': pick['Subject'], 'Email 1': pick['Email 1'],
    'Wait 2 (days)': pick['Wait 2 (days)'], 'Email 2': pick['Email 2'], 'Wait 3 (days)': pick['Wait 3 (days)'], 'Email 3': pick['Email 3'],
    'Research (Tavily)': 'FALSE', 'AI line prompt': pick['AI line prompt'], 'Total sent': 0, 'Replies': 0, 'Bounces': 0, 'Stopped': 0 });
  ui.alert('Added as PAUSE. Replace every [bracketed] part with your own words (emails with brackets left in are never sent), add contacts with this campaign name, then set Status to RUN.');
}

function bsRunNow() { bsToast(bsDispatch('tick')); }
function bsTestNow() { bsToast(bsDispatch('test')); }

function bsStart() {
  bsStop(true);
  var m = Number(bsSettings().TICK_MINUTES) || 10;
  m = [1, 5, 10, 15, 30].indexOf(m) > -1 ? m : 10;
  ScriptApp.newTrigger('bsAutoTick').timeBased().everyMinutes(m).create();
  bsToast('Automatic sending is ON: every ' + m + ' minutes, only inside each campaign\'s hours.');
}

function bsStop(quiet) {
  ScriptApp.getProjectTriggers().forEach(function (t) { if (t.getHandlerFunction() === 'bsAutoTick') ScriptApp.deleteTrigger(t); });
  if (quiet !== true) bsToast('Automatic sending is OFF.');
}

/** Timer: starts a run only when some campaign is in its hours and has someone due. */
function bsAutoTick() {
  var S = bsSettings();
  if (bsTrue(S.PAUSE) || String(S.RUNNER || 'github').toLowerCase() !== 'github') return;
  if (!bsDue(new Date(), S, true).length) return;
  bsDispatch('tick');
}

function bsDispatch(mode) {
  var S = bsSettings(), tok = PropertiesService.getScriptProperties().getProperty('KEY:GITHUB');
  if (String(S.RUNNER || 'github').toLowerCase() !== 'github') return 'RUNNER is not github: start the runner on your computer instead.';
  if (!S.GITHUB_REPO || !tok) return 'Add GITHUB_REPO in Settings and save a GITHUB key first.';
  var r = UrlFetchApp.fetch('https://api.github.com/repos/' + S.GITHUB_REPO + '/actions/workflows/send.yml/dispatches', {
    method: 'post', muteHttpExceptions: true, contentType: 'application/json',
    headers: { Authorization: 'Bearer ' + tok, Accept: 'application/vnd.github+json' },
    payload: JSON.stringify({ ref: 'main', inputs: { mode: mode } })
  });
  var ok = r.getResponseCode() === 204;
  if (!ok) bsLog([[new Date(), '', '', '', '', 'RUNNER', 'GitHub said ' + r.getResponseCode() + ': ' + r.getContentText().slice(0, 200)]]);
  return ok ? 'Started (' + mode + '). Results appear in the Log in about a minute.' : 'Could not start the runner: see the Log.';
}

// ---------- the runner's API ----------
function doGet() { return ContentService.createTextOutput('Bulk Sender is installed.'); }

function doPost(e) {
  var out;
  try {
    var body = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    var tok = PropertiesService.getScriptProperties().getProperty('API_TOKEN');
    if (!tok || body.token !== tok) out = { ok: false, error: 'token' };
    else {
      var lock = LockService.getScriptLock(); lock.waitLock(30000);
      try { out = body.action === 'pull' ? bsPull(body) : body.action === 'report' ? bsReport(body) : { ok: false, error: 'action' }; }
      finally { lock.releaseLock(); }
    }
  } catch (err) { out = { ok: false, error: String(err && err.message || err).slice(0, 300) }; }
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}

function bsPull(body) {
  var now = new Date(), S = bsSettings(), props = PropertiesService.getScriptProperties().getProperties();
  var tz = S.TZ || 'Africa/Johannesburg';
  var inboxes = bsRows('Inboxes').filter(function (r) { return r['Email']; }).map(function (r) {
    var em = String(r['Email']).trim().toLowerCase();
    return { row: r._row, email: em, name: r['From name'], smtp_host: r['SMTP host'], smtp_port: r['SMTP port'], imap_host: r['IMAP host'],
      imap_port: r['IMAP port'], status: String(r['Status'] || 'ACTIVE').toUpperCase(), daily_max: r['Daily max'],
      warmup_from: bsIso(r['Warm-up from'], tz), warmup_start: r['Warm-up start'], warmup_step: r['Warm-up step'],
      warmup_every: r['Warm-up every (days)'], campaigns: r['Campaigns'], sent_today: r['Sent today'], sent_date: bsIso(r['Sent date'], tz),
      last_sent: bsIso(r['Last sent'], tz), last_checked: bsIso(r['Last checked'], tz), password: props['PW:' + em] || '' };
  });
  var keys = { tavily: props['KEY:TAVILY'] || '', gemini: props['KEY:GEMINI'] || '', ai: props['KEY:AI'] || '' };
  var supp = bsRows('Suppression').map(function (r) { return String(r['Email or domain']).trim().toLowerCase(); }).filter(String);
  var due = body.mode === 'test' ? [] : bsDue(now, S, false);
  var camps = bsCampaigns(tz);
  // lock what we hand out for 15 minutes so two runs never email the same person
  if (due.length) {
    var sh = SpreadsheetApp.getActive().getSheetByName('Contacts'), H = bsHead(sh), until = new Date(now.getTime() + 15 * 60000);
    due.forEach(function (c) { sh.getRange(c.row, H['Locked until'] + 1).setValue(until); });
  }
  return { ok: true, now: bsIso(now, tz), settings: S, keys: keys, inboxes: inboxes, campaigns: camps, contacts: due, suppress: supp };
}

function bsReport(body) {
  var ss = SpreadsheetApp.getActive(), S = bsSettings(), tz = S.TZ || 'Africa/Johannesburg', now = new Date();
  var csh = ss.getSheetByName('Contacts'), CH = bsHead(csh), cdata = csh.getDataRange().getValues();
  var camps = {}; bsCampaigns(tz).forEach(function (c) { camps[c.name] = c; });
  var byKey = {}, byEmail = {};
  for (var i = 1; i < cdata.length; i++) {
    var em = String(cdata[i][CH['Email']]).trim().toLowerCase();
    byKey[em + '|' + String(cdata[i][CH['Campaign']]).trim()] = i + 1;
    (byEmail[em] = byEmail[em] || []).push(i + 1);
  }
  var cell = function (r, h) { return cdata[r - 1][CH[h]]; };
  var put = function (r, obj) { bsSet(csh, r, CH, obj); Object.keys(obj).forEach(function (h) { cdata[r - 1][CH[h]] = obj[h]; }); };
  var logs = [], supp = [], ibInc = {}, cInc = {};
  var bump = function (o, k, f) { o[k] = o[k] || { sent: 0, replies: 0, bounces: 0, stops: 0, last: null }; o[k][f]++; return o[k]; };

  (body.results || []).forEach(function (r) {
    var row = byKey[String(r.email).toLowerCase() + '|' + r.campaign] || 0;
    if (!row) return;
    var step = Number(r.step) || 0, c = camps[r.campaign], n = c ? c.steps.length : 1;
    if (r.kind === 'SENT') {
      var upd = { 'Status': step + 1 >= n ? 'DONE' : 'SENT', 'Step': step + 1, 'Last sent': now, 'Sent from': r.inbox, 'Locked until': '', 'Note': '' };
      if (step === 0) { upd['Message ID'] = r.message_id || ''; upd['Subject sent'] = r.subject || ''; upd['AI line'] = r.ai_line || ''; }
      put(row, upd);
      bump(ibInc, String(r.inbox).toLowerCase(), 'sent').last = now; bump(cInc, r.campaign, 'sent');
      logs.push([now, r.campaign, r.email, r.inbox, step + 1, 'SENT', r.subject]);
    } else if (r.kind === 'DRY') {
      put(row, { 'Locked until': '', 'AI line': r.ai_line || cell(row, 'AI line') });
      logs.push([now, r.campaign, r.email, r.inbox, step + 1, 'DRY RUN (not sent)', r.subject + '\n\n' + (r.preview || '')]);
    } else if (r.kind === 'SKIP') {
      put(row, { 'Status': 'SKIPPED', 'Note': r.error, 'Locked until': '' });
      logs.push([now, r.campaign, r.email, '', step + 1, 'SKIPPED', r.error]);
    } else if (r.kind === 'BOUNCE') {
      put(row, { 'Status': 'BOUNCED', 'Note': r.error, 'Locked until': '' });
      supp.push([r.email, 'Bounced: ' + String(r.error).slice(0, 80), now]); bump(cInc, r.campaign, 'bounces');
      logs.push([now, r.campaign, r.email, r.inbox, step + 1, 'BOUNCED', r.error]);
    } else {
      var tries = (String(cell(row, 'Note')).match(/^Error x(\d+)/) || [0, 0])[1] * 1 + 1;
      put(row, { 'Note': 'Error x' + tries + ': ' + String(r.error).slice(0, 150), 'Locked until': '', 'Status': (r.fatal || tries >= 3) ? 'ERROR' : cell(row, 'Status') });
      logs.push([now, r.campaign, r.email, r.inbox, step + 1, 'ERROR', r.error]);
    }
  });

  (body.events || []).forEach(function (ev) {
    var rows = byEmail[String(ev.email).toLowerCase()] || [];
    var hit = false;
    rows.forEach(function (row) {
      var st = String(cell(row, 'Status')).toUpperCase();
      if (['SENT', 'DONE'].indexOf(st) === -1) return;
      if (String(cell(row, 'Sent from')).toLowerCase() !== String(ev.inbox).toLowerCase() && ev.type === 'reply') return;
      hit = true;
      var label = ev.type === 'bounce' ? 'BOUNCED' : ev.type === 'stop' ? 'STOPPED' : 'REPLIED';
      put(row, { 'Status': label, 'Note': String(ev.detail || '').slice(0, 150) });
      bump(cInc, String(cell(row, 'Campaign')), ev.type === 'bounce' ? 'bounces' : ev.type === 'stop' ? 'stops' : 'replies');
      logs.push([now, cell(row, 'Campaign'), ev.email, ev.inbox, cell(row, 'Step'), label, ev.detail || '']);
    });
    if (hit && ev.type !== 'reply') supp.push([ev.email, ev.type === 'bounce' ? 'Bounced' : 'Asked to stop', now]);
  });

  (body.release || []).forEach(function (row) { if (row > 1 && row <= cdata.length && cdata[row - 1][CH['Locked until']]) put(row, { 'Locked until': '' }); });

  // inbox counters and health
  var ish = ss.getSheetByName('Inboxes'), IH = bsHead(ish), idata = ish.getDataRange().getValues(), today = Utilities.formatDate(now, tz, 'yyyy-MM-dd');
  var ireps = {}; (body.inboxes || []).forEach(function (x) { ireps[String(x.email).toLowerCase()] = x; });
  for (var k = 1; k < idata.length; k++) {
    var em2 = String(idata[k][IH['Email']]).trim().toLowerCase(), upd2 = {}, inc = ibInc[em2], rep = ireps[em2];
    if (inc) {
      var same = bsIso(idata[k][IH['Sent date']], tz).slice(0, 10) === today;
      upd2['Sent today'] = (same ? Number(idata[k][IH['Sent today']]) || 0 : 0) + inc.sent;
      upd2['Sent date'] = "'" + today; upd2['Last sent'] = inc.last; upd2['Total sent'] = (Number(idata[k][IH['Total sent']]) || 0) + inc.sent;
    }
    if (rep) {
      if (rep.checked) upd2['Last checked'] = new Date(rep.checked);
      if (rep.tested || rep.error !== undefined) upd2['Last error'] = rep.error ? String(rep.error).slice(0, 200) : (rep.tested ? 'OK, tested ' + Utilities.formatDate(now, tz, 'd MMM HH:mm') : idata[k][IH['Last error']]);
      if (rep.status) upd2['Status'] = rep.status;
      if (rep.limit_hit) { upd2['Sent today'] = 9999; upd2['Sent date'] = "'" + today; }   // provider said stop: rest for today
    }
    if (Object.keys(upd2).length) bsSet(ish, k + 1, IH, upd2);
  }

  // campaign counters
  var csh2 = ss.getSheetByName('Campaigns'), PH = bsHead(csh2), pdata = csh2.getDataRange().getValues();
  for (var j = 1; j < pdata.length; j++) {
    var name = String(pdata[j][PH['Campaign']]).trim(), ci = cInc[name];
    if (!ci) continue;
    var ctz = pdata[j][PH['Time zone']] || tz, ctoday = Utilities.formatDate(now, ctz, 'yyyy-MM-dd');
    var same2 = bsIso(pdata[j][PH['Sent date']], ctz).slice(0, 10) === ctoday, u = {};
    if (ci.sent) { u['Sent today'] = (same2 ? Number(pdata[j][PH['Sent today']]) || 0 : 0) + ci.sent; u['Sent date'] = "'" + ctoday; u['Total sent'] = (Number(pdata[j][PH['Total sent']]) || 0) + ci.sent; }
    if (ci.replies) u['Replies'] = (Number(pdata[j][PH['Replies']]) || 0) + ci.replies;
    if (ci.bounces) u['Bounces'] = (Number(pdata[j][PH['Bounces']]) || 0) + ci.bounces;
    if (ci.stops) u['Stopped'] = (Number(pdata[j][PH['Stopped']]) || 0) + ci.stops;
    bsSet(csh2, j + 1, PH, u);
  }

  (body.campaign_errors || []).forEach(function (ce) {
    for (var q = 1; q < pdata.length; q++) if (String(pdata[q][PH['Campaign']]).trim() === ce.name) bsSet(csh2, q + 1, PH, { 'Status': 'CHECK TEMPLATE' });
    logs.push([now, ce.name, '', '', '', 'CAMPAIGN HELD', ce.error + ' Fix it, then set Status back to RUN.']);
  });
  if (supp.length) { var ssh = ss.getSheetByName('Suppression'); ssh.getRange(ssh.getLastRow() + 1, 1, supp.length, 3).setValues(supp); }
  if (logs.length) bsLog(logs);
  return { ok: true, logged: logs.length };
}

// ---------- helpers ----------
function bsCampaigns(tz) {
  return bsRows('Campaigns').filter(function (r) { return String(r['Campaign']).trim(); }).map(function (r) {
    var steps = [];
    if (String(r['Email 1']).trim()) steps.push({ body: r['Email 1'], wait: 0 });
    if (String(r['Email 2']).trim()) steps.push({ body: r['Email 2'], wait: Number(r['Wait 2 (days)']) || 3 });
    if (String(r['Email 3']).trim() && steps.length === 2) steps.push({ body: r['Email 3'], wait: Number(r['Wait 3 (days)']) || 4 });
    var ctz = String(r['Time zone'] || '').trim() || tz;
    return { row: r._row, name: String(r['Campaign']).trim(), status: String(r['Status']).trim().toUpperCase(), goal: r['Goal'], tz: ctz,
      days: r['Days'], start: bsClock(r._d['Start']), end: bsClock(r._d['End']), daily_limit: r['Daily limit'], inboxes: r['Inboxes'],
      subject: r['Subject'], steps: steps, research: r['Research (Tavily)'], ai_prompt: r['AI line prompt'], sent_today: r['Sent today'],
      sent_date: bsIso(r['Sent date'], ctz) };
  });
}

/** Contacts someone could email right now: new ones and follow-ups that are due, for campaigns on RUN and inside their hours. */
function bsDue(now, S, justCheck) {
  var tz = S.TZ || 'Africa/Johannesburg', camps = {};
  bsCampaigns(tz).forEach(function (c) { if (c.status === 'RUN' && c.steps.length && bsInHours(c, now)) camps[c.name] = c; });
  if (!Object.keys(camps).length) return [];
  var sh = SpreadsheetApp.getActive().getSheetByName('Contacts'), data = sh.getDataRange().getValues(), H = bsHead(sh);
  var max = (Number(S.MAX_PER_TICK) || 60) * 3, follow = [], fresh = [], heads = data[0].map(String);
  for (var i = 1; i < data.length; i++) {
    var d = data[i], c = camps[String(d[H['Campaign']]).trim()];
    if (!c || !String(d[H['Email']]).trim()) continue;
    var lk = d[H['Locked until']];
    if (lk instanceof Date && lk > now) continue;
    var st = String(d[H['Status']]).trim().toUpperCase(), step = Number(d[H['Step']]) || 0, last = d[H['Last sent']];
    var isNew = st === '' && step === 0;
    var isFollow = st === 'SENT' && step < c.steps.length && last instanceof Date && now - last >= c.steps[step].wait * 864e5;
    if (!isNew && !isFollow) continue;
    if (justCheck) return [1];
    var o = { row: i + 1 };
    heads.forEach(function (h, j) { if (h && h !== 'Locked until' && h !== 'Note') o[bsKey(h)] = d[j] instanceof Date ? bsIso(d[j], tz) : d[j]; });
    (isFollow ? follow : fresh).push(o);
    if (follow.length + fresh.length >= max * 2) break;
  }
  return follow.concat(fresh).slice(0, max);
}

function bsInHours(c, now) {
  var dow = Number(Utilities.formatDate(now, c.tz, 'u')) - 1, hm = Utilities.formatDate(now, c.tz, 'HH:mm');
  var days = bsDays(c.days || 'Mon-Fri');
  return days.indexOf(dow) > -1 && hm >= (c.start || '08:00') && hm < (c.end || '17:00');
}

function bsDays(s) {
  var D = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'], out = [];
  s = String(s).toLowerCase().replace(/\s/g, '');
  if (/^(every|all|daily|everyday|mon-sun)$/.test(s)) return [0, 1, 2, 3, 4, 5, 6];
  s.split(',').forEach(function (p) {
    if (!p) return;
    var ab = p.split('-'), a = D.indexOf(ab[0].slice(0, 3)), b = ab.length > 1 ? D.indexOf(ab[1].slice(0, 3)) : a;
    if (a < 0 || b < 0) return;
    for (var i = a; ; i = (i + 1) % 7) { out.push(i); if (i === b) break; }
  });
  return out;
}

function bsClock(v) {   // reads what the cell shows, so typed times like 08:00 work whatever the sheet's time zone
  var m = String(v || '').match(/(\d{1,2}):(\d{2})/);
  if (m) return ('0' + m[1]).slice(-2) + ':' + m[2];
  var n = Number(v);
  return isNaN(n) || v === '' ? '' : ('0' + Math.floor(n)).slice(-2) + ':00';
}

function bsIso(v, tz) {
  if (v instanceof Date) return Utilities.formatDate(v, tz || 'UTC', "yyyy-MM-dd'T'HH:mm:ssXXX");
  return String(v || '').replace(/^'/, '');
}

function bsSettings() {
  var sh = SpreadsheetApp.getActive().getSheetByName('Settings'), out = {};
  if (!sh || sh.getLastRow() < 2) return out;
  sh.getRange(2, 1, sh.getLastRow() - 1, 2).getValues().forEach(function (r) { if (r[0]) out[String(r[0]).trim()] = String(r[1]).trim(); });
  return out;
}

function bsHead(sh) {
  var h = {}; sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].forEach(function (x, i) { if (x) h[String(x).trim()] = i; });
  return h;
}

function bsRows(name) {
  var sh = SpreadsheetApp.getActive().getSheetByName(name);
  if (!sh || sh.getLastRow() < 2) return [];
  var rg = sh.getDataRange(), d = rg.getValues(), disp = rg.getDisplayValues(), h = d[0].map(String);
  return d.slice(1).map(function (r, i) { var o = { _row: i + 2, _d: {} }; h.forEach(function (k, j) { o[k] = r[j]; o._d[k] = disp[i + 1][j]; }); return o; });
}

function bsSet(sh, row, H, obj) {
  Object.keys(obj).forEach(function (k) { if (k in H) sh.getRange(row, H[k] + 1).setValue(obj[k]); });
}

function bsLog(rows) {
  var sh = SpreadsheetApp.getActive().getSheetByName('Log');
  sh.getRange(sh.getLastRow() + 1, 1, rows.length, 7).setValues(rows.map(function (r) { return r.map(function (x) { return typeof x === 'string' ? x.slice(0, 2000) : x; }); }));
  if (sh.getLastRow() > 20000) sh.deleteRows(2, 5000);
}

function bsKey(h) { return String(h).trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, ''); }
function bsTrue(v) { return /^(true|yes|y|1|on)$/i.test(String(v).trim()); }
function bsToast(m) { try { SpreadsheetApp.getActive().toast(m, 'Bulk Sender', 8); } catch (e) {} }
