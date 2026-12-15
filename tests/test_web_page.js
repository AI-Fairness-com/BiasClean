// BiasClean R22b (D20): the web page shows only what the run produced.
// Runs the page's own script (templates/biasclean_v3_render.html) in node,
// with a stub document and fetch, and submits the form once for a Legacy
// response and once for an Audit-First response, as biasclean_server.py
// returns them. Each run must raise no error and show none of the sample
// values the page used to invent (0.099, 24.8, 101.3, YELLOW in Legacy).
//
// Run from the repo folder:   node tests/test_web_page.js
// Exit code 0 when every check passes, 1 otherwise. Needs node 18 or later;
// no packages.
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const html = fs.readFileSync(path.join(__dirname, '..', 'templates', 'biasclean_v3_render.html'), 'utf8');
const scripts = [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].map(m => m[1]).filter(s => s.trim());

function makeElement(id, values) {
  const store = { id, listeners: {}, style: {}, innerHTML: '', textContent: '',
                  value: values[id] !== undefined ? values[id] : '',
                  files: [{ name: 'data.csv', size: 1000 }],
                  options: [{ text: 'Justice' }], selectedIndex: 0, disabled: false,
                  classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} } };
  return new Proxy(store, {
    get(t, k) {
      if (k in t) return t[k];
      if (k === 'addEventListener') return (ev, cb) => { (t.listeners[ev] = t.listeners[ev] || []).push(cb); };
      if (k === 'querySelector') return () => makeElement('child', values);
      if (k === 'querySelectorAll') return () => [];
      return () => undefined;   // appendChild, scrollIntoView, reset, ...
    },
    set(t, k, v) { t[k] = v; return true; },
  });
}

async function submitOnce(mode, serverResponse) {
  const values = { targetColumn: 'outcome', domainSelect: 'justice' };
  const elements = {};
  const docListeners = {};
  const errors = [];
  const byId = id => (elements[id] = elements[id] || makeElement(id, values));
  const document = {
    getElementById: byId,
    querySelector: sel => (sel.includes('name="mode"') ? { value: mode } : byId('q:' + sel)),
    querySelectorAll: () => [],
    createElement: tag => makeElement('new:' + tag, values),
    addEventListener: (ev, cb) => { (docListeners[ev] = docListeners[ev] || []).push(cb); },
    body: makeElement('body', values),
  };
  const sandbox = {
    document, window: {}, FormData: class { append() {} },
    fetch: async () => ({ ok: true, json: async () => serverResponse }),
    console: { log() {}, warn() {}, error: (...a) => errors.push(a.map(String).join(' ')) },
    setTimeout: () => 0, clearTimeout() {}, alert() {},
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  for (const s of scripts) vm.runInContext(s, sandbox);
  for (const cb of docListeners.DOMContentLoaded || []) cb();
  const form = Object.values(elements).find(e => (e.listeners.submit || []).length);
  if (!form) throw new Error('no submit handler found on the page');
  await form.listeners.submit[0]({ preventDefault() {} });
  const shown = Object.values(elements).map(e => `${e.innerHTML} ${e.textContent}`).join(' ');
  return { errors, shown };
}

const legacy = { success: true, mode: 'legacy', run_id: 'r1', timestamp: 't', pipeline_version: '3.11.9',
                 bias_reduction: '56.2', significant_biases: '2',
                 files: { corrected: 'corrected_dataset.csv', report: 'report.pdf', audit_trail: 'audit_trail.json' } };
const auditFirst = Object.assign({}, legacy, { mode: 'audit_first', audit_status: 'GREEN', audit_score: 0.0412,
                 bias_score: 0.0412, vulnerable_groups: 1, recommendation: 'PROCEED WITH MITIGATION' });

let failures = 0;
function check(name, ok, detail) {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${ok ? '' : ': ' + detail}`);
  if (!ok) failures += 1;
}

(async () => {
  for (const [label, mode, resp] of [['Legacy', 'legacy', legacy], ['Audit-First', 'audit_first', auditFirst]]) {
    const { errors, shown } = await submitOnce(mode, resp);
    check(`R22b ${label}: no error`, errors.length === 0, errors.join(' | '));
    for (const sample of ['0.099', '24.8', '101.3', 'REVIEW REQUIRED']) {
      check(`R22b ${label}: sample value ${sample} not shown`, !shown.includes(sample), 'shown');
    }
    check(`R22b ${label}: run's own value shown`, shown.includes('56.2'), 'bias reduction 56.2 missing');
    check(`R22b ${label}: version shown from the server`, shown.includes('3.11.9'), '3.11.9 missing');
    if (mode === 'legacy') {
      check('R22b Legacy: no audit status shown', !/YELLOW|GREEN|RED/.test(shown), 'an audit status is shown');
    }
  }
  console.log(failures ? `FAILED (${failures})` : 'OK');
  process.exit(failures ? 1 : 0);
})().catch(e => { console.log('FAIL harness:', e.message); process.exit(1); });
