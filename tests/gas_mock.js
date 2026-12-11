// Runs the real apps_script/Code.gs against an in-memory spreadsheet and serves doPost on localhost,
// so the Python runner can be tested end to end. Usage: node gas_mock.js <port> <statefile.json>
const fs = require('fs'), http = require('http'), vm = require('vm'), crypto = require('crypto');
const port = +process.argv[2], stateFile = process.argv[3];

function load() { return fs.existsSync(stateFile) ? JSON.parse(fs.readFileSync(stateFile, 'utf8'), (k, v) => (typeof v === 'string' && v.startsWith('D:') ? new Date(v.slice(2)) : v)) : { sheets: {}, props: {} }; }
function save(st) { fs.writeFileSync(stateFile, JSON.stringify(st, (k, v) => v, 1).replace(/"(\d{4}-\d\d-\d\dT[^"]+Z)"/g, '"D:$1"')); }
let st = load();

function sheet(name) {
  const g = () => st.sheets[name];
  const lastRow = () => g().length, lastCol = () => Math.max(0, ...g().map(r => r.length));
  const cellv = v => (typeof v === 'string' && v.startsWith("'") ? v.slice(1) : v);
  const range = (r, c, nr = 1, nc = 1) => ({
    getValues: () => Array.from({ length: nr }, (_, i) => Array.from({ length: nc }, (_, j) => { const row = g()[r - 1 + i] || []; const v = row[c - 1 + j]; return v === undefined || v === null ? '' : v; })),
    getDisplayValues() { return this.getValues().map(r => r.map(v => v instanceof Date ? v.toISOString() : String(v))); },
    setValues: vals => vals.forEach((row, i) => row.forEach((v, j) => { const R = r - 1 + i; while (g().length <= R) g().push([]); g()[R][c - 1 + j] = cellv(v); })),
    setValue(v) { this.setValues([[v]]); },
  });
  return {
    getName: () => name, getLastRow: lastRow, getLastColumn: lastCol, getRange: range,
    getDataRange: () => range(1, 1, Math.max(1, lastRow()), Math.max(1, lastCol())),
    appendRow: row => g().push(row.map(cellv)), setFrozenRows() {}, deleteRows: (a, n) => g().splice(a - 1, n),
  };
}
const fmtParts = (d, tz) => Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', weekday: 'short', hourCycle: 'h23', timeZoneName: 'longOffset' }).formatToParts(d).map(p => [p.type, p.value]));
const ctx = {
  SpreadsheetApp: { getActive: () => ({ getSheetByName: n => (st.sheets[n] ? sheet(n) : null), insertSheet: n => { st.sheets[n] = []; return sheet(n); }, toast() {}, getSpreadsheetTimeZone: () => 'Africa/Johannesburg' }) },
  PropertiesService: { getScriptProperties: () => ({ getProperty: k => st.props[k] || null, setProperty: (k, v) => (st.props[k] = v), deleteProperty: k => delete st.props[k], getProperties: () => ({ ...st.props }) }) },
  LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
  ContentService: { MimeType: { JSON: 'json' }, createTextOutput: t => ({ text: t, setMimeType() { return this; } }) },
  Utilities: {
    getUuid: () => crypto.randomUUID(),
    formatDate(d, tz, f) {
      const p = fmtParts(d, tz), off = (p.timeZoneName.replace('GMT', '') || '+00:00');
      const dow = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].indexOf(p.weekday) + 1;
      const M = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+p.month - 1];
      return f.replace("'T'", 'T').replace('yyyy', p.year).replace('MMM', M).replace('MM', p.month).replace('dd', p.day).replace(/\bd\b/, String(+p.day))
        .replace('HH', p.hour).replace('mm', p.minute).replace('ss', p.second).replace('XXX', off).replace(/^u$/, String(dow));
    },
  },
  ScriptApp: { getService: () => ({ getUrl: () => 'http://localhost:' + port }), getProjectTriggers: () => [], newTrigger() {} },
  UrlFetchApp: { fetch: () => ({ getResponseCode: () => 204, getContentText: () => '' }) },
  console, Date, JSON, Math, String, Number, Object, Array, RegExp,
};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(__dirname + '/../apps_script/Code.gs', 'utf8'), ctx);
// expose for tests: node gas_mock.js setup <statefile>
if (process.argv[2] === 'call') {
  st = load(); const fn = process.argv[4]; const r = ctx[fn](...(JSON.parse(process.argv[5] || '[]'))); save(st); console.log(JSON.stringify(r === undefined ? null : r)); process.exit(0);
}
http.createServer((req, res) => {
  let b = ''; req.on('data', c => (b += c)); req.on('end', () => {
    st = load(); const out = ctx.doPost({ postData: { contents: b } }); save(st);
    res.writeHead(200, { 'Content-Type': 'application/json' }); res.end(out.text);
  });
}).listen(port, () => console.log('mock sheet on', port));
