# -*- coding: utf-8 -*-
"""
📝 N4 모의고사 항목별 무한 연습 자료 → data/n4drill.js (window.N4D)
  K 한자읽기: 대상 낱말 = N4 한자읽기 기출 한자어(n4.html 의 V) + 단어장 N5·N4 + 한자 카드 예시 단어(N5·N4 한자만)
     문장 = 앱의 예문(한자 카드·문법장·독해·활용어)에서 그 낱말이 나온 곳 (활용형 포함, 읽기는 작성 읽기와 대조)
     오답 = 정답과 한 군데만 다른 헷갈리는 읽기: 같은 한자의 다른 음·훈(r) · 장음(l) · 탁음(d) · 촉음(s) · 요음(y)
            JMdict 에 있는 그 표기의 다른 읽기는 오답에서 뺌 (정답이 둘이 되지 않게)
  C 글의 문법(접속사): 독해 지문에서 문장 첫 접속사를 빈칸으로 — 보기는 뜻이 다른 묶음에서만
사용: python src/build_n4drill.py
"""
import json, os, re, sys, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from build import _tagger, ROOT, write_index
from jlpt_level import annotate, tokens_with_reading, kanji_levels, kata2hira, HAN
from build_bunpo import split_ann, RUBY
sys.stdout.reconfigure(encoding='utf-8')
REF = os.path.join(os.path.dirname(ROOT), '일본어한자_원천데이터')
ALLK = re.compile(r'^[一-鿿々〆ヶ]+$')

def load_js(name, var):
    s = open(os.path.join(ROOT, 'data', name), encoding='utf-8').read()
    if s.startswith('window.KANJI_GRADES='):   # g1.js 등: window.KANJI_GRADES=…||{};window.KANJI_GRADES[1]={…};
        s = s[s.index(';') + 1:]
    return json.loads(s[s.index('=') + 1:].rstrip().rstrip(';'))

# ── 읽기 자료 ──
def load_furigana():
    FG, RD = {}, {}
    for x in json.load(open(os.path.join(REF, 'JmdictFurigana.json'), encoding='utf-8-sig')):
        FG[(x['text'], x['reading'])] = [(f['ruby'], f.get('rt')) for f in x['furigana']]
        RD.setdefault(x['text'], set()).add(x['reading'])
    return FG, RD

def load_kanji_readings():
    """한자별 흔한 읽기 (앱 한자 카드의 읽기 중 드문 읽기 제외) → {한자: (음독들, 훈독 어간들)} — 사전의 드문 읽기(みずか·しろがね)는 오답으로 쓰지 않음"""
    R = {}
    for g in range(1, 12):
        try: D = load_js(f'g{g}.js', 'K')
        except FileNotFoundError: continue
        for it in D['items']:
            on = [kata2hira(r['stem']) for r in it.get('rd', []) if r['on'] and not r.get('rare')]
            kun = [r['stem'] for r in it.get('rd', []) if not r['on'] and not r.get('rare')]
            R[it['k']] = (list(dict.fromkeys(on)), list(dict.fromkeys(kun)))
    return R

# ── 헷갈리는 오답 만들기 ──
DAK = dict(zip('かきくけこさしすせそたてとはひふへほ', 'がぎぐげござじずぜぞだでどばびぶべぼ'))
DAK.update({v: k for k, v in list(DAK.items())})
HAN_P = dict(zip('はひふへほ', 'ぱぴぷぺぽ')); HAN_P.update({v: k for k, v in list(HAN_P.items())})
VOW = {}
for v, row in zip('aiueo', ['あかさたなはまやらわがざだばぱ', 'いきしちにひみりぎじぢびぴ', 'うくすつぬふむゆるぐずづぶぷ', 'えけせてねへめれげぜでべぺ', 'おこそとのほもよろをごぞどぼぽ']):
    for c in row: VOW[c] = v
for c in 'ゃ': VOW[c] = 'a'
for c in 'ゅ': VOW[c] = 'u'
for c in 'ょ': VOW[c] = 'o'
SMALL = dict(zip('やゆよ', 'ゃゅょ')); BIG = {v: k for k, v in SMALL.items()}
I_ROW = set('きしちにひみりぎじびぴ')
KSTP = set('かきくけこさしすせそたちつてとぱぴぷぺぽ')
BAD = re.compile(r'^[んっゃゅょー]|っ$|っ[あいうえおなにぬねのまみむめもやゆよらりるれろわをんっ]|[ゃゅょ][ゃゅょ]|^[をゐゑ]|ぢ|づ')

def undak(s):
    c = s[:1]
    if c in 'がぎぐげござじずぜぞだでどばびぶべぼ': return DAK[c] + s[1:]
    if c in 'ぱぴぷぺぽ': return HAN_P[c] + s[1:]
    return s
def forms(rt):
    """읽기 rt 의 원형 후보 (연탁 ぎょう→きょう, 촉음 しゅっ→しゅつ)"""
    f = {rt, undak(rt)}
    if rt.endswith('っ'): f |= {rt[:-1] + x for x in 'つくちき'} | {undak(rt[:-1]) + x for x in 'つくちき'}
    return f
def seg_kind(rb, rt, KR):
    if len(rb) != 1 or rb not in KR: return 'x'
    on, kun = KR[rb]
    if forms(rt) & set(on): return 'on'
    if forms(rt) & set(kun): return 'kun'
    return 'x'

def seg_variants(rt, nxt, kind, first):
    """한자 하나의 읽기 rt 를 바꾼 후보 [(새 읽기, 종류)] — 장음 넣고 빼기는 음독에만 (訓読 あるく→あるうく 같은 엉뚱한 보기 방지)"""
    out = []
    if kind != 'on':     # 훈독: とお↔とう(通る·遠い), おお↔おう(大きい), 첫 박 늘이기(ちかい→ちいかい) — 실제 시험에 나오는 함정
        for i in range(1, len(rt)):
            if rt[i] == 'お' and VOW.get(rt[i - 1]) == 'o': out.append((rt[:i] + 'う' + rt[i + 1:], 'l'))
            if rt[i] == 'う' and VOW.get(rt[i - 1]) == 'o' and i < len(rt) - 1: out.append((rt[:i] + 'お' + rt[i + 1:], 'l'))
        if len(rt) >= 2 and rt[0] not in 'あいうえお' and rt[1] not in 'ゃゅょぁぃぅぇぉっんーいうお' and VOW.get(rt[0]) in ('i', 'u', 'e', 'o'):
            out.append((rt[0] + {'i': 'い', 'u': 'う', 'e': 'い', 'o': 'う'}[VOW[rt[0]]] + rt[1:], 'l'))
    if kind == 'on':
        if len(rt) >= 2 and rt[-1] == 'う' and VOW.get(rt[-2]) in ('o', 'u'): out.append((rt[:-1], 'l'))
        if len(rt) >= 2 and rt[-1] == 'い' and VOW.get(rt[-2]) == 'e': out.append((rt[:-1], 'l'))
        if rt[-1] not in 'ういんっつくちき' and VOW.get(rt[-1]) in ('o', 'u'): out.append((rt + 'う', 'l'))
        if rt[-1] not in 'ういんっつくちき' and VOW.get(rt[-1]) == 'e': out.append((rt + 'い', 'l'))
    c0 = rt[0]
    if c0 in DAK: out.append((DAK[c0] + rt[1:], 'd0' if first else 'd'))
    if c0 in HAN_P: out.append((HAN_P[c0] + rt[1:], 'd0' if first else 'd'))
    if rt[-1] == 'っ':
        out += [(rt[:-1] + 'つ', 's'), (rt[:-1] + 'く', 's'), (rt[:-1], 's')]
    elif rt[-1] in 'つくち' and len(rt) >= 2 and nxt and nxt in KSTP:
        out.append((rt[:-1] + 'っ', 's'))
    for i, c in enumerate(rt):
        if c in BIG: out.append((rt[:i] + BIG[c] + rt[i + 1:], 'y'))
        if c in SMALL and i > 0 and rt[i - 1] in I_ROW: out.append((rt[:i] + SMALL[c] + rt[i + 1:], 'y'))
    return out

def distractors(segs, KR, valid, rest=''):
    """segs: [(글자, 읽기 또는 None)] (단어 전체) · rest: 활용형 꼬리(가나) — [(오답, 종류)]"""
    rts = [rt if rt else kata2hira(rb) for rb, rt in segs]
    correct = ''.join(rts) + rest
    cand = []
    for i, (rb, rt) in enumerate(segs):
        if not rt or not HAN.search(rb): continue
        nxt = (rts[i + 1][:1] if i + 1 < len(rts) else rest[:1])
        kind = seg_kind(rb, rt, KR)
        for v, t in seg_variants(rt, nxt, kind, i == 0):
            cand.append((''.join(rts[:i]) + v + ''.join(rts[i + 1:]) + rest, t))
        if kind in ('on', 'kun'):
            on, kun = KR[rb]
            alts = on if kind == 'on' else kun
            if len(segs) == 1 and not rest and kind == 'kun': alts = kun + on   # 한 글자 명사(石 いし)는 음독(せき)도 그럴듯한 오답
            for a in alts:          # 같은 종류(음독↔음독, 훈독↔훈독)의 다른 흔한 읽기
                if a and not (forms(rt) & {a}) and len(a) <= len(rt) + 2:
                    cand.append((''.join(rts[:i]) + a + ''.join(rts[i + 1:]) + rest, 'r'))
    seen, out = set(), []
    for c, t in cand:
        base = c[:len(c) - len(rest)] if rest else c
        if c == correct or c in seen or base in valid or BAD.search(c) or len(c) < 2: continue
        seen.add(c); out.append((c, t))
    # 종류가 고루 섞이게 (다른 읽기 → 장음 → 탁음 → 촉음 → 요음 순으로 돌아가며)
    by = {}
    for c, t in out: by.setdefault(t, []).append(c)
    pick, order = [], ['r', 'l', 'd', 's', 'y', 'd0']
    while len(pick) < 8 and any(by.get(t) for t in order):
        for t in order:
            if by.get(t) and len(pick) < 8: pick.append([by[t].pop(0), 'd' if t == 'd0' else t])
    return pick

def find_segs(w, y, FG, KR):
    """낱말의 한자별 읽기 나누기: JMdict 후리가나 → 없으면 だ·する 떼고 → 그래도 없으면 한 글자씩 흔한 읽기로 맞춤(二台·何枚)"""
    if (w, y) in FG: return FG[(w, y)]
    for suf in ('だ', 'する'):
        if w.endswith(suf) and y.endswith(suf) and (w[:-len(suf)], y[:-len(suf)]) in FG:
            return FG[(w[:-len(suf)], y[:-len(suf)])] + [(suf, None)]
    out, rest = [], y
    for ch in w:
        if not HAN.match(ch):
            if not rest.startswith(kata2hira(ch)): return None
            out.append((ch, None)); rest = rest[1:]; continue
        on, kun = KR.get(ch, ([], []))
        hit = sorted((f for r in on + kun for f in forms_all(r) if rest.startswith(f)), key=len, reverse=True)
        if not hit: return None
        out.append((ch, hit[0])); rest = rest[len(hit[0]):]
    return out if not rest else None
def forms_all(r):
    """읽기 r 의 연탁·촉음 형태들 (はい→ばい·ぱい, いち→いっ)"""
    f = {r}
    c = r[:1]
    if c in DAK and c not in 'がぎぐげござじずぜぞだでどばびぶべぼ': f.add(DAK[c] + r[1:])
    if c in HAN_P and c in 'はひふへほ': f.add(HAN_P[c] + r[1:])
    if r[-1:] in 'つくちき' and len(r) >= 2: f.add(r[:-1] + 'っ')
    return f

# 같은 꼬리의 낱말이 단어장에 적어 자동으로 못 만드는 기출어 — 실제 낱말의 읽기로 직접 (표기는 해설용)
MANUAL = {('待つ', 'まつ'): [('もつ', '持つ'), ('たつ', '立つ'), ('うつ', '打つ'), ('かつ', '勝つ')],
          ('持つ', 'もつ'): [('まつ', '待つ'), ('たつ', '立つ'), ('うつ', '打つ'), ('かつ', '勝つ')],
          ('売れる', 'うれる'): [('くれる', '暮れる'), ('ぬれる', 'ぬれる'), ('ゆれる', '揺れる'), ('うまれる', '生まれる')],
          ('明るい', 'あかるい'): [('かるい', '軽い'), ('ふるい', '古い'), ('まるい', '丸い'), ('あまい', '甘い')],
          ('開ける', 'あける'): [('あげる', '上げる'), ('あてる', '当てる'), ('かける', 'かける'), ('うける', '受ける')],
          ('起きる', 'おきる'): [('いきる', '生きる'), ('おちる', '落ちる'), ('おりる', '降りる'), ('できる', 'できる')],
          ('終わる', 'おわる'): [('かわる', '変わる'), ('すわる', '座る'), ('さわる', 'さわる'), ('おこる', '怒る')],
          ('死ぬ', 'しぬ'): [('しる', '知る'), ('きる', '切る'), ('すむ', '住む'), ('しく', '敷く')],
          ('泳ぐ', 'およぐ'): [('いそぐ', '急ぐ'), ('ぬぐ', '脱ぐ'), ('そそぐ', '注ぐ'), ('さわぐ', '騒ぐ')],
          ('急ぐ', 'いそぐ'): [('およぐ', '泳ぐ'), ('ぬぐ', '脱ぐ'), ('そそぐ', '注ぐ'), ('さわぐ', '騒ぐ')],
          ('運ぶ', 'はこぶ'): [('よぶ', '呼ぶ'), ('とぶ', '飛ぶ'), ('あそぶ', '遊ぶ'), ('ならぶ', '並ぶ')],
          ('別れる', 'わかれる'): [('わすれる', '忘れる'), ('われる', '割れる'), ('はなれる', '離れる'), ('つかれる', '疲れる')]}

def word_pool(T):
    """다른 낱말의 읽기 묶음: (품사, 꼬리 가나) → [(읽기, 표기)] — 훈독 낱말의 헷갈리는 오답(押す → けす·さす·かす)"""
    P = {}
    for (w, y), t in T.items():
        tail = re.search(r'[ぁ-ゖ]*$', w).group(0)
        cat = t.get('c') or ('i' if tail.endswith('い') and tail else 'v' if tail and tail[-1] in 'うくぐすつぬぶむる' else 'n')
        if cat == 'v' and not t.get('gr'): continue      # 동사는 활용 그룹(5단·1단)을 아는 것만 — 다른 그룹이면 활용형 오답이 없는 말(見る→みります)이 됨
        P.setdefault((cat, tail if cat in ('v', 'i') else '', t.get('gr') if cat == 'v' else ''), []).append((y, w))
    return P

def pool_fill(w, y, t, P, valid, have, need):
    tail = re.search(r'[ぁ-ゖ]*$', w).group(0)
    cat = t.get('c') or ('i' if tail.endswith('い') and tail else 'v' if tail and tail[-1] in 'うくぐすつぬぶむる' else 'n')
    L = P.get((cat, tail if cat in ('v', 'i') else '', t.get('gr') if cat == 'v' else ''), [])
    if cat == 'v' and not t.get('gr'):      # 그룹을 모르는 동사: 같은 꼬리의 아무 그룹 (사전형으로만 쓰임)
        L = [x for k, v in P.items() if k[0] == 'v' and k[1] == tail for x in v]
    sc = []
    for yy, ww in L:
        if ww == w or yy in valid or yy in have or abs(len(yy) - len(y)) > 1 or not HAN.search(ww): continue
        s = (yy[0] == y[0]) * 2 + (len(yy) == len(y)) + (yy[1:2] == y[1:2]) + (yy[-2:] == y[-2:]) * (cat == 'n')
        if s >= 1 or cat in ('v', 'i'): sc.append((-s, sum(map(ord, yy + y)) % 97, yy, ww))
    sc.sort()
    out, seen = [], set(have)
    for _, _, yy, ww in sc:
        if yy in seen: continue
        seen.add(yy); out.append([yy, 'w', ww])
        if len(out) >= need: break
    return out

# ── 대상 낱말 ──
def targets(FG):
    T = {}
    n4 = open(os.path.join(ROOT, 'n4.html'), encoding='utf-8').read()
    vb = re.search(r'const V = `(.*?)`', n4, re.S).group(1)
    for line in vb.strip().split('\n'):
        w, y, m, n = line.split('|')
        w, y = w.split('·')[0], y.split('·')[0]
        T[(w, y)] = dict(w=w, y=y, m=m, n=int(n))
    V = load_js('vocab.js', 'VOCAB')['words']
    KL = kanji_levels()
    ok = lambda w: HAN.search(w) and all(c in KL for c in w if HAN.match(c))
    for x in V:
        w, y, c, k, lv = x[0], x[1], x[2], x[3], x[4]
        if (w, y) in T: T[(w, y)].update(c=c, gr=x[5])
        elif ok(w): T[(w, y)] = dict(w=w, y=y, m=k, n=0, c=c, gr=x[5])
    for g in range(1, 7):
        D = load_js(f'g{g}.js', 'K')
        for it in D['items']:
            for e in it.get('ex', []):
                if e.get('rare') or (e['w'], e['y']) in T or not ok(e['w']) or len(e['w']) < 2: continue
                T[(e['w'], e['y'])] = dict(w=e['w'], y=e['y'], m=e['m'], n=0)
    for t in T.values():          # 활용 꼬리 판단용 (2단 동사 ～える 등): 꼬리 가나
        t.setdefault('c', None)
    # 한 표기에 읽기가 여럿(明日 あした·あす, 十 じゅう·とお, 一日 いちにち·ついたち)이면 대표 읽기 하나만 문제로
    #   대표 = 기출 읽기 → JLPT 단어 목록(N5 먼저) 읽기 → 나머지 (다른 읽기는 오답에서도 빠지므로, 대표가 아니면 '정답이 낯선' 문제가 됨)
    lvof = {}
    for x in V: lvof.setdefault((x[0], x[1]), x[4])
    byw = {}
    for (w, y), t in T.items(): byw.setdefault(w, []).append((w, y))
    for w, keys in byw.items():
        if len(keys) < 2: continue
        best = sorted(keys, key=lambda k: (-T[k]['n'], -(lvof.get(k) or 0), k not in lvof))[0]
        for k in keys:
            if k != best: del T[k]
        T[best]['amb'] = True        # 읽기가 둘 이상 알려진 말 → 낱말만 보여 주면 어느 읽기를 묻는지 모호 → 예문 속에서만 냄
    return T

def sentences():
    """앱의 예문: [(문장, 작성 읽기)]"""
    S = []
    for g in range(1, 11):
        try: D = load_js(f'g{g}.js', 'K')
        except FileNotFoundError: continue
        for it in D['items']:
            for s in it.get('sent', []): S.append((s['j'], s['y']))
    B = load_js('bunpo.js', 'BUNPO')
    for p in B['items']:
        for e in p['ex']: S.append((e[0], e[1]))
        if p.get('qz'): S.append((p['qz'][0].replace('（　　）', p['qz'][1]), p['qz'][3]))
    DK = load_js('dokkai.js', 'DOKKAI')
    for d in DK['items']:
        for t, y in zip(d['text'].split('\n'), d['y'].split('\n')):
            if 6 <= len(t) <= 60 and '・' not in t[:2]: S.append((t, y))
    G = load_js('gram.js', 'GRAM')
    for tb in G['tabs']:
        for sc in tb.get('secs', []):
            for e in sc.get('ex', []): S.append((e[0], e[1]))
    return S

def main():
    tg = _tagger(); FG, RD = load_furigana(); KR = load_kanji_readings()
    T = targets(FG)
    byw = {}
    for (w, y), t in T.items(): byw.setdefault(w, []).append(t)
    S = sentences()
    hits = {}
    for j, y in S:
        if len(j) > 60: continue
        toks, ok = tokens_with_reading(tg, j, y)
        if not ok: continue
        pos = []; p = 0
        for t in toks: pos.append(p); p += len(t[0])
        for i in range(len(toks)):
            for n in (3, 2, 1):            # 잘게 나뉜 복합어(自転+車)는 이어 붙여 찾음
                seg = toks[i:i + n]
                if len(seg) < n: continue
                surf = ''.join(t[0] for t in seg); rd = ''.join(kata2hira(t[1]) for t in seg)
                base = seg[-1][2] if n == 1 else surf
                for t in byw.get(surf, []) + (byw.get(base, []) if n == 1 and base != surf else []):
                    if not HAN.search(surf): continue
                    if surf == t['w'] and rd == t['y']: rest = ''
                    elif n == 1 and base == t['w'] and seg[0][3] in ('動詞', '形容詞'):
                        segs = FG.get((t['w'], t['y']))
                        if not segs: continue
                        kp, kr = '', ''          # 한자 부분(어간)까지의 표기·읽기
                        for rb, rt in segs:
                            if HAN.search(rb) and surf.startswith(kp + rb): kp += rb; kr += rt or rb
                            elif not HAN.search(rb) and surf.startswith(kp + rb) and any(HAN.search(x) for x, _ in segs[segs.index((rb, rt)) + 1:]): kp += rb; kr += rb
                            else: break
                        if not kp or not rd.startswith(kr) or kata2hira(surf[len(kp):]) != rd[len(kr):]: continue
                        # 활용 꼬리(て·た·ます·ない…)까지 밑줄에 넣음: 持っ → 持って, 行き → 行きます (시험처럼, 발음도 끊기지 않게)
                        k2 = i + 1
                        while k2 < len(toks) and k2 < i + 4 and (toks[k2][3] == '助動詞' or (toks[k2][3] == '助詞' and toks[k2][0] in ('て', 'で'))) \
                                and re.fullmatch(r'[ぁ-ゖ]+', toks[k2][0]):
                            surf += toks[k2][0]; rd += kata2hira(toks[k2][1]); k2 += 1
                        rest = rd[len(kr):]
                    else: continue
                    key = (t['w'], t['y'])
                    L = hits.setdefault(key, [])
                    if len(L) >= 4 or any(h[0] == j for h in L): continue
                    s0, e0 = pos[i], pos[i] + len(surf)
                    ann, *_ = annotate(tg, j, y, 4, cuts=(s0, e0))
                    if ann:
                        a, b, c = split_ann(ann, [s0, e0])
                        if RUBY.sub(r'\1', a) != j[:s0] or RUBY.sub(r'\1', c) != j[e0:]: a, c = j[:s0], j[e0:]
                    else: a, c = j[:s0], j[e0:]
                    L.append((j, a, surf, c, rd, rest, y))
    items, nsent, nodist, namb = [], 0, 0, 0
    # 앱 단어장·한자 카드에 같은 표기의 다른 읽기가 있는 말 (학습자가 아는 다른 읽기)
    KNOWN = {}
    for x in load_js('vocab.js', 'VOCAB')['words']: KNOWN.setdefault(x[0], set()).add(x[1])
    for g in range(1, 11):
        try: Dg = load_js(f'g{g}.js', 'K')
        except FileNotFoundError: continue
        for it0 in Dg['items']:
            for e in it0.get('ex', []): KNOWN.setdefault(e['w'], set()).add(e['y'])
    ambiguous = lambda w, y, K: len(K.get(w, set()) - {y}) > 0
    say = []      # 🔊 녹음이 필요한 글 → src/n4_say.json (harvest_say.js 가 읽음): [열쇠, 종류, 표기, 읽기]
    POOL = word_pool(T)
    for (w, y), t in T.items():
        segs = find_segs(w, y, FG, KR) or [(w, y)]
        valid = RD.get(w, set()) | {y} | RD.get(re.sub(r'(だ|する)$', '', w), set())
        d0 = distractors(segs, KR, valid)
        if len(d0) < 5: d0 += pool_fill(w, y, t, POOL, valid, {d[0] for d in d0}, 5 - len(d0))
        for yy, ww in MANUAL.get((w, y), []):
            if yy not in valid and all(yy != d[0] for d in d0): d0.append([yy, 'w', ww if ww != '—' else ''])
        if len(d0) < 3: nodist += 1; continue
        ss = []
        for j, a, surf, c, rd, rest, sy in sorted(hits.get((w, y), []), key=lambda h: len(h[0]))[:3]:
            if rest:
                # 활용형(押して): 어간(마지막 한자까지) 읽기만 바꾸고 활용 꼬리(して)는 그대로
                last = max(k for k, (rb, rt) in enumerate(segs) if HAN.search(rb))
                stem_segs = [(rb, rt) for rb, rt in segs[:last + 1]]
                tail = ''.join(kata2hira(rb) for rb, rt in segs[last + 1:])
                vstem = {v[:len(v) - len(tail)] if tail and v.endswith(tail) else v for v in valid}
                dd = distractors(stem_segs, KR, vstem, rest)
                if len(dd) < 4:      # 활용형에도 다른 낱말 오답을 같은 활용으로 (押して → けして·さして)
                    for yy, tp, ww in pool_fill(w, y, t, POOL, valid, set(), 6) + [[a, 'w', b] for a, b in MANUAL.get((w, y), [])]:
                        if tail and yy.endswith(tail):
                            cand = yy[:len(yy) - len(tail)] + rest
                            if cand != rd and all(cand != x[0] for x in dd): dd.append([cand, 'w', ww])
                        if len(dd) >= 5: break
                if len(dd) < 3: continue
            else: dd = None
            ss.append([a, surf, c, rd] + ([dd] if dd else []))
            say.append([j, 's', j, sy])
            if surf != w: say.append([f'{surf}|{rd}', 'w', surf, rd])   # 🔊 낱말 = 밑줄 친 그 모양 그대로 (押して)
        if t.get('amb') or ambiguous(w, y, KNOWN):
            if not ss: namb += 1; continue          # 예문이 없으면 이 말은 빼고
            amb_only = True
        else: amb_only = False
        nsent += bool(ss)
        say.append([f'{w}|{y}', 'w', w, y])
        it = dict(w=w, y=y, m=t['m'], n=t['n'], g=[[rb, rt or ''] for rb, rt in segs if HAN.search(rb)], d=d0, s=ss)
        if amb_only: it['so'] = 1          # 앱: 이 말은 낱말만 따로 내지 않고 예문으로만
        items.append(it)
    # ── 글의 문법(접속사): 독해 지문에서 문장 첫 접속사 ──
    GROUPS = {'역접': ['でも', 'しかし', 'けれども', 'だが', 'ところが'], '결과': ['それで', 'だから', 'ですから', 'そこで'],
              '첨가': ['それに'], '계기': ['すると'], '예시': ['たとえば'], '선택': ['それとも']}
    FAR = {'역접': ['결과', '첨가', '예시', '선택'], '결과': ['역접', '예시', '선택', '계기'], '첨가': ['역접', '선택', '예시'],
           '계기': ['역접', '예시', '선택'], '예시': ['역접', '결과', '선택', '계기']}
    WHY = {'역접': '앞과 반대되는 내용이 이어짐 → 역접', '결과': '앞이 이유, 뒤가 그 결과 → 순접(그래서)', '첨가': '같은 방향의 내용을 덧붙임 → 첨가(게다가)',
           '계기': '앞의 행동 바로 뒤에 일어난 일 → すると(그러자)', '예시': '앞 내용의 예를 듦 → たとえば'}
    cloze = []
    DK = load_js('dokkai.js', 'DOKKAI')
    for d in DK['items']:
        if d['t'] == 'info': continue
        txt = d['text']
        for gname, words in GROUPS.items():
            if gname not in FAR: continue
            for wd in words:
                for m in re.finditer(r'(^|[。」\n])\s*(' + wd + r')、', txt):
                    s0 = m.start(2)
                    if txt[s0 - 1:s0] == 'も' : continue
                    rng = random.Random(len(cloze) * 31 + s0)
                    far = [x for g2 in FAR[gname] for x in GROUPS[g2][:2]]
                    rng.shuffle(far)
                    opts = [wd]
                    used = {gname}
                    for x in far:
                        g2 = next(k for k, v in GROUPS.items() if x in v)
                        if g2 in used: continue
                        used.add(g2); opts.append(x)
                        if len(opts) == 4: break
                    if len(opts) < 4: continue
                    cloze.append(dict(id=d['id'], lv=d['lv'], title=d['title'], text=txt, at=s0, a=wd, o=opts, why=WHY[gname], ko=d['ko']))
    json.dump(say, open(os.path.join(HERE, 'n4_say.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    out = dict(K=items, C=cloze)
    js = 'window.N4D=' + json.dumps(out, ensure_ascii=False, separators=(',', ':')) + ';\n'
    open(os.path.join(ROOT, 'data', 'n4drill.js'), 'w', encoding='utf-8').write(js)
    write_index()
    from collections import Counter
    tc = Counter(d[1] for it in items for d in it['d'])
    print(f'한자읽기 낱말 {len(items)} (기출 {sum(1 for i in items if i["n"])}) · 예문 있는 낱말 {nsent} · 오답 부족으로 뺀 낱말 {nodist} · 읽기가 여럿인데 예문이 없어 뺀 낱말 {namb} · 예문으로만 내는 낱말 {sum(1 for i in items if i.get("so"))} · 오답 종류 {dict(tc)}')
    print(f'글의 문법(접속사) {len(cloze)}문항 · {len(js.encode()) / 1e3:.0f}KB')
    rnd = random.Random(7)
    for it in rnd.sample(items, 15) + [i for i in items if i['w'] in ('押す', '赤い', '考える', '海', '紙', '地理', '特別だ', '二台', '待つ', '通る', '遠い', '習う')]:
        s = it['s'][0] if it['s'] else None
        print(' ', it['w'], it['y'], '→', [d[0] + d[1] for d in it['d'][:6]], '|', (s[0] + '[' + s[1] + ']' + s[2] + ' ' + s[3] + ' ' + str([d[0] for d in s[4]][:4] if len(s) > 4 else '')) if s else '-')

if __name__ == '__main__':
    main()
