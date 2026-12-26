const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');

function make(options = {}) {
  const map = new Map();
  const timers = new Map();
  let serial = 0;
  let time = 0;
  const plays = [];
  let stops = 0;
  const waiting = [];
  const box = {
    console: { log() {}, error() {} },
    graph: null,
    storage: {
      get(o) {
        if (options.deferSettings && o.key.endsWith('settings_v1')) {
          waiting.push(o);
          return;
        }
        o.success(map.get(o.key) ?? o.default);
      },
      set(o) {
        map.set(o.key, o.value);
        o.success?.();
      },
    },
    file: {
      readText(o) {
        o.success({ text: fs.readFileSync(path.join(root, 'src', o.uri), 'utf8') });
      },
    },
    prompt: { showToast() {} },
    audio: {
      stop() {
        stops++;
        this.onstop?.();
      },
      play() {
        plays.push(this.src);
        this.onplay?.();
      },
    },
    setTimeout(f, ms) {
      const id = ++serial;
      timers.set(id, { f, at: time + ms });
      return id;
    },
    clearTimeout(id) {
      timers.delete(id);
    },
    Date: {
      now() {
        return time;
      },
    },
  };

  let code = fs.readFileSync(path.join(root, 'src/common/graph.js'), 'utf8').replace('export const graph=', 'globalThis.graph=');
  code += '\n' + fs.readFileSync(path.join(root, 'src/common/engine.js'), 'utf8').replace(/export \{[^}]+\};/, '');
  code += '\n' + fs.readFileSync(path.join(root, 'src/common/chunk-codec.js'), 'utf8').replace(/export /g, '');
  code += '\n' + fs.readFileSync(path.join(root, 'src/common/auto-reader.js'), 'utf8').replace(/export /g, '');
  code += '\n' + fs.readFileSync(path.join(root, 'src/common/title-music.js'), 'utf8').replace(/^import[^\n]+\n/gm, '').replace(/export /g, '');
  code += '\n' + fs.readFileSync(path.join(root, 'src/common/opening.js'), 'utf8').replace(/export /g, '');
  const text = fs
    .readFileSync(path.join(root, 'src/pages/index/index.ux'), 'utf8')
    .match(/<script>([\s\S]*?)<\/script>/)[1]
    .replace(/^import[^\n]+\n/gm, '')
    .replace('export default', 'globalThis.page=');
  vm.runInNewContext(code + '\n' + text, box);
  const p = box.page;
  Object.assign(p, JSON.parse(JSON.stringify(p.private)));
  p.$element = () => ({ scrollTo() {} });
  let exited = 0;
  p.$app = {
    exit() {
      exited++;
    },
  };
  p.onInit();
  return {
    p,
    map,
    timers,
    plays,
    getStops: () => stops,
    getExited: () => exited,
    replySettings(soundEnabled) {
      const o = waiting.shift();
      o.success(JSON.stringify({ soundEnabled }));
    },
    advance(ms) {
      const end = time + ms;
      let guard = 0;
      for (;;) {
        const list = [...timers.entries()].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at);
        if (!list.length) break;
        const [id, t] = list[0];
        time = t.at;
        timers.delete(id);
        t.f();
        if (++guard > 200000) throw Error('Timer loop');
      }
      time = end;
    },
  };
}

test('30 save slots support explicit selection, overwrite, and restoring exact position', () => {
  const { p } = make();
  p.startNew();
  p.advance();
  const wanted = p.session.index;
  p.saveGame();
  p.selectSlot(29);
  assert.equal(p.mode, 'play');
  p.advance();
  p.loadGame();
  assert.equal(p._slotData.length, 30);
  p.selectSlot(29);
  assert.equal(p.session.index, wanted);
  p.saveGame();
  p.selectSlot(29);
  assert.equal(p.mode, 'overwrite');
  p.confirmOverwrite();
  assert.equal(p.storageBusy, false);
  p.onDestroy();
});

test('directory route changes and back use distinct native list keys', () => {
  const { p } = make();
  p.openDirectory();
  const before = p.directoryRows.map((x) => x.id);
  p.pickDirectory(1);
  assert.equal(p.directoryTitle, '章节选择');
  assert.ok(p.directoryRows[0].title);
  assert.ok(p.directoryRows.every((x) => !before.includes(x.id)));
  p.backDirectory();
  assert.equal(p.directoryTitle, '路线选择');
  assert.equal(p.directoryRows[0].title, '共通剧情');
  p.onDestroy();
});

test('after stories (5 H-epilogues) unlock via skip-clear from directory and support instant preview without affecting saves', () => {
  const { p, map } = make();
  // Seed an existing save slot to verify preview mode never touches save data
  p.startNew();
  const savedBefore = 'cafestella_rw5_slot_v1_1';
  map.set(savedBefore, JSON.stringify({ version: 1, state: { format: 1, node: 'n0', index: 1, flag: {}, progress: {}, progression: 'chapter' }, savedAt: 1 }));
  p.toTitle();

  // Confirm all after-stories start locked
  p.openDirectory();
  p.nextDirectoryPage();
  const routeIndex = p.directoryRows.findIndex((x) => x.route === 'after');
  assert.ok(routeIndex >= 0);
  p.pickDirectory(routeIndex);
  assert.equal(p.directoryTitle, '后日谈（H）');
  assert.equal(p.directoryRows.length, 4);
  assert.ok(p.directoryRows.every((x) => x.title.indexOf('未解锁 · ') === 0));
  const mode = p.mode;
  p.pickDirectory(0);
  assert.equal(p.mode, mode);

  // Enable 立即体验 and verify all 5 locked after-stories can be read without changing saves or progress
  p.togglePreviewUnlock();
  assert.equal(p.previewUnlock, true);
  assert.ok(p.directoryRows.every((x) => x.title.indexOf('体验 · ') === 0));
  const slotSnapshot = map.get(savedBefore);
  p.pickDirectory(0); // 栞那后日谈 in preview mode
  assert.equal(p.mode, 'play');
  assert.equal(p.session.progression, 'preview');
  assert.equal(p.isPreviewMode, true);
  assert.ok(p.fullText.length > 0);
  // Attempting to save in preview mode must be blocked
  p.showMenu();
  p.saveGame();
  assert.equal(p.mode, 'menu');
  assert.equal(map.get(savedBefore), slotSnapshot);
  // Skipping to end in preview mode must NOT unlock kanna or kanna_after
  for (let i = 0; i < 30 && p.mode !== 'end'; i++) {
    if (p.mode === 'choice') {
      p.pick(0);
    } else {
      p.showMenu();
      p.goNextChapter();
    }
  }
  assert.equal(p.mode, 'end');
  assert.equal(p.endingSubtitle, '立即体验未修改存档与通关进度');
  assert.equal(p._progress.kanna, undefined);
  assert.equal(p._progress.kanna_after, undefined);
  assert.equal(map.get('cafestella_rw5_progress_v1'), undefined);
  assert.equal(map.get(savedBefore), slotSnapshot);

  // Toggle 立即体验 off -> locked again
  p.toTitle();
  p.openDirectory();
  p.nextDirectoryPage();
  p.pickDirectory(p.directoryRows.findIndex((x) => x.route === 'after'));
  p.togglePreviewUnlock();
  assert.equal(p.previewUnlock, false);
  assert.ok(p.directoryRows.every((x) => x.title.indexOf('未解锁 · ') === 0));

  // Jump into Kanna's last chapter from Flowchart and skip to ending -> MUST unlock after-story & Title CG
  p.backDirectory();
  p.pickDirectory(1); // 明月 栞那
  while (p._directoryPage < 10) {
    const prev = p._directoryPage;
    p.nextDirectoryPage();
    if (p._directoryPage === prev) break;
  }
  p.pickDirectory(p.directoryRows.length - 1);
  assert.equal(p.session.progression, 'story');
  assert.equal(p.isPreviewMode, false);
  for (let i = 0; i < 30 && p.mode !== 'end'; i++) {
    p.showMenu();
    p.goNextChapter();
  }
  assert.equal(p.mode, 'end');
  assert.equal(p._progress.kanna, true);
  assert.equal(p.titleHeroSrc, '/common/ui/title-bg-kan.jpg');
  assert.equal(JSON.parse(map.get('cafestella_rw5_progress_v1')).kanna, true);

  // Loading a legacy progression='chapter' save slot upgrades it to 'story'
  p.toTitle();
  p.loadGame();
  p.selectSlot(0);
  assert.equal(p.session.progression, 'story');
  assert.equal(p.session.progress.kanna, true);

  // Skipping another heroine route (Natsume) preserves prior kanna clear monotonically
  p.toTitle();
  p.openDirectory();
  p.pickDirectory(2); // 四季 夏目
  while (p._directoryPage < 15) {
    const prev = p._directoryPage;
    p.nextDirectoryPage();
    if (p._directoryPage === prev) break;
  }
  p.pickDirectory(p.directoryRows.length - 1);
  for (let i = 0; i < 30 && p.mode !== 'end'; i++) {
    p.showMenu();
    p.goNextChapter();
  }
  assert.equal(p._progress.kanna, true);
  assert.equal(p._progress.natsume, true);

  // Unlocked Kanna after-story opens directly in normal story mode (not preview)
  p.toTitle();
  p.openDirectory();
  p.nextDirectoryPage();
  p.pickDirectory(p.directoryRows.findIndex((x) => x.route === 'after'));
  const unlocked = p.directoryRows.findIndex((x) => x.title === '栞那后日谈');
  assert.ok(unlocked >= 0);
  p.pickDirectory(unlocked);
  assert.equal(p.mode, 'play');
  assert.equal(p.session.progression, 'story');
  assert.equal(p.isPreviewMode, false);
  assert.ok(p.fullText.length > 0);
  p.onDestroy();
});

test('text taps advance while drag does not, and line wrapping preserves Latin spacing', () => {
  const { p } = make();
  p.startNew();
  const before = p.session.index;
  p.dialogueTouchStart({ touches: [{ clientX: 100, clientY: 400 }] });
  p.dialogueTouchEnd();
  p.dialogueTap();
  assert.equal(p.session.index, before + 1);
  p.dialogueTouchStart({ touches: [{ clientX: 100, clientY: 400 }] });
  p.dialogueTouchMove({ touches: [{ clientX: 100, clientY: 330 }] });
  p.dialogueTouchEnd();
  p.dialogueTap();
  assert.equal(p.session.index, before + 1);
  p.displayText = 'Cafe Stella / Smiling-Swinging!!';
  p.updateLines();
  assert.equal(p.dialogueLines.map((x) => x.text).join(''), p.displayText);
  p.onDestroy();
});

test('OP has bounded timers, pauses in background, skips cleanly, and EXTRA does not alter session', () => {
  const { p, timers, advance } = make();
  p.startNew();
  const before = JSON.stringify(p.session);
  p.openExtra();
  p.playExtraOpening();
  assert.equal(p.mode, 'op');
  advance(1000);
  assert.ok(p.openingSrc);
  p.onHide();
  assert.equal(timers.size, 0);
  p.onShow();
  advance(500);
  p.finishOpening();
  assert.equal(p.mode, 'extra');
  assert.equal(JSON.stringify(p.session), before);
  p.onDestroy();
  assert.equal(timers.size, 0);
});

test('title has exit button, decorative lower half, no bottom-right logo, 2-color dialogue box, and original English left-aligned buttons', () => {
  const ux = fs.readFileSync(path.join(root, 'src/pages/index/index.ux'), 'utf8');
  const t = ux.split('<script>')[0];
  const css = ux.split('<style>')[1] || '';
  assert.ok(/onclick="exitApplication"/.test(t), 'Title must include exitApplication button');
  assert.equal(t.includes('title-logo.png'), false, 'Title logo must be removed');
  assert.equal(t.includes('dialog-panel.png'), false, 'Dialogue box must use clean 2-color flat CSS');
  for (const n of ['title-lower-bg.jpg', 'title-start.png', 'title-load.png', 'title-flowchart.png', 'title-extra.png', 'title-system.png', 'title-exit.png', 'choice-bar.png']) {
    assert.ok(t.includes('/common/ui/' + n), 'Missing UI asset in template: ' + n);
  }
  const titleSection = t.slice(t.indexOf('class="title-panel"'), t.indexOf('class="dialogue-panel"'));
  assert.equal(titleSection.includes('playExtraOpening'), false, 'OP must live in Extra, not Title');
  const extraSection = t.slice(t.indexOf("mode === 'extra'"), t.indexOf("mode === 'directory'"));
  assert.ok(extraSection.includes('playExtraOpening'), 'OP entry must be inside Extra');
  assert.match(css, /\.title-panel[\s\S]*?align-items:\s*flex-start;/);
  assert.match(css, /\.art[\s\S]*?top:\s*0px;[\s\S]*?height:\s*243px;/);
  assert.match(css, /\.dialogue-panel[\s\S]*?top:\s*243px;[\s\S]*?height:\s*271px;[\s\S]*?background-color:\s*#462e26;/);
  assert.match(css, /\.speaker-row[\s\S]*?background-color:\s*#63433a;/);

  const m = make();
  // Simulate Xiaomi Vela QuickApp runtime where lifecycle hooks (onDestroy) are not methods on `this`
  m.p.onDestroy = undefined;
  m.p.exitApplication();
  assert.equal(m.getExited(), 1);
  assert.equal(m.timers.size, 0);
  m.p.teardownRuntime();
});

test('compact delta chunks share unchanged art references and toTitle releases transient buffers', () => {
  const { p } = make();
  p.startNew();
  assert.equal(p.mode, 'play');
  assert.ok(p.frames.length > 5);
  // Find two consecutive frames with identical art reference in decoded chunk
  let sharedPair = false;
  for (let i = 1; i < p.frames.length; i++) {
    if (p.frames[i].art && p.frames[i].art === p.frames[i - 1].art) {
      sharedPair = true;
      p.showFrame(p.frames[i - 1]);
      const refBefore = p.portraits;
      p.showFrame(p.frames[i]);
      assert.equal(p.portraits, refBefore, 'Unchanged portraits should keep same array reference');
      break;
    }
  }
  assert.equal(sharedPair, true, 'Expected shared art references across consecutive frames');
  p.openGallery();
  assert.ok(p._gallery.length > 0);
  p.toTitle();
  assert.equal(p._gallery.length, 0);
  assert.equal(p._slotData.length, 0);
  assert.equal(p.frames.length, 0);
  assert.equal(p.portraits.length, 0);
  assert.equal(p.openingSrc, '');
  p.onDestroy();
});

test('title CGs unlock only after clearing corresponding route and first clear auto-switches', () => {
  const { p, map } = make();
  assert.equal(p.titleHeroSrc, '/common/ui/title-hero.jpg');
  // Before any route clear, cycling only visits auto and default (locked heroines are skipped)
  p.openConfig();
  p.cycleTitleBg(); // auto -> default
  assert.equal(p.titleHeroSrc, '/common/ui/title-hero.jpg');
  p.cycleTitleBg(); // default -> auto (locked heroines skipped!)
  assert.equal(p.titleBgMode, 'auto');

  // First clear of Kanna automatically switches Title CG to Kanna even if user had picked default earlier
  p.cycleTitleBg(); // manual 'default'
  assert.equal(p.titleBgMode, 'default');
  p.session.progress.kanna = true;
  p.syncProgress();
  assert.equal(p._progress.lastCleared, 'kanna');
  assert.equal(p.titleBgMode, 'auto');
  assert.equal(p.titleHeroSrc, '/common/ui/title-bg-kan.jpg');

  // Re-syncing while only Kanna is clear keeps Kanna; first clear of Mei auto-switches to Mei
  p.session.progress.mei = true;
  p.syncProgress();
  assert.equal(p._progress.lastCleared, 'mei');
  assert.equal(p.titleHeroSrc, '/common/ui/title-bg-mei.jpg');

  // Replaying Kanna later when already cleared does not hijack lastCleared away from Mei
  p.syncProgress();
  assert.equal(p._progress.lastCleared, 'mei');

  // Settings cycling includes unlocked [auto, default, bg2, kanna, mei] and still skips locked natsume/nozomi/suzune
  p.openConfig();
  p.cycleTitleBg(); // default
  assert.equal(p.titleHeroSrc, '/common/ui/title-hero.jpg');
  p.cycleTitleBg(); // bg2
  assert.equal(p.titleHeroSrc, '/common/ui/title-bg-2.jpg');
  p.cycleTitleBg(); // kanna
  assert.equal(p.titleHeroSrc, '/common/ui/title-bg-kan.jpg');
  p.cycleTitleBg(); // mei (skips locked natsume/nozomi!)
  assert.equal(p.titleHeroSrc, '/common/ui/title-bg-mei.jpg');
  const savedSettings = JSON.parse(map.get('cafestella_rw5_settings_v1'));
  assert.equal(savedSettings.titleBgMode, 'mei');
  p.onDestroy();
});

test('title BGM plays only on title and direct level-2 menus, never in game menus or gallery', () => {
  const { p, plays, getStops } = make();
  assert.deepEqual(plays, ['/common/title-bgm.opus']);
  p.openDirectory();
  assert.equal(plays.length, 1); // stays on title-bgm without restarting
  p.toTitle();
  p.openExtra();
  assert.equal(plays.length, 1);
  // Entering gallery (level 3) stops title BGM
  p.openGallery();
  assert.ok(getStops() >= 1);
  assert.equal(plays.length, 1);
  p.viewCg(0);
  assert.equal(plays.length, 1);
  p.toTitle();
  assert.equal(plays.length, 2);
  p.openConfig();
  assert.equal(plays.length, 2);
  // Direct Load slots from Title stays on title BGM
  p.toTitle();
  p.continueGame();
  assert.equal(plays.length, 2);
  p.closeSlots();
  assert.equal(plays.length, 2);

  // Entering game via startNew stops title BGM; in-game menu / save / load / overwrite stay silent
  const stopsBeforePlay = getStops();
  p.startNew();
  assert.ok(getStops() > stopsBeforePlay);
  assert.equal(plays.length, 2);
  p.showMenu();
  assert.equal(plays.length, 2);
  p.saveGame();
  assert.equal(plays.length, 2);
  p.selectSlot(0); // save slot 0
  p.saveGame();
  p.selectSlot(0); // overwrite confirm
  assert.equal(p.mode, 'overwrite');
  assert.equal(plays.length, 2);
  p.cancelOverwrite();
  p.closeSlots();
  p.loadGame();
  assert.equal(plays.length, 2);
  p.closeSlots();
  p.toTitle();
  assert.equal(plays.length, 3);
  assert.equal(plays.at(-1), '/common/title-bgm.opus');

  // Entering game via directory or loading from Title stops title BGM immediately
  p.openDirectory();
  p.pickDirectory(0); // common route
  p.pickDirectory(0); // first chapter
  assert.equal(p.mode, 'play');
  assert.equal(plays.length, 3);
  p.toTitle();
  assert.equal(plays.length, 4);
  p.continueGame();
  p.selectSlot(0);
  assert.equal(p.mode, 'play');
  assert.equal(plays.length, 4);

  // OP resume past pre-EOF cutoff (92.4s) must not invoke audio.play()
  p.toTitle();
  p.openExtra();
  const playsBeforeOp = plays.length;
  p._music.playOpening(92500);
  assert.equal(plays.length, playsBeforeOp);
  p.onDestroy();
});

test('alignment fixes: face-atlas keys, no duplicate same-char portraits, clean titles, and ending CG', () => {
  const ux = fs.readFileSync(path.join(root, 'src/pages/index/index.ux'), 'utf8');
  const tmpl = ux.split('<script>')[0];
  assert.ok(tmpl.includes("mode === 'title' || mode === 'end'"), 'Ending screen must display top CG');

  const codecBox = {};
  vm.runInNewContext(
    fs.readFileSync(path.join(root, 'src/common/chunk-codec.js'), 'utf8').replace(/export /g, '') +
      ';globalThis.decodeChunk=decodeChunk;',
    codecBox,
  );
  const f1 = codecBox.decodeChunk([
    { b: '/bg.jpg', p: [['/body.png', 160, 136, null, '/face.png', 40, 40, 180, 30, 256, 256, 0, 0]], t: 'a' },
    { p: [['/body.png', 160, 136, null, '/face.png', 40, 40, 180, 30, 256, 256, -42, 0]], t: 'b' },
  ]);
  assert.notEqual(f1[0].art.sprites[0].id, f1[1].art.sprites[0].id, 'Different face atlas crop must produce distinct id');

  const graph = JSON.parse(
    fs.readFileSync(path.join(root, 'src/common/graph.js'), 'utf8').replace('export const graph=', '').replace(/;\s*$/, ''),
  );
  for (const ch of graph.chapters) {
    assert.equal(/·\s*$/.test(ch.title), false, 'Dangling chapter title: ' + ch.title);
  }
  for (const [nid, n] of Object.entries(graph.nodes)) {
    assert.equal(/[\u3040-\u30ff]/.test(n.title || ''), false, `Untranslated node title in ${nid}: ${n.title}`);
  }

  const storyRoot = path.join(root, 'src/common/story');
  const imgMap = JSON.parse(fs.readFileSync(path.join(root, 'converted/image-map.json'), 'utf8'));
  const fileBySrc = new Map();
  for (const v of Object.values(imgMap)) {
    if (v.portrait && v.original && v.original.file) fileBySrc.set(v.src, v.original.file);
  }
  for (const dir of fs.readdirSync(storyRoot)) {
    const dp = path.join(storyRoot, dir);
    if (!fs.statSync(dp).isDirectory()) continue;
    for (const fn of fs.readdirSync(dp)) {
      if (!fn.endsWith('.txt')) continue;
      const frames = codecBox.decodeChunk(JSON.parse(fs.readFileSync(path.join(dp, fn), 'utf8')));
      for (const fr of frames) {
        if (!fr || fr.kind === 'op') continue;
        const sps = fr.art.sprites || [];
        for (let i = 0; i < sps.length; i++) {
          for (let j = i + 1; j < sps.length; j++) {
            const c1 = fileBySrc.get(sps[i].src);
            const c2 = fileBySrc.get(sps[j].src);
            if (c1 && c1 === c2) {
              assert.ok(Math.abs(sps[i].left - sps[j].left) > 20, `Duplicate overlapping portrait ${c1} in ${dir}/${fn}`);
            }
          }
        }
      }
    }
  }
});

test('mute stops playback and unmute resumes title track; startup waits for settings', () => {
  const { p, plays } = make();
  p.openConfig();
  p.toggleSound();
  const n = plays.length;
  p.toTitle();
  p.startNew();
  p.toTitle();
  assert.equal(plays.length, n);
  p.openConfig();
  p.toggleSound();
  assert.equal(plays.at(-1), '/common/title-bgm.opus');
  p.toTitle();
  assert.equal(plays.at(-1), '/common/title-bgm.opus');
  p.onDestroy();

  for (const enabled of [false, true]) {
    const m = make({ deferSettings: true });
    assert.equal(m.plays.length, 0);
    m.p.onShow();
    assert.equal(m.plays.length, 0);
    m.replySettings(enabled);
    assert.equal(m.plays.length, enabled ? 1 : 0);
    m.p.onDestroy();
  }
});

test('OP full playback performs guarded pre-EOF stop and reliably resumes title-bgm after cooldown', () => {
  const { p, plays, timers, advance } = make();
  p.openExtra();
  p.playExtraOpening();
  assert.equal(p.mode, 'op');
  assert.equal(plays.at(-1), '/common/opening-bgm.opus');
  // Run OP all the way to completion (~95.5s > 93.0s audio duration)
  advance(96000);
  assert.equal(p.mode, 'extra');
  assert.equal(p.openingSrc, '');
  // After 350ms post-OP switch cooldown, title-bgm must start reliably
  advance(500);
  assert.equal(plays.at(-1), '/common/title-bgm.opus');
  p.toTitle();
  assert.equal(plays.at(-1), '/common/title-bgm.opus');
  p.onDestroy();
  assert.equal(timers.size, 0);
});

test('multi-portrait scenes keep every character within 432px watch bounds and give 3-portrait scenes wider separation', () => {
  const storyRoot = path.join(root, 'src/common/story');
  let multiCount = 0;
  let trioGaps = [];
  for (const dir of fs.readdirSync(storyRoot)) {
    const dp = path.join(storyRoot, dir);
    if (!fs.statSync(dp).isDirectory()) continue;
    for (const fn of fs.readdirSync(dp)) {
      if (!fn.endsWith('.txt')) continue;
      const arr = JSON.parse(fs.readFileSync(path.join(dp, fn), 'utf8'));
      for (const fr of arr) {
        if (!fr || !Array.isArray(fr.p) || fr.p.length < 2) continue;
        multiCount++;
        const centers = [];
        for (const s of fr.p) {
          const w = s[1];
          const left = s[2];
          const center = left + w / 2;
          centers.push(center);
          assert.ok(center >= 55 && center <= 377, `Portrait center out of bounds: center=${center} w=${w} left=${left}`);
        }
        if (centers.length === 3) {
          centers.sort((a, b) => a - b);
          trioGaps.push((centers[2] - centers[0]) / 2);
        }
      }
    }
  }
  assert.ok(multiCount > 3000, 'Expected multi-portrait scenes to be checked');
  assert.ok(trioGaps.length > 300, 'Expected 3-portrait scenes to be checked');
  const avgTrioGap = trioGaps.reduce((a, b) => a + b, 0) / trioGaps.length;
  assert.ok(avgTrioGap >= 118, `Expected widened 3-portrait spacing >= 118px, got ${avgTrioGap.toFixed(1)}px`);
});

test('typed rendering refreshes keyed rows and keeps paragraph geometry stable across font sizes', () => {
  const graph = JSON.parse(
    fs.readFileSync(path.join(root, 'src/common/graph.js'), 'utf8').replace('export const graph=', '').replace(/;\s*$/, ''),
  );
  const [nid, node] = Object.entries(graph.nodes).find(([, n]) => n.chunks && n.chunks.length > 0);
  const chunk = node.chunks[0].file;
  const codecBox = {};
  vm.runInNewContext(fs.readFileSync(path.join(root, 'src/common/chunk-codec.js'), 'utf8').replace(/export /g, '') + ';globalThis.decodeChunk=decodeChunk;', codecBox);
  const frame = codecBox.decodeChunk(JSON.parse(fs.readFileSync(path.join(root, 'src/common/story', chunk), 'utf8'))).find((f) => f.text && f.text.length >= 12);
  assert.ok(frame && frame.text.length > 0);
  for (const size of [24, 28]) {
    const m = make();
    const p = m.p;
    const cache = new Map();
    p.session.node = nid;
    p.session.index = 0;
    p.fontSize = size;
    p.textSpeed = 30;
    p.showFrame(frame);
    const height = p.dialogueHeight;
    const rows = p.dialogueLines.length;
    let previousLength = 0;
    for (let i = 0; i < frame.text.length + 1; i++) {
      for (const row of p.dialogueLines) {
        if (!cache.has(row.id)) cache.set(row.id, row.text);
        assert.equal(cache.get(row.id), row.text);
      }
      assert.equal(p.dialogueLines.length, rows);
      assert.equal(p.dialogueHeight, height);
      assert.ok(p.displayText.length >= previousLength);
      previousLength = p.displayText.length;
      m.advance(30);
    }
    assert.equal(p.displayText, frame.text);
    assert.equal(p.timer, null);
    p.showMenu();
    p.toggleFont();
    p.resume();
    assert.equal(p._layoutFont, p.fontSize);
    assert.equal(p.dialogueLines.map((row) => row.text).join(''), frame.text.replace(/\n/g, ''));
    p.onDestroy();
    assert.equal(m.timers.size, 0);
  }
});
