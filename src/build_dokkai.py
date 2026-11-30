# -*- coding: utf-8 -*-
"""
📖 독해연습 빌드 + 검증
  입력: src/dokkai_q*.json (AUTHORING_dokkai.md 형식) → 출력: data/dokkai.js (window.DOKKAI) · src/verify_dokkai.txt
  형식 기준(JLPT 공식 「大問のねらい」 jlpt.jp/guideline/pdf/n5.pdf·n4.pdf):
    N5 짧은 글 80자 정도 · 중간 글 250자 정도 · 정보 찾기 250자 정도
    N4 짧은 글 100~200자 · 중간 글 450자 정도 · 정보 찾기 400자 정도
  검사: 필드·길이·문항 수 · 읽기(y·qy)는 히라가나이고 줄 수가 같은지 · 근거(ev)가 지문에 그대로 있는지
        · 오답 3개가 서로 다르고 정답과 다른지 · 급수 밖 단어(경고) · 읽기를 형태소 분석기와 대조(참고)
  후리가나: 급수를 넘는 한자가 든 낱말에만 자동으로 (jlpt_level.py)
사용: python build_dokkai.py            (전체 빌드)
      python build_dokkai.py --check 파일 (작성 중인 파일 하나만 검사)
"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from build import ROOT, _tagger, analyzer_reading, write_index
from jlpt_level import annotate, kata2hira
sys.stdout.reconfigure(encoding='utf-8')

LEN = {(5, 'short'): (60, 130), (5, 'mid'): (190, 330), (5, 'info'): (150, 330),
       (4, 'short'): (95, 230), (4, 'mid'): (330, 540), (4, 'info'): (260, 480)}
NQ = {'short': (1, 1), 'mid': (2, 3), 'info': (1, 2)}
TNAME = {'short': '짧은 글', 'mid': '중간 글', 'info': '정보 찾기'}
JA = re.compile(r'[぀-ヿ一-鿿]')
plain_len = lambda s: len(re.sub(r'[\s　]', '', s))

def ann_lines(tg, text, y, lv, where, warns, infos, hardall):
    """여러 줄 글: 줄마다 후리가나 → (후리가나 글 또는 None, 맞춤 실패 수)"""
    tl, yl = text.split('\n'), y.split('\n')
    if len(tl) != len(yl): warns.append(f'{where}: 읽기 줄 수 {len(yl)} ≠ 글 줄 수 {len(tl)} (줄마다 읽기를 맞춰 주세요)'); return None
    out, any_ann = [], False
    for t, r in zip(tl, yl):
        if not t.strip(): out.append(t); continue
        ann, hk, hw, ok = annotate(tg, t, r, lv)
        if not ok: infos.append(f'{where}: 읽기 확인 필요 — "{t}" / 작성 "{r}" / 분석기 "{analyzer_reading(tg, t)}"')
        hardall += hw
        out.append(ann or t); any_ann = any_ann or bool(ann)
    return '\n'.join(out) if any_ann else None

def check(items, tg, errors, warns, infos, seen=None):
    seen = seen if seen is not None else set()
    out = []
    for it in items:
        i = it.get('id', '?')
        if i in seen: errors.append(f'{i}: id 중복')
        seen.add(i)
        lv, t = it.get('lv'), it.get('t')
        if lv not in (5, 4) or t not in NQ: errors.append(f'{i}: lv(5·4)·t(short·mid·info) 오류'); continue
        for f in ('title', 'text', 'y', 'ko'):
            if not (it.get(f) or '').strip(): errors.append(f'{i}: "{f}" 비어 있음')
        if errors and errors[-1].startswith(i + ':') and '비어' in errors[-1]: continue
        n = plain_len(it['text']); lo, hi = LEN[(lv, t)]
        if not lo <= n <= hi: warns.append(f'{i}: N{lv} {TNAME[t]} 길이 {n}자 (기준 {lo}~{hi}자)')
        if re.search(r'[一-鿿]', it['y']): errors.append(f'{i}: 읽기 y 에 한자')
        if re.search(r'[ぁ-ゖァ-ヺ]', it['ko']): errors.append(f'{i}: 번역 ko 에 일본 글자')
        qs = it.get('qs') or []
        a, b = NQ[t]
        if not a <= len(qs) <= b: errors.append(f'{i}: {TNAME[t]} 문항 수 {len(qs)} (기준 {a}~{b})')
        hard = []
        f_text = ann_lines(tg, it['text'], it['y'], lv, f'{i} 지문', warns, infos, hard) if tg else None
        o = dict(id=i, lv=lv, t=t, title=it['title'], text=it['text'], y=it['y'], ko=it['ko'], qs=[])
        if f_text: o['f'] = f_text
        for k, q in enumerate(qs, 1):
            w = f'{i} 문{k}'
            need = ('q', 'qy', 'a', 'ch', 'why', 'ev')
            if not all(q.get(x) for x in need): errors.append(f'{w}: 필드 비어 있음 ({", ".join(x for x in need if not q.get(x))})'); continue
            ch = q['ch']
            if not isinstance(ch, list) or len(ch) != 3 or len(set(ch)) != 3 or q['a'] in ch: errors.append(f'{w}: 오답 ch 는 서로 다른 3개, 정답과 달라야 함')
            if q['ev'] not in it['text']: errors.append(f'{w}: 근거 ev 가 지문에 그대로 없음 "{q["ev"]}"')
            if re.search(r'[一-鿿]', q['qy']): errors.append(f'{w}: 질문 읽기 qy 에 한자')
            if len(q['why']) > 160: warns.append(f'{w}: 해설 {len(q["why"])}자 — 짧게')
            lens = [len(q['a'])] + [len(c) for c in ch]
            if max(lens) > 2.2 * max(3, min(lens)) and max(lens) - min(lens) > 8: infos.append(f'{w}: 선택지 길이 차이가 큼 (정답이 눈에 띄지 않게) {lens}')
            qq = dict(q=q['q'], qy=q['qy'], a=q['a'], ch=ch, why=q['why'], ev=q['ev'])
            if tg:
                fq = ann_lines(tg, q['q'], q['qy'], lv, w + ' 질문', warns, infos, hard)
                if fq: qq['fq'] = fq
                fc = []
                for c in [q['a']] + ch:
                    fa = annotate(tg, c, analyzer_reading(tg, c), lv)[0] if JA.search(c) else None
                    fc.append(fa or c)
                if fc != [q['a']] + ch: qq['fc'] = fc
            o['qs'].append(qq)
        hard = sorted(set(hard))
        if hard: warns.append(f'{i}: N{lv} 단어장 밖 단어 {"·".join(hard)} — 같은 급수의 쉬운 말로 (꼭 필요하면 남기고 why 에 뜻)')
        out.append(o)
    return out

def load_parts():
    items = []
    for f in sorted(os.listdir(HERE)):
        if re.match(r'^dokkai_q\d+\.json$', f):
            items += json.load(open(os.path.join(HERE, f), encoding='utf-8-sig'))['items']
    return items

def main(argv):
    tg = _tagger(); errors, warns, infos = [], [], []
    if argv and argv[0] == '--check':
        items = json.load(open(argv[1], encoding='utf-8-sig'))['items']
        check(items, tg, errors, warns, infos)
        print(f'{argv[1]}: {len(items)}지문 · 오류 {len(errors)} · 경고 {len(warns)} · 참고 {len(infos)}')
        for x in errors: print('ERR', x)
        for x in warns: print('WARN', x)
        for x in infos: print('INFO', x)
        return 1 if errors else 0
    items = load_parts()
    out = check(items, tg, errors, warns, infos)
    order = {('short'): 0, 'mid': 1, 'info': 2}
    out.sort(key=lambda o: (-o['lv'], order[o['t']], o['id']))
    from collections import Counter
    c = Counter((o['lv'], o['t']) for o in out)
    rep = [f'[독해] 지문 {len(out)} · 문항 {sum(len(o["qs"]) for o in out)} · ' + ' · '.join(f'N{lv} {TNAME[t]} {c[(lv, t)]}' for lv in (5, 4) for t in ('short', 'mid', 'info'))
           + f' · 오류 {len(errors)} · 경고 {len(warns)} · 참고 {len(infos)}']
    rep += ['ERR ' + x for x in errors] + ['WARN ' + x for x in warns] + ['INFO ' + x for x in infos]
    open(os.path.join(HERE, 'verify_dokkai.txt'), 'w', encoding='utf-8').write('\n'.join(rep) + '\n')
    print('\n'.join(rep[:1 + len(errors) + len(warns)]))
    if errors: return 1
    js = 'window.DOKKAI=' + json.dumps(dict(items=out), ensure_ascii=False, separators=(',', ':')) + ';\n'
    open(os.path.join(ROOT, 'data', 'dokkai.js'), 'w', encoding='utf-8').write(js)
    write_index()
    print('data/dokkai.js', len(js.encode()), 'bytes')
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
