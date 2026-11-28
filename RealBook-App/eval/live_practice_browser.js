#!/usr/bin/env node
/** Synthetic browser integration. Run against an isolated local RealBook server. */
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const endpoint = new URL(process.argv[2]);
assert.equal(endpoint.hostname, '127.0.0.1', 'Use a disposable loopback RealBook server.');

async function prepareDrill(page) {
  const reply = await page.evaluate(() => window.Coach.act('run_drill', {drill: {
    title: 'Synthetic live pitch integration', tempo: 120, beats: 4, bars: 1,
    count_in: 0, click: false, pass_streak: 1, max_tries: 1,
    targets: [{bar: 1, beat: 1, note: 'C5'}, {bar: 1, beat: 3, note: 'C5'}],
  }}));
  assert.equal(reply.ok, true, JSON.stringify(reply));
  await page.locator('#dr-go').click();
  await page.waitForFunction(() => document.querySelector('#dr-st')?.textContent.startsWith('Recording'));
}

async function main() {
  const browser = await chromium.launch({args: [
    '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
  ]});
  try {
    const page = await browser.newPage();
    // Blocks outbound network traffic, including dispatch to the optional remote audition model.
    await page.route('**/*', async route => {
      const url = new URL(route.request().url());
      if (url.origin !== endpoint.origin) return route.abort();
      if (url.pathname === '/api/audition/judge') {
        return route.fulfill({status: 503, json: {detail: 'External audition disabled in synthetic test.'}});
      }
      return route.continue();
    });
    let uploads = 0;
    page.on('request', request => {
      if (new URL(request.url()).pathname === '/api/solo/start') uploads += 1;
    });
    await page.goto(endpoint.href);
    const dismissImport = page.getByRole('button', {name: 'Not now', exact: true});
    if (await dismissImport.waitFor({timeout: 1500}).then(() => true, () => false)) await dismissImport.click();
    await page.getByRole('button', {name: 'Coach', exact: true}).click();
    await page.getByRole('combobox', {name: 'Instrument', exact: true}).selectOption('alto_sax');
    await page.getByRole('button', {name: 'Start lesson', exact: true}).waitFor();

    await page.evaluate(() => {
      // Deliver clear, fresh frame timestamps throughout one sustained concert Eb4.
      // Recording itself still uses getUserMedia and the native MediaRecorder.
      window.Tuner.monitor = async (stream, {onDetection}) => {
        window.practiceTestTrack = stream.getAudioTracks()[0];
        const timer = setInterval(() => {
          onDetection({midi: 63, cents: 0, hz: 311.1}, performance.now());
        }, 20);
        return {stop: () => clearInterval(timer)};
      };
    });

    const requestPending = page.waitForRequest(request => new URL(request.url()).pathname === '/api/solo/start');
    await prepareDrill(page);
    const cue = page.getByText('Matched C5 at bar 1, beat 1 · 1 of 2 provisional pitch matches');
    await cue.waitFor();
    assert.match(await page.locator('#dr-live').innerText(), /^C5 written · in tune$/);
    assert.equal(uploads, 0, 'The cue must appear before the recording is submitted');

    const request = await requestPending;
    const wav = request.postDataBuffer();
    assert(wav.length > 44 && wav.subarray(0, 4).toString() === 'RIFF');
    const meta = JSON.parse(decodeURIComponent(request.headers()['x-solo-meta']));
    assert.equal(meta.learner_instrument, 'alto_sax');
    const live = meta.live_practice;
    const hit = live.observations[0];
    assert(hit.elapsed_ms >= 0 && hit.elapsed_ms <= 375, JSON.stringify(hit));
    assert.deepEqual(live, {
      instrument: 'alto_sax', pitch_basis: 'written', target_count: 2,
      matched_count: 1, uncertain_count: 1,
      observations: [
        {target_index: 0, expected_midi: 72, observed_midi: 72, elapsed_ms: hit.elapsed_ms, correct: true},
        {target_index: 1, expected_midi: 72, observed_midi: null, elapsed_ms: 1000, correct: null},
      ],
    });
    const submitted = await request.response();
    assert.equal(submitted.status(), 200, await submitted.text());
    const {id} = await submitted.json();
    await page.waitForFunction(() => !window.Drill.status().running);
    const result = await page.request.get(`${endpoint.origin}/api/solo/result/${id}`);
    assert.equal(result.status(), 200, await result.text());
    const take = await result.json();
    assert.equal(take.state, 'done', JSON.stringify(take));
    assert.deepEqual(take.live_practice, live);

    await prepareDrill(page);
    await page.locator('#dr-stop').click();
    await page.waitForFunction(() => !window.Drill.status().running);
    assert.equal(await page.evaluate(() => window.practiceTestTrack.readyState), 'ended');
    assert.equal(uploads, 1, 'Stopping a new attempt must not submit it');
    console.log('Synthetic browser integration: live cue, held-note rejection, exact upload and stop passed.');
  } finally {
    await browser.close();
  }
}

main().catch(error => {console.error(error); process.exitCode = 1;});
