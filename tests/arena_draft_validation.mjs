// 試作アリーナ（dev-editor/arena.js）の「壊れた下書き」耐性テスト。
// ブラウザ保存（localStorage）の不完全な敵設定・壊れたJSON・設定ファイル取得失敗で
// 戦闘が止まらないこと、正常な設定値を書き換えないことを、DOMスタブ上で確認する。
// これは Node.js 上のシミュレーションであり、実ブラウザでの操作検証ではない。
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const source = fs.readFileSync(path.join(root, 'dev-editor/arena.js'), 'utf8');
const canonical = JSON.parse(fs.readFileSync(path.join(root, 'config/lancers-tuning.json'), 'utf8'));
const STORAGE = 'lancers-ranker-factory-drafts-v1';

function makeElement(id) {
  const listeners = {};
  return {
    id, textContent: '', innerHTML: '', value: '', hidden: false, disabled: false, onclick: null, onchange: null,
    style: {}, children: [],
    append(c) { this.children.push(c); },
    addEventListener(name, fn) { (listeners[name] ||= []).push(fn); },
    getBoundingClientRect() { return { left: 0, top: 0, width: 480, height: 600 }; },
    setPointerCapture() {}, closest() { return null; }, getContext() { return ctxStub; },
    _listeners: listeners,
  };
}
const ctxStub = new Proxy({}, { get: (t, k) => (k in t ? t[k] : () => {}), set: (t, k, v) => { t[k] = v; return true; } });

function runArena({ saved, rawSaved, canonicalFails = false, rank = 8, seconds = 240, hold = ['ArrowUp', 'j'] }) {
  const elements = {};
  const winListeners = {};
  const docListeners = {};
  let rafCallback = null;
  let now = 0;
  const errors = [];
  const phases = [];
  const store = new Map();
  if (rawSaved !== undefined) store.set(STORAGE, rawSaved);
  else if (saved !== undefined) store.set(STORAGE, JSON.stringify(saved));
  const document = {
    hidden: false,
    getElementById: id => (elements[id] ||= makeElement(id)),
    createElement: () => makeElement('option'),
    addEventListener: (n, f) => (docListeners[n] ||= []).push(f),
  };
  const ctx = {
    document,
    window: { addEventListener: (n, f) => (winListeners[n] ||= []).push(f) },
    localStorage: {
      getItem: k => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
      removeItem: k => store.delete(k),
    },
    location: { search: '?rank=' + rank, reload() {} },
    performance: { now: () => now },
    requestAnimationFrame: cb => { rafCallback = cb; },
    URLSearchParams,
    fetch: async url => {
      if (String(url).includes('lancers-tuning.json')) {
        if (canonicalFails) return { ok: false, status: 503, json: async () => ({}) };
        return { ok: true, json: async () => JSON.parse(JSON.stringify(canonical)) };
      }
      return { ok: true, json: async () => JSON.parse(JSON.stringify(canonical.rankerFactory)) };
    },
    console, Math, Number, String, JSON, Object, Array, Error, Set, Promise,
  };
  ctx.window.document = document;
  vm.createContext(ctx);
  vm.runInContext(source, ctx, { filename: 'arena.js' });
  return { ctx, elements, winListeners, errors, phases, store,
    async play() {
      for (let i = 0; i < 20; i++) await new Promise(r => setImmediate(r));
      const el = id => elements[id];
      const loaded = { bossName: el('bossName')?.textContent, overlay: el('overlayTitle')?.textContent, info: el('bossInfo')?.textContent };
      if (!el('start') || typeof el('start').onclick !== 'function') return { loaded, finished: false };
      try { el('start').onclick(); } catch (e) { errors.push(e); }
      const press = k => (winListeners.keydown || []).forEach(f => f({ key: k, target: { closest: () => null }, preventDefault() {} }));
      hold.forEach(press);
      const frames = Math.round(seconds / 0.02);
      for (let i = 0; i < frames; i++) {
        now += 20;
        const cb = rafCallback; rafCallback = null;
        try { cb && cb(now); } catch (e) { errors.push(e); break; }
        const p = el('phase')?.textContent;
        if (p && phases[phases.length - 1] !== p) phases.push(p);
        if (el('overlay') && !el('overlay').hidden && /CLEAR|敗北/.test(el('overlayTitle').textContent)) break;
      }
      return { loaded, finished: /CLEAR|敗北/.test(el('overlayTitle')?.textContent || ''), title: el('overlayTitle')?.textContent, text: el('overlayText')?.textContent };
    } };
}

const base8 = canonical.rankerFactory.drafts['8'];
const clone = x => JSON.parse(JSON.stringify(x));
const without = (obj, key) => { const c = clone(obj); delete c[key]; return c; };

const cases = [
  { name: '正常（保存なし）', opts: {} },
  { name: 'clearRank欠損の下書き', opts: { saved: { 8: without(base8, 'clearRank') } } },
  { name: 'clearRankの値がnull', opts: { saved: { 8: { ...clone(base8), clearRank: { s: null, a: 78, b: 98 } } } } },
  { name: 'chance欠損の下書き（反撃時間が NaN になる）', opts: { saved: { 8: without(base8, 'chance') } }, checkLoop: true },
  { name: 'chanceが文字列', opts: { saved: { 8: { ...clone(base8), chance: 'fast' } } }, checkLoop: true },
  { name: 'displayName欠損', opts: { saved: { 8: without(base8, 'displayName') } } },
  { name: '空の下書きオブジェクト', opts: { saved: { 8: {} } } },
  { name: '下書きがnull', opts: { saved: { 8: null } } },
  { name: '保存データ全体がnull', opts: { rawSaved: 'null' } },
  { name: '旧形式（配列）の保存データ', opts: { rawSaved: JSON.stringify([clone(base8)]) } },
  { name: '壊れたJSON', opts: { rawSaved: '{"8":{"rank":8,' } },
  { name: '正本の取得失敗→バックアップ設定', opts: { canonicalFails: true } },
  { name: '敗北側（何もしない）でも結果画面まで進む', opts: { saved: { 8: without(base8, 'clearRank') }, hold: [] } },
];

let failed = 0;
for (const c of cases) {
  const arena = runArena(c.opts);
  const r = await arena.play();
  const problems = [];
  if (arena.errors.length) problems.push('例外: ' + arena.errors.map(e => e && e.message).join(' / '));
  if (!r.finished) problems.push('勝敗画面に到達しない（' + (r.title || r.loaded.overlay) + '）');
  if (r.loaded.bossName !== base8.displayName) problems.push('ランク8の表示名が正本と違う: ' + r.loaded.bossName);
  if (r.text && /NaN|undefined/.test(r.text)) problems.push('結果文にNaN/undefined: ' + r.text);
  if (c.checkLoop && arena.phases.filter(p => p.startsWith('予告')).length < 2) problems.push('敵の行動ループが止まった: ' + arena.phases.join(' → '));
  const stored = arena.store.get(STORAGE);
  const before = c.opts.rawSaved !== undefined ? c.opts.rawSaved : c.opts.saved !== undefined ? JSON.stringify(c.opts.saved) : undefined;
  if (stored !== before) problems.push('ブラウザ保存データが書き換えられた');
  if (problems.length) { failed++; console.log('FAIL', c.name, '\n   ', problems.join('\n    ')); }
  else console.log('PASS', c.name, '→', r.title);
}

// 正常な下書きはそのまま採用され、正本の値を変えないこと
{
  const edited = { ...clone(base8), hp: 300 };
  const arena = runArena({ saved: { 8: edited }, hold: [] });
  const r = await arena.play();
  const hpText = arena.elements.bossHp?.textContent || '';
  if (!/\/300$/.test(hpText)) { failed++; console.log('FAIL 正常な下書き（HP300）が採用されない:', hpText); }
  else console.log('PASS 正常な下書きはそのまま採用 → ボスHP表示', hpText, r.title);
  if (canonical.rankerFactory.drafts['8'].hp !== 270) { failed++; console.log('FAIL 正本のHPが変化した'); }
}

if (failed) { console.log(`\n${failed} 件失敗`); process.exit(1); }
console.log('\nPASS arena draft validation（Node DOMスタブ上のシミュレーション）');
