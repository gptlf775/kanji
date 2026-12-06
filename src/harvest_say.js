// 음성 버튼이 speak()에 넘기는 글을 빠짐없이 모음 → src/say_items.json
// 앱(index.html)의 활용 엔진·한 장 정리 자료를 그대로 실행해서, 화면에 실제로 나오는 글과 같게 만듦
// 형식: [[열쇠(앱이 speak에 넘기는 글), 종류, 표기, 읽기]]  종류: w(단어 표기|읽기) s(문장, 읽기 있음) k(가나만) g(한 장 공략: 발음형)
// 사용: node src/harvest_say.js
const fs = require('fs'), vm = require('vm'), path = require('path');
const ROOT = path.join(__dirname, '..');
global.window = global;
const load = f => vm.runInThisContext(fs.readFileSync(path.join(ROOT, 'data', f), 'utf8'));
const idx = fs.readFileSync(path.join(ROOT, 'data', 'index.js'), 'utf8'); vm.runInThisContext(idx);
for (const g of window.KANJI_AVAILABLE) load(`g${g}.js`);
['gram.js', 'vocab.js', 'kana.js', 'bunpo.js'].forEach(load);
const src = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8').replace(/\r\n/g, '\n');   // index.html 은 CRLF
const cut = (a, endRe) => { const i = src.indexOf(a); const rest = src.slice(i); const m = rest.match(endRe); return rest.slice(0, m.index + m[0].length); };
vm.runInThisContext(src.match(/const kata2hira = .*\n/)[0].replace('const ', 'global.').replace(/^/, ''));
vm.runInThisContext(cut('const SHEETS = (() => {', /\n\}\)\(\);\n/).replace('const SHEETS', 'global.SHEETS'));
vm.runInThisContext(cut('const KANA = {', /\n\};\n/).replace('const KANA', 'global.KANA'));
vm.runInThisContext(cut('const KSETS = {', /\nconst KSP = \{[\s\S]*?\n\};\n/).replace('const KSETS', 'global.KSETS').replace('const KSP', 'global.KSP'));
vm.runInThisContext(cut('const GROW = {', /\nfunction conjAdj[\s\S]*?\n\}\n/).replace(/^const (\w+)/gm, 'global.$1 =').replace(/^global\.(\w+) = =/gm, 'global.$1 =').replace(/^function (\w+)/gm, 'global.$1 = function $1'));

const out = new Map();     // 열쇠 → [종류, 표기, 읽기]
const add = (key, kind, w, y) => { if (key && !out.has(key)) out.set(key, [kind, w, y]); };
const isKana = s => /^[ぁ-ゖァ-ヺー]+$/.test(s);
const kanaKey = y => add(y, 'k', y, y);
// ① 한자 카드: 읽기 버튼·핵심 읽기 문제(가나) · 예시 단어(표기|읽기) · 주의할 읽기(가나) · 예문(문장)
for (const g of Object.keys(window.KANJI_GRADES)) for (const it of window.KANJI_GRADES[g].items) {
  for (const r of it.rd) kanaKey(kata2hira(r.stem + r.okuri));
  for (const e of it.ex) add(`${e.w}|${e.y}`, 'w', e.w, e.y);
  for (const c of it.caution || []) kanaKey(c.y);
  for (const c of it.sp || []) kanaKey(c.y);
  for (const s of it.sent || []) add(s.j, 's', s.j, s.y);
}
// ② 단어장: 단어(표기|읽기) · 활용표(동사·형용사) 읽기
const VG = {};
for (const x of VOCAB.words) {
  add(`${x[0]}|${x[1]}`, 'w', x[0], x[1]);
  if (x[2] === 'v' && x[5]) VG[x[0] + '|' + x[1]] = ['v', x[0], x[1], x[5]];
  if (x[2] === 'i' || x[2] === 'na') VG[x[0] + '|' + x[1]] = [x[2], x[0], x[1], x[2]];
}
// ③ 활용어: 탭 예문 · 동사·형용사 목록 활용표 · 대표 동사 · 활용형 연습(사전형 읽기·활용형 읽기) · 부사
const secEx = []; for (const t of GRAM.tabs) for (const s of t.secs || []) for (const e of s.ex || []) secEx.push(e);
for (const [j, y] of secEx) add(j, 's', j, y);
for (const v of GRAM.verbs) VG[v[0] + '|' + v[1]] = ['v', v[0], v[1], v[2]];
for (const a of GRAM.adjs) VG[a[0] + '|' + a[1]] = [a[2], a[0], a[1], a[2]];
for (const d of GRAM.demo || []) VG[d[0] + '|' + d[1]] = ['v', d[0], d[1], d[2]];
let nForms = 0;
for (const [t, w, y, g] of Object.values(VG)) {
  kanaKey(y);
  const R = t === 'v' ? conjVerb(w, y, g) : conjAdj(w, y, t);
  for (const k in R) { const r = R[k][1]; if (!r || r === '—') continue; kanaKey(r.replace('＋명사', '')); nForms++; }
}
for (const a of GRAM.advs || []) { kanaKey(a[1]); add(`${a[0]}|${a[1]}`, 'w', a[0], a[1]); }
// ④ 문법장: 예문 · 빈칸 정답 문장(읽기로 speak)
for (const p of BUNPO.items) {
  for (const e of p.ex) add(e[0], 's', e[0], e[1]);
  if (p.qz) { const full = p.qz[0].replace('（　　）', p.qz[1]); add(p.qz[3], 's', full, p.qz[3]); add(full, 's', full, p.qz[3]); }
}
// ⑤ 한 장 정리 · 가나(글자는 'ー'를 붙여 늘여 읽음 — speakKana) · 가나 연습 낱말
const isKanaUnit = s => /^[ぁ-ゖァ-ヺ][ぁぃぅぇぉゃゅょァィゥェォャュョ]?$/.test(s);
for (const sh of SHEETS) {
  for (const s of sh.sec || []) for (const [w, y] of s.rows) kanaKey(y);
  for (const c of sh.counters || []) for (const y of c.ys) kanaKey(y);
}
for (const [k, h, w] of KANA.gairai) { kanaKey(w); add(k + 'ー', 'k', k + 'ー', k + 'ー'); }
const units = [...KSETS.seion, ...KSETS.daku, ...KSETS.yoon];
for (const u of units) { add(u + 'ー', 'k', u + 'ー', u + 'ー'); const kt = u.replace(/[ぁ-ゖ]/g, c => String.fromCharCode(c.charCodeAt(0) + 0x60)); add(kt + 'ー', 'k', kt + 'ー', kt + 'ー'); }
for (const w of [...KSP.hira, ...KSP.kata]) kanaKey(w);
// ⑥ 한 장 공략(꾹 누르기): 앱의 한 장 공략 코드(GSHEETS)를 그대로 돌려 모든 data-y(읽기)를 모음 → say.json 발음형(조사 は = ワ)이 있으면 그것으로
//    (say.json 에는 は·へ가 든 것만 있어서, 예전에는 나머지 402개가 녹음 없이 기본 음성으로 나왔음)
const sayj = path.join(ROOT, 'data', 'sheets', 'say.json');
const SAYJ = fs.existsSync(sayj) ? JSON.parse(fs.readFileSync(sayj, 'utf8')) : {};
vm.runInThisContext(src.match(/const esc = .*\n/)[0].replace('const esc', 'global.esc'));
const gsSrc = cut('const GS_W = ', /\nlet GSV = /).replace(/\nlet GSV = $/, '\n');
vm.runInThisContext(gsSrc.replace(/^const (\w+)/gm, 'global.$1').replace(/^function (\w+)/gm, 'global.$1 = function $1'));
let nGs = 0;
for (const g of GSHEETS) for (const m of g.html().matchAll(/data-y="([^"]*)"/g)) {
  const t = m[1].replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>');
  if (!t) continue; nGs++; add(t, 'g', t, SAYJ[t] || t);
}
for (const [t, v] of Object.entries(SAYJ)) add(t, 'g', t, v);
// ⑦ 독해연습: 짧은 글·중간 글 지문 전체 (정보 찾기 표는 읽어 주지 않음)
if (fs.existsSync(path.join(ROOT, 'data', 'dokkai.js'))) {
  load('dokkai.js');
  for (const d of DOKKAI.items) if (d.t !== 'info') add(d.text, 's', d.text.replace(/\n/g, ''), d.y.replace(/\n/g, ' '));
}
// ⑧ N4 항목별 연습(n4.html): 한자읽기 낱말·예문(src/n4_say.json — build_n4drill.py) + 손으로 쓴 문법·문장 만들기·글의 문법 완성문
//    열쇠는 n4.html 의 n4Full* 과 같은 규칙 (빈칸에 정답을 넣고 띄어쓰기를 뺀 문장) — 종류 j = 글 그대로 읽힘
const n4say = path.join(__dirname, 'n4_say.json');
if (fs.existsSync(n4say)) for (const [k, kind, w, y] of JSON.parse(fs.readFileSync(n4say, 'utf8'))) add(k, kind, w, y);
{
  const n4 = fs.readFileSync(path.join(ROOT, 'n4.html'), 'utf8').replace(/\r\n/g, '\n');
  const grab = name => vm.runInThisContext('(' + n4.match(new RegExp('const ' + name + ' = (\\[[\\s\\S]*?\\n\\]);\\n'))[1] + ')');
  const G = grab('G'), S = grab('S'), P = grab('P');
  const strip = s => s.replace(/[\s　]/g, '');
  for (const g of G) { const t = strip(g[0].replace('（　）', g[1][0])); add(t, 'j', t, t); }
  for (const s of S) { const t = strip(s[0] + s[1].join('') + s[2]); add(t, 'j', t, t); }
  for (const ps of P) { const t = strip(ps.p.map(x => x.replace(/\{(\d)\}/g, (m, d) => ps.q[d - 1][0][0])).join('')); add(t, 'j', t, t); }
}
// ⑨ SJPT 모의고사(sjpt.html): 질문·모범 답·그림 문제 글 — sjpt.html 의 ==SJ-DATA== 부분을 그대로 돌려 sjAll() 을 받음
//    [열쇠(화면 글), 음성에 넣을 글] — 둘이 같으면 j(글 그대로, J_FIX 적용), 다르면 g(숫자·조수사를 가나로 바꾼 글)
{
  const sj = fs.readFileSync(path.join(ROOT, 'sjpt.html'), 'utf8').replace(/\r\n/g, '\n');
  const body = sj.slice(sj.indexOf('// ==SJ-DATA=='), sj.indexOf('// ==SJ-END=='));
  const all = vm.runInThisContext('(() => {\n' + body + '\nreturn sjAll();\n})()');
  let n = 0; for (const [k, t] of all) { if (!out.has(k)) n++; add(k, k === t ? 'j' : 'g', k, t); }
  fs.writeFileSync(path.join(__dirname, 'sjpt_say.json'), JSON.stringify(all.map(a => a[0])));   // 음성 검수(audit_n4audio.py) 대상 목록
  console.log('SJPT 글', all.length, '새 열쇠', n);
}
// ⑩ 차근차근공부(step.html): 예시 낱말·활용형(가나 → k) · 예문(글 그대로 → j, J_FIX 적용)
{
  const sp = fs.readFileSync(path.join(ROOT, 'step.html'), 'utf8').replace(/\r\n/g, '\n');
  const body = sp.slice(sp.indexOf('// ==ST-DATA=='), sp.indexOf('// ==ST-END=='));
  const all = vm.runInThisContext('(() => {\n' + body + '\nreturn stAll();\n})()');
  let n = 0; for (const [k] of all) { if (!out.has(k)) n++; add(k, /[一-鿿0-9]/.test(k) ? 'j' : 'k', k, k); }
  fs.writeFileSync(path.join(__dirname, 'step_say.json'), JSON.stringify([...new Set(all.map(a => a[0]))]));
  console.log('차근차근 글', all.length, '새 열쇠', n);
}
add('こんにちは', 's', 'こんにちは', 'こんにちは');

const arr = [...out.entries()].map(([k, v]) => [k, ...v]);
fs.writeFileSync(path.join(__dirname, 'say_items.json'), JSON.stringify(arr));
const c = {}; for (const a of arr) c[a[1]] = (c[a[1]] || 0) + 1;
console.log('음성 열쇠', arr.length, c, '활용형', nForms, '한 장 공략 낱말', nGs);
