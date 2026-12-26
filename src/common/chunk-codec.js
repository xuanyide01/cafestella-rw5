// Compact story chunk decoder with shared-reference art reuse to minimize RAM & DOM diffing.
const EMPTY_SPRITES = [];

function expandSprite(s, i) {
  if (!Array.isArray(s)) {
    const op = s.opacity == null ? 1 : s.opacity;
    const faceKey = s.patch
      ? (s.patchLeft || 0) + ',' + (s.patchTop || 0) + ',' + (s.patchImageLeft || 0) + ',' + (s.patchImageTop || 0)
      : '';
    return Object.assign({}, s, {
      id: s.id || (s.src + (s.patch || '') + s.left + ':' + faceKey + ':' + op + ':' + i),
      opacity: op,
    });
  }
  const src = s[0];
  const width = s[1];
  const left = s[2];
  const opacity = s[3] == null ? 1 : s[3];
  const patch = s[4] || '';
  const faceKey = patch ? s[7] + ',' + s[8] + ',' + s[11] + ',' + s[12] : '';
  const out = {
    id: src + patch + left + ':' + faceKey + ':' + opacity + ':' + i,
    src,
    width,
    height: 243,
    left,
    top: 4,
    opacity,
  };
  if (patch) {
    out.patch = patch;
    out.patchWidth = s[5];
    out.patchHeight = s[6];
    out.patchLeft = s[7];
    out.patchTop = s[8];
    out.patchAtlasWidth = s[9];
    out.patchAtlasHeight = s[10];
    out.patchImageLeft = s[11];
    out.patchImageTop = s[12];
  }
  return out;
}

export function decodeChunk(raw) {
  if (!Array.isArray(raw)) throw Error('剧情数据格式错误');
  const out = new Array(raw.length);
  let curBg = '';
  let curSprites = EMPTY_SPRITES;
  let curArt = { background: '', sprites: EMPTY_SPRITES };
  for (let idx = 0; idx < raw.length; idx++) {
    const f = raw[idx];
    if (!f) {
      out[idx] = f;
      continue;
    }
    if (f.kind === 'op') {
      out[idx] = f;
      continue;
    }
    if (f.art) {
      const bg = f.art.background || '';
      const spRaw = f.art.sprites;
      const sprites = spRaw && spRaw.length ? spRaw.map(expandSprite) : EMPTY_SPRITES;
      out[idx] = {
        speaker: f.speaker || '',
        text: f.text || '',
        art: { background: bg, sprites },
      };
      curBg = bg;
      curSprites = sprites;
      curArt = out[idx].art;
      continue;
    }
    let changed = false;
    if (f.b !== undefined && f.b !== curBg) {
      curBg = f.b;
      changed = true;
    }
    if (f.p !== undefined) {
      curSprites = f.p.length ? f.p.map(expandSprite) : EMPTY_SPRITES;
      changed = true;
    }
    if (changed) {
      curArt = { background: curBg, sprites: curSprites };
    }
    out[idx] = {
      speaker: f.s || '',
      text: f.t || '',
      art: curArt,
    };
  }
  return out;
}
