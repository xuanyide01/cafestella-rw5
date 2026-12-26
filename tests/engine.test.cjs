const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');

function runtime() {
  let code = fs.readFileSync(path.join(root, 'src/common/engine.js'), 'utf8').replace(/export \{[^}]+\};/, '');
  code += ';globalThis.api={create,checkpoint,restore,locate,advance,choose,skipChapter,previous,flags,matches}';
  const box = {};
  vm.runInNewContext(code, box);
  return box.api;
}

const e = runtime();
const graph = JSON.parse(fs.readFileSync(path.join(root, 'converted/graph.json'), 'utf8'));
for (const n of Object.values(graph.nodes)) {
  n.chunks = n.count ? [{ file: 'not-loaded-for-transition-tests', count: n.count }] : [];
}

function copy(x) {
  return JSON.parse(JSON.stringify(x));
}

function fastToDecision(s) {
  for (let i = 0; i < 2000; i++) {
    const p = e.locate(graph, s);
    if (p.type === 'choice' || p.type === 'end') return p;
    if (p.type === 'op') {
      e.advance(graph, s);
      continue;
    }
    s.index = graph.nodes[s.node].count;
  }
  throw Error('Traversal loop');
}

test('all graph connections, choices, and afterStories reference real scenes', () => {
  assert.equal(graph.adultEnabled, true);
  assert.equal(graph.afterStories.length, 5);
  for (const n of Object.values(graph.nodes)) {
    assert.equal(n.count >= 0, true);
    for (const o of [...n.next, ...n.choices]) {
      assert.ok(o.to === '@end' || graph.nodes[o.to], 'Invalid target: ' + o.to);
    }
  }
  for (const a of graph.afterStories) {
    assert.ok(graph.nodes[a.node], 'Invalid afterStory node: ' + a.node);
  }
});

test('all first-play choices terminate and Suzune remains locked until clear', () => {
  const pending = [e.create(graph)];
  const endings = new Set();
  const visitedAdult = new Set();
  let paths = 0;
  while (pending.length) {
    const s = pending.pop();
    const p = fastToDecision(s);
    if (graph.nodes[s.node]?.adult) visitedAdult.add(s.node);
    if (p.type === 'end') {
      paths++;
      for (const id of Object.keys(s.progress)) endings.add(id);
      continue;
    }
    for (let i = 0; i < p.items.length; i++) {
      const next = copy(s);
      e.choose(graph, next, i);
      pending.push(next);
    }
  }
  assert.ok(paths > 100);
  assert.ok(visitedAdult.size > 0);
  assert.deepEqual([...endings].sort(), ['bad', 'kanna', 'mei', 'natsume', 'normal', 'nozomi']);
});

test('after a main clear all 7 endings (including Suzune) are reachable', () => {
  const pending = [e.create(graph, { kanna: true })];
  const endings = new Set();
  let paths = 0;
  while (pending.length) {
    const s = pending.pop();
    const p = fastToDecision(s);
    if (p.type === 'end') {
      paths++;
      for (const id of Object.keys(s.progress)) endings.add(id);
      continue;
    }
    for (let i = 0; i < p.items.length; i++) {
      const next = copy(s);
      e.choose(graph, next, i);
      pending.push(next);
    }
  }
  assert.ok(paths > 100);
  assert.deepEqual([...endings].sort(), ['bad', 'kanna', 'mei', 'natsume', 'normal', 'nozomi', 'suzune']);
});

test('synthetic flagRules (sel109_flag, sel208_flag, glass_flag) evaluate accurately', () => {
  const s1 = e.create(graph);
  s1.flag['s109*part_109_sel1'] = 1;
  assert.equal(e.flags(graph, s1).sel109_flag, 0);
  s1.flag['s109*part_109_sel1'] = 2;
  assert.equal(e.flags(graph, s1).sel109_flag, 1);
  s1.flag['s410*part_410_sel1'] = 1;
  assert.equal(e.flags(graph, s1).glass_flag, 1);
});

test('safe skip preserves every decision flag and stops at original OP', () => {
  const s = e.create(graph);
  let op = false;
  let choices = 0;
  for (let i = 0; i < 400; i++) {
    const p = e.locate(graph, s);
    if (p.type === 'end') break;
    if (p.type === 'op') {
      op = true;
      e.advance(graph, s);
      continue;
    }
    if (p.type === 'choice') {
      choices++;
      e.choose(graph, s, p.items.length > 1 ? 1 : 0);
      continue;
    }
    const before = copy(s.flag);
    e.skipChapter(graph, s);
    assert.deepEqual(copy(s.flag), before);
  }
  assert.equal(op, true);
  assert.ok(choices >= 2);
});

test('choice flags survive checkpoint, restore, and previous', () => {
  const s = e.create(graph);
  const p = fastToDecision(s);
  assert.equal(p.type, 'choice');
  const old = e.checkpoint(s);
  e.choose(graph, s, 1);
  assert.equal(s.flag[p.items[1].effect[0]], p.items[1].effect[1]);
  const restored = e.restore(graph, e.checkpoint(s));
  assert.deepEqual(copy(restored.flag), copy(s.flag));
  e.previous(graph, s);
  assert.deepEqual(copy(s.flag), copy(old.flag));
  assert.equal(e.locate(graph, s).type, 'choice');
});

test('preview mode never creates completion flags while skipChapter clears unlock normally', () => {
  const s = e.create(graph);
  s.progression = 'preview';
  const kannaLast = Object.entries(graph.nodes).find(([, n]) => n.complete.includes('kanna'))[0];
  s.node = kannaLast;
  s.index = graph.nodes[kannaLast].count;
  e.locate(graph, s);
  assert.equal(s.progress.kanna, undefined);

  const afterLast = Object.entries(graph.nodes).find(([, n]) => n.complete.includes('kanna_after'))[0];
  s.node = afterLast;
  s.index = graph.nodes[afterLast].count;
  e.locate(graph, s);
  assert.equal(s.progress.kanna_after, undefined);

  for (const heroine of ['kanna', 'natsume', 'nozomi', 'mei', 'suzune']) {
    const chs = graph.chapters.filter((c) => c.route === heroine);
    const startNode = chs[chs.length - 1].node;
    for (const mode of ['story', 'chapter']) {
      const r = e.create(graph);
      r.node = startNode;
      r.progression = mode;
      for (let i = 0; i < 50; i++) {
        const p = e.locate(graph, r);
        if (p.type === 'end') break;
        if (p.type === 'op') e.advance(graph, r);
        else if (p.type === 'choice') e.choose(graph, r, 0);
        else e.skipChapter(graph, r);
      }
      assert.equal(e.locate(graph, r).type, 'end');
      assert.equal(r.progress[heroine], true, `Expected ${heroine} clear in mode=${mode}`);
    }
  }
});
