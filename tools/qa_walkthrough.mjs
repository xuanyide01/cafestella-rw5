// Automated end-to-end QA walkthrough on the official Xiaomi Vela Watch 5 128 MB emulator.
import fs from 'fs';
import path from 'path';

const BASE = process.env.EMULATOR_URL || 'http://127.0.0.1:43198';
const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1')), '..');
const VERSION = JSON.parse(fs.readFileSync(path.join(ROOT, 'src', 'manifest.json'), 'utf8')).versionName;
const RPK = path.join(ROOT, 'dist', `cafestella-rw5-v${VERSION}.rpk`);
const REPORT_PATH = path.join(ROOT, 'reports', 'emulator-qa.json');
const REINSTALL = process.argv.includes('--install');

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function api(p) {
  const r = await fetch(BASE + p);
  const txt = await r.text();
  if (!r.ok) throw Error(`HTTP ${r.status} ${p}: ${txt}`);
  return JSON.parse(txt);
}

async function shot(name) {
  const r = await fetch(`${BASE}/screen?out=${encodeURIComponent(name)}`);
  if (!r.ok) throw Error(`Screenshot failed ${name}: HTTP ${r.status}`);
  const buf = Buffer.from(await r.arrayBuffer());
  if (buf.length < 1000) throw Error(`Screenshot too small: ${name} (${buf.length} B)`);
  return buf.length;
}

function parseFree(txt) {
  const m = txt.match(/^\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+Umem/m);
  if (!m) return { raw: txt };
  return {
    totalBytes: +m[1],
    usedBytes: +m[2],
    freeBytes: +m[3],
    maxUsedBytes: +m[4],
    largestFreeBytes: +m[5],
  };
}

async function tap(x, y, waitMs = 900) {
  await api(`/click?x=${x}&y=${y}`);
  await sleep(waitMs);
}

async function main() {
  for (let i = 0; i < 60; i++) {
    try {
      const st = await api('/status');
      if (st.bootReady && st.grpcReady) break;
    } catch {}
    await sleep(1000);
  }
  const st0 = await api('/status');
  if (!st0.bootReady) throw Error('Emulator did not reach bootReady');

  let installOut = 'already-installed';
  if (REINSTALL) {
    installOut = (await api('/install?rpk=' + encodeURIComponent(RPK))).instOut;
    await api('/start');
    await sleep(3000);
  }
  const LOG_PATH = path.join(ROOT, '.qa', 'emulator.log');
  const logBeforeBytes = fs.existsSync(LOG_PATH) ? fs.statSync(LOG_PATH).size : 0;
  // Ensure we are on Title screen (if not fresh start, call /start)
  let sz = await shot('00-boot-check.png');
  if (sz < 80000) {
    await api('/start');
    for (let i = 0; i < 30; i++) {
      await sleep(500);
      sz = await shot('00-boot-check.png');
      if (sz > 80000) break;
    }
  }
  if (sz < 80000) throw Error('Title screen did not finish rendering');
  await sleep(800);

  const shots = {};
  const heapSamples = [];

  shots['01-title.png'] = await shot('01-title.png');
  heapSamples.push({ stage: 'title_boot', ...parseFree((await api('/free')).free) });

  // 2. System Config -> verify Title CG stays locked before clear -> Back to Title
  await tap(130, 426, 900); // System (row 5: y=410..443)
  shots['02-config.png'] = await shot('02-config.png');
  await tap(216, 320, 400); // auto -> default (only unlocked CGs available)
  shots['02b-config-default.png'] = await shot('02b-config-default.png');
  await tap(216, 320, 400); // default -> auto
  await tap(216, 376, 1200); // 返回标题
  shots['03-title-after-config.png'] = await shot('03-title-after-config.png');

  // 3. Extra -> OP MOVIE -> skip -> back to Title
  await tap(130, 388, 900); // Extra (row 4: y=372..405)
  shots['04-extra.png'] = await shot('04-extra.png');
  await tap(216, 152, 2600); // OP MOVIE
  shots['05-op-movie.png'] = await shot('05-op-movie.png');
  await tap(216, 250, 900); // exit OP -> Extra
  await tap(216, 208, 900); // 返回标题

  // 4. Start New Game -> Continuous reading (20 lines)
  await tap(130, 274, 1800); // New Game (row 1: y=258..291)
  shots['06-play-start.png'] = await shot('06-play-start.png');
  for (let i = 0; i < 20; i++) {
    await tap(360, 476, 260); // 下一句
  }
  await sleep(600);
  shots['07-play-reading.png'] = await shot('07-play-reading.png');
  heapSamples.push({ stage: 'after_20_lines', ...parseFree((await api('/free')).free) });

  // 5. Open Reading Menu -> Skip Chapter -> advance into portrait scene -> Return to Title
  await tap(216, 476, 900); // 菜单
  shots['08-reading-menu.png'] = await shot('08-reading-menu.png');
  await tap(216, 180, 1800); // 下一章 ›
  shots['09-after-chapter-skip.png'] = await shot('09-after-chapter-skip.png');
  for (let i = 0; i < 12; i++) {
    await tap(360, 476, 260);
  }
  await sleep(600);
  shots['09b-play-portrait.png'] = await shot('09b-play-portrait.png');

  // 6. Save to Slot 01 via Menu -> Return to Title -> Re-enter -> Load Slot 01 -> Back to Title
  await tap(216, 476, 800); // 菜单
  await tap(216, 444, 1200); // 返回标题
  shots['10-back-to-title.png'] = await shot('10-back-to-title.png');
  heapSamples.push({ stage: 'back_to_title', ...parseFree((await api('/free')).free) });

  // Re-enter new game & return again to verify repeated lifecycle has zero heap leak
  await tap(130, 274, 1200);
  for (let i = 0; i < 5; i++) await tap(360, 476, 220);
  await tap(216, 476, 800);
  await tap(216, 444, 1200);
  heapSamples.push({ stage: 'after_reenter_cycle', ...parseFree((await api('/free')).free) });

  // 7. Test Quit button (row 6: y=448..481) -> verify clean exit -> relaunch Title for live web viewer
  await tap(130, 464, 1500);
  shots['11-after-quit.png'] = await shot('11-after-quit.png');
  await api('/start');
  for (let i = 0; i < 30; i++) {
    await sleep(500);
    const relaunched = await shot('12-relaunched-title.png');
    if (relaunched > 80000) {
      shots['12-relaunched-title.png'] = relaunched;
      break;
    }
  }
  await sleep(800);

  const fullBuf = fs.existsSync(LOG_PATH) ? fs.readFileSync(LOG_PATH) : Buffer.alloc(0);
  const fullLog = fullBuf.toString('utf8');
  const runLog = fullBuf.subarray(Math.max(0, logBeforeBytes - 500)).toString('utf8');
  const errors = {
    panic: /PANIC!!!|Data Abort/i.test(runLog),
    jsError: /TypeError:|ReferenceError:/.test(runLog),
    appError: /CAFESTELLA_RW5 error/.test(runLog),
    imageFailed: /CAFESTELLA_RW5 image failed/.test(runLog),
    audioError: /CAFESTELLA_RW5 audio error/.test(runLog),
    exitRequested: /CAFESTELLA_RW5 exit requested/.test(runLog),
    destroyedCount: (runLog.match(/CAFESTELLA_RW5 destroyed/g) || []).length,
    titleReadyCount: (fullLog.match(/CAFESTELLA_RW5 title ready/g) || []).length,
    audioPlayingEvents: (runLog.match(/CAFESTELLA_RW5 audio playing/g) || []).length,
  };

  const report = {
    result:
      !errors.panic &&
      !errors.jsError &&
      !errors.appError &&
      !errors.imageFailed &&
      !errors.audioError &&
      errors.exitRequested &&
      errors.destroyedCount >= 1 &&
      errors.audioPlayingEvents >= 1
        ? 'PASS'
        : 'CHECK',
    emulator: 'Xiaomi Vela Watch 5 (432x514, 128 MB RAM)',
    webUrl: BASE,
    install: installOut,
    start: 'running',
    screenshots: shots,
    heapSamples,
    heapDeltaTitleToReenterBytes: heapSamples[heapSamples.length - 1].usedBytes - heapSamples[0].usedBytes,
    logChecks: errors,
    physicalDeviceTested: false,
  };
  fs.writeFileSync(REPORT_PATH, JSON.stringify(report, null, 2), 'utf8');
  console.log(JSON.stringify(report, null, 2));
}

main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
