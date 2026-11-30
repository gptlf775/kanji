# -*- coding: utf-8 -*-
"""
JLPT 수준 검사·후리가나 (문법장 예문·빈칸 문제·독해 지문 공용)
  한자 급수: KANJIDIC2 의 옛 JLPT 급수 — 4급 103자 = N5, 3급 181자 = N4 (공식 목록은 2010년 이후 비공개, 널리 쓰는 비공식 기준)
  단어 급수: data/vocab.js (JLPT N5·N4 단어 목록 + 보충) 의 lv
  후리가나: 그 급수를 넘는 한자가 든 낱말에만 — 읽기는 작성자가 쓴 문장 읽기(y)와 형태소 분석기를 맞춰서 정함
  표기: '{漢字|かんじ}' — 앱이 <ruby>로 바꿔 보여 줌 (음성·검색에는 원래 문장을 씀)
"""
import json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REF = os.path.join(os.path.dirname(ROOT), '일본어한자_원천데이터')
HAN = re.compile(r'[一-鿿々〆ヶ]')
kata2hira = lambda s: ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in s)

_KL = None
def kanji_levels():
    """{한자: 5 또는 4} — 옛 4급 → N5, 옛 3급 → N4"""
    global _KL
    if _KL is None:
        s = open(os.path.join(REF, 'kanjidic2.xml'), encoding='utf-8').read()
        _KL = {}
        for lit, body in re.findall(r'<literal>(.)</literal>(.*?)</character>', s, re.S):
            m = re.search(r'<jlpt>(\d)</jlpt>', body)
            if m and m.group(1) in '43': _KL[lit] = 5 if m.group(1) == '4' else 4
    return _KL

def kanji_ok(c, lv):
    """한자 c 를 N{lv} 수준에서 그냥 써도 되는지 (N4 는 N5 한자 포함)"""
    k = kanji_levels().get(c)
    return k is not None and k >= lv

_VL = None
def vocab_levels():
    """{표기 또는 읽기: 가장 쉬운 급수(5·4)} — 단어장 + 활용어 목록"""
    global _VL
    if _VL is None:
        _VL = {}
        s = open(os.path.join(ROOT, 'data', 'vocab.js'), encoding='utf-8').read()
        for x in json.loads(s[s.index('=') + 1:].rstrip().rstrip(';'))['words']:
            for key in (x[0], x[1], x[0][:-2] if x[0].endswith('する') else None):
                if key: _VL[key] = max(_VL.get(key, 0), x[4])
    return _VL

def _ruby_token(surf, read):
    """낱말 하나: 한자 덩어리에만 읽기 → '{食|た}べ' 꼴. 맞출 수 없으면 낱말 전체에 읽기"""
    parts = re.findall(r'[一-鿿々〆ヶ]+|[^一-鿿々〆ヶ]+', surf)
    pat = ''.join('(.+?)' if HAN.match(p) else re.escape(kata2hira(p)) for p in parts)
    m = re.fullmatch(pat, kata2hira(read))
    if not m: return '{' + surf + '|' + kata2hira(read) + '}'
    out, g = [], iter(m.groups())
    for p in parts: out.append('{' + p + '|' + next(g) + '}' if HAN.match(p) else p)
    return ''.join(out)

def tokens_with_reading(tg, jp, y):
    """[(표면, 읽기(히라가나), 기본형, 품사)] — 읽기는 작성 읽기 y 기준 (분석기 읽기는 우선 후보로만)"""
    toks = []
    for w in tg(jp):
        f = w.feature; kana = getattr(f, 'kana', None)
        ana = kata2hira(kana) if kana and kana != '*' else kata2hira(w.surface)
        base = getattr(f, 'orthBase', None) or getattr(f, 'lemma', None) or w.surface
        kb = getattr(f, 'kanaBase', None) or ''
        toks.append([w.surface, ana, base, getattr(f, 'pos1', ''), getattr(f, 'pos2', ''), kata2hira(kb) if kb != '*' else ''])
    mine = kata2hira(re.sub(r'[\s　]', '', y))
    # 문장 부호는 읽기에 있을 수도 없을 수도 있음 → 선택
    pat = ''
    for s, a, *_ in toks:
        if HAN.search(s) or re.search(r'[0-9０-９]', s):
            pat += '(' + re.escape(a) + '|.+?)'
        elif re.fullmatch(r'[、。！？「」『』（）()【】［］・…,.!?\-ー〜～:：/／＊*※→〇○×%％円¥\s　]+', s) and not re.fullmatch(r'ー+', s):
            pat += '(?:' + re.escape(s) + ')?'
        else:
            pat += re.escape(kata2hira(s))
    m = re.fullmatch(pat, mine)
    if m:
        g = iter(m.groups())
        for t in toks:
            if HAN.search(t[0]) or re.search(r'[0-9０-９]', t[0]): t[1] = next(g)
        return toks, True
    return toks, False

def annotate(tg, jp, y, lv, force=None, cuts=()):
    """문장 jp (읽기 y) 를 N{lv} 수준으로 → (후리가나 붙인 문장 또는 None, 급수 밖 한자 낱말, 급수 밖 단어, 읽기 맞춤 성공 여부)
       force: {낱말 표면: 읽기} — 분석기가 틀리게 나누는 말을 직접 지정
       cuts: 원래 글자 위치 — 이 위치를 넘어 읽기 묶음을 늘이거나 합치지 않음 (빈칸 문제: 빈칸 앞·정답·빈칸 뒤가 섞이면 정답이 새어 나옴)"""
    toks, ok = tokens_with_reading(tg, jp, y)
    VL = vocab_levels()
    out, hardk, hardw = [], [], []
    need = [bool(HAN.search(t[0])) and not all(kanji_ok(c, lv) for c in t[0] if HAN.match(c)) for t in toks]
    # 한 낱말이 잘게 나뉜 경우(日曜+日, 自転+車): 바로 붙은 한자만으로 된 명사·접미 조각도 함께 읽기 (日曜日 전체 위에 にちようび)
    allk = lambda s: bool(re.fullmatch(r'[一-鿿々〆ヶ]+', s))
    starts, p = [], 0
    for t in toks: starts.append(p); p += len(t[0])
    cut = set(cuts)
    for _ in range(2):
        for i in range(len(toks)):
            if need[i] or not allk(toks[i][0]) or toks[i][3] not in ('名詞', '接尾辞', '接頭辞'): continue
            if (i > 0 and need[i - 1] and allk(toks[i - 1][0]) and starts[i] not in cut) or \
               (i + 1 < len(toks) and need[i + 1] and allk(toks[i + 1][0]) and starts[i + 1] not in cut): need[i] = True
    for i, ((s, r, base, pos, pos2, kb), nd) in enumerate(zip(toks, need)):
        if force and s in force: r = force[s]
        piece = _ruby_token(s, r) if nd else s
        if nd: hardk.append(s)
        # 앞 조각 끝의 읽기 묶음과 이 조각 처음의 읽기 묶음을 합침 (自転+車 → {自転車|じてんしゃ}) — 자르는 위치에서는 합치지 않음
        m1 = out and starts[i] not in cut and re.search(r'\{([^|}]+)\|([^}]+)\}$', out[-1])
        m2 = m1 and re.match(r'\{([^|}]+)\|([^}]+)\}', piece)
        if m2:
            out[-1] = out[-1][:m1.start()] + '{' + m1.group(1) + m2.group(1) + '|' + m1.group(2) + m2.group(2) + '}'
            piece = piece[m2.end():]
        out.append(piece)
    # 단어 수준: 잘게 나뉜 복합어(日曜+日, 自転+車, 図書+館)는 이어 붙여 단어장에서 찾음 · 사람·땅 이름(고유명사)·수사는 제외
    covered = set()
    for i in range(len(toks)):
        for n in (4, 3, 2):
            seg = toks[i:i + n]
            if len(seg) < n: continue
            w = ''.join(t[0] for t in seg); wb = ''.join(t[0] for t in seg[:-1]) + seg[-1][2]
            if VL.get(w, 0) >= lv or VL.get(wb, 0) >= lv: covered.update(range(i, i + n)); break
    for i, (s, r, base, pos, pos2, kb) in enumerate(toks):
        if i in covered or pos not in ('名詞', '動詞', '形容詞', '副詞', '形状詞') or not HAN.search(s): continue
        if pos2 in ('固有名詞', '数詞') or re.fullmatch(r'[一-鿿]', s): continue
        best = max(VL.get(base, 0), VL.get(s, 0), VL.get(kb, 0))
        if best < lv and pos == '動詞' and len(base) >= 2:     # 가능형(読める·乗れる·勝てる) → 원래 동사(読む·乗る·勝つ)
            E2U = dict(zip('えけげせてねべめれ', 'うくぐすつぬぶむる'))
            if base.endswith('る') and base[-2] in E2U:
                best = max(best, VL.get(base[:-2] + E2U[base[-2]], 0))
            if base.endswith('られる'): best = max(best, VL.get(base[:-3] + 'る', 0))
        if best < lv: hardw.append(s)
    ann = ''.join(out)
    return (ann if hardk else None), hardk, hardw, ok
