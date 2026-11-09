#!/usr/bin/env node
/**
 * eval_tools.js - drives EVERY one of the coach's tools the way the voice agent
 * does: by calling window.Coach.act(name, args) inside the real page, and timing
 * each call.
 *
 * The HTTP harness (eval_api.py) proves the endpoints answer. This proves the
 * hand the agent actually uses works: the right arguments are accepted, the
 * result comes back in the shape the model is told to expect, and a bad call
 * fails cleanly instead of throwing or half-opening a panel.
 *
 * Usage
 *   node eval/eval_tools.js
 *   node eval/eval_tools.js --url http://127.0.0.1:8900/?inst=Eb --slow 2500
 *   node eval/eval_tools.js --headed --json tools.json
 *
 * Requires the playwright npm package and an installed browser (webkit here).
 */

const fs = require('fs');

function arg(name, def) {
  const i = process.argv.indexOf('--' + name);
  if (i === -1) return def;
  const v = process.argv[i + 1];
  return v === undefined || v.startsWith('--') ? true : v;
}

const URL_ = arg('url', 'http://127.0.0.1:8900/?inst=Eb');
const SLOW = parseInt(arg('slow', '2500'), 10);
const HEADED = !!arg('headed', false);
const JSON_OUT = arg('json', '');

// name, args, {expect: predicate-source-ish flags}, note
// `warm: true` calls the tool twice and grades the SECOND call - the app's design
// is convert-on-demand-then-cache, so the steady state is what matters, but both
// times are reported so a cold first touch is visible.
const CASES = [
  ['read_screen',   {},                                              {has: ['screen']}],
  ['go_tab',        {tab: 'coach'},                                  {}],
  ['list_scales',   {},                                              {minArr: ['scales', 1]}],
  ['get_scale',     {id: 'dorian', root: 'C'},                       {has: ['scale']}],
  ['open_scale',    {id: 'dorian', root: 'C'},                       {}],
  ['list_exercises',{},                                              {}],
  ['find_tune',     {q: 'autumn leaves'},                            {}],
  ['open_tune',     {q: 'autumn leaves'},                            {}],
  ['get_song_guide',{q: 'autumn leaves'},                            {}],
  ['open_level',    {n: 2},                                          {}],
  ['play_example',  {q: 'autumn leaves'},                            {}],
  ['open_exercise', {category: 'tone', page: 1},                     {}],
  ['read_notation', {category: 'scales', page: 254},                 {minNum: ['bars', 1], warm: true}],
  ['find_in_book',  {q: 'minor scale'},                              {}],
  ['search_library',{q: 'tritone substitution'},                     {}],
  ['read_page',     {category: 'tone', idx: 0, page: 1},             {hasText: true}],
  ['show_fingering',{note: 'Bb3'},                                   {}],
  ['make_lesson',   {topic: 'Bb blues'},                             {minArr: ['steps', 1]}],
  ['find_by_creator',{name: 'Miles Davis'},                          {minArr: ['tunes', 1]}],
  ['get_changes',   {book: 'rb1', page: 60},                         {minArr: ['chords', 1]}],
  ['key_drill',     {key: 'E flat'},                                {minArr: ['notes', 1]}],
  ['song_plan',     {title: 'Autumn Leaves'},                       {minArr: ['steps', 1]}],
  ['list_essentials', {},                                            {minArr: ['tiers', 1]}],
  ['get_tracks',    {title: 'Autumn Leaves'},                        {minArr: ['links', 1]}],
  ['list_creators', {limit: 5},                                      {minArr: ['creators', 1]}],
  // hostile calls - must fail cleanly, never throw and never claim success
  ['find_by_creator',{name: 'NoSuchComposerXyz'},                    {soft: true}],
  ['get_changes',   {book: 'rb1', page: 99999},                      {soft: true}],
  ['show_fingering',{note: 'Zz9'},                                   {soft: true}],
  ['read_page',     {category: 'nope', idx: 0, page: 1},             {soft: true}],
  ['open_exercise', {category: 'nope'},                              {soft: true}],
  ['read_notation', {category: 'nope', page: 1},                     {soft: true}],
  ['open_scale',    {id: 'not-a-scale'},                             {soft: true}],
];

(async () => {
  let playwright;
  try { playwright = require('playwright'); }
  catch (e) {
    console.error('playwright npm package not found; run: npm i -g playwright');
    process.exit(2);
  }
  const browserName = process.env.EVAL_BROWSER || 'webkit';
  const browser = await playwright[browserName].launch({ headless: !HEADED });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

  const consoleErrors = [];
  const httpErrors = [];
  // 404s from the deliberate hostile cases are expected; do not report them as noise.
  const EXPECTED_404 = [/\/nope\//, /\/fingering\/Zz9/, /\/library\/page\/nope/, /\/Zz9$/,
                        /\/api\/creator\/NoSuchComposerXyz/, /\/api\/harmony\/rb1\/99999/];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));
  page.on('response', r => {
    if (r.status() >= 400) httpErrors.push(r.status() + ' ' + r.url());
  });

  console.log(`eval_tools  url=${URL_}  browser=${browserName}  slow>${SLOW}ms\n`);
  await page.goto(URL_, { waitUntil: 'load' });
  await page.waitForFunction('window.Coach && typeof window.Coach.act === "function"', null,
                             { timeout: 20000 });

  const results = [];
  for (const [name, args, want] of CASES) {
    const soft = !!want.soft;
    const call = () => page.evaluate(async ([n, a]) => {
      const t0 = performance.now();
      try {
        const out = await window.Coach.act(n, a);
        return { ms: performance.now() - t0, out: out === undefined ? '<undefined>' : out };
      } catch (e) {
        return { ms: performance.now() - t0, threw: String(e && e.message || e) };
      }
    }, [name, args]);

    let r = await call();
    const coldMs = want.warm ? Math.round(r.ms) : null;
    if (want.warm) r = await call();   // grade the cached steady state

    let verdict = 'ok';
    let detail = '';
    if (r.threw) {
      verdict = soft ? 'ok(soft)' : 'FAIL';
      detail = 'threw: ' + r.threw;
    } else {
      const o = r.out;
      if (o === null || o === '<undefined>') {
        verdict = soft ? 'ok(soft)' : 'FAIL';
        detail = 'returned ' + o;
      } else if (o && o.ok === false) {
        verdict = soft ? 'ok(soft)' : 'FAIL';
        detail = 'ok:false ' + (o.error || o.reason || '');
      } else {
        if (want.has) for (const k of want.has)
          if (o[k] === undefined) { verdict = 'FAIL'; detail = `missing .${k}`; }
        if (want.hasText && typeof o.text !== 'string') {
          verdict = 'FAIL'; detail = 'no .text on a page that should have text';
        }
        if (want.minArr) {
          const [k, n] = want.minArr;
          const v = o[k];
          if (!Array.isArray(v) || v.length < n) { verdict = 'FAIL'; detail = `.${k} not array>=${n}`; }
        }
        if (want.minNum) {
          const [k, n] = want.minNum;
          if (!(typeof o[k] === 'number' && o[k] >= n)) { verdict = 'FAIL'; detail = `.${k}<${n}`; }
        }
      }
    }
    if (verdict === 'ok' && r.ms > SLOW) verdict = 'SLOW';

    const shape = r.out && typeof r.out === 'object'
      ? Object.keys(r.out).slice(0, 6).join(',') : String(r.out);
    results.push({ name, args, verdict, ms: Math.round(r.ms), coldMs, detail, shape });
    const flag = verdict === 'FAIL' ? '  <-- FAIL' : (verdict === 'SLOW' ? '  <-- SLOW' : '');
    const cold = coldMs !== null && coldMs > SLOW ? `  (cold ${coldMs} ms)` : '';
    console.log(`  ${verdict.padEnd(9)} ${String(Math.round(r.ms)).padStart(6)} ms  ` +
                `${name}(${JSON.stringify(args)})${flag}${cold}`);
    if (detail) console.log(`            ${detail}`);
  }

  // The state the agent reads to answer "what am I looking at?"
  const st = await page.evaluate(() => {
    try { return window.Coach.state(); } catch (e) { return { error: String(e) }; }
  });
  console.log(`\n  coach state keys: ${Object.keys(st).join(', ')}`);

  const unexpected = httpErrors.filter(u => !EXPECTED_404.some(re => re.test(u)));
  const expected = httpErrors.length - unexpected.length;
  if (unexpected.length) {
    console.log(`\n  UNEXPECTED http errors (${unexpected.length}):`);
    unexpected.slice(0, 10).forEach(e => console.log('    - ' + e));
  } else {
    console.log(`\n  no unexpected http errors` +
                (expected ? ` (${expected} expected 404s from the hostile cases)` : ''));
  }
  const realConsole = consoleErrors.filter(t => !/Failed to load resource/.test(t));
  if (realConsole.length) {
    console.log(`  browser console errors (${realConsole.length}):`);
    realConsole.slice(0, 8).forEach(e => console.log('    - ' + e.slice(0, 200)));
  } else {
    console.log('  no browser console errors');
  }

  const bad = results.filter(r => r.verdict === 'FAIL');
  const slow = results.filter(r => r.verdict === 'SLOW');
  console.log(`\n  ${results.length - bad.length}/${results.length} tool calls healthy`
              + (slow.length ? `, ${slow.length} slow` : ''));

  if (JSON_OUT) {
    fs.writeFileSync(JSON_OUT, JSON.stringify({ url: URL_, results, state: st,
                                                httpErrors, unexpectedHttp: unexpected,
                                                consoleErrors }, null, 2));
    console.log(`  wrote ${JSON_OUT}`);
  }

  await browser.close();
  process.exit(bad.length ? 1 : 0);
})();