# -*- coding: utf-8 -*-
"""
한자 요약 색인 → data/kidx.js  (차근차근공부 step.html 등 다른 페이지에서 한자를 누르면 보여 줄 요약)
  window.KIDX = { 한자: [학년, 음훈, 뜻, 핵심 읽기("イチ · ひと-つ"), [[단어, 읽기, 뜻], …최대 3]] }
  핵심 읽기는 앱(index.html coreReadings)과 같은 규칙: core 가 있으면 그것, 없으면 예시 단어에 많이 쓰인 읽기 2개
사용: python src/build_kidx.py   (data/g*.js 를 바꾼 뒤 다시 실행)
"""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)

def load_grade(n):
    p = os.path.join(ROOT, 'data', f'g{n}.js')
    if not os.path.exists(p): return None
    s = open(p, encoding='utf-8').read()
    s = s[s.index(';') + 1:]                      # 앞의 window.KANJI_GRADES=…||{}; 건너뜀
    return json.loads(s[s.index('=') + 1:].rstrip().rstrip(';'))

def core(it):
    if it.get('core'): return [r for r in it['rd'] if r['r'] in it['core']]
    cnt = {}
    for e in it['ex']:
        if not e.get('rare'): cnt[e['r']] = cnt.get(e['r'], 0) + 1
    rs = [r for r in it['rd'] if cnt.get(r['r'])]
    rs.sort(key=lambda r: -cnt[r['r']])
    return rs[:2]

out = {}
for g in range(1, 12):
    G = load_grade(g)
    if not G: continue
    for it in G['items']:
        if it['k'] in out: continue
        ex = [e for e in it['ex'] if e.get('cm') and not e.get('rare')] or [e for e in it['ex'] if not e.get('rare')]
        out[it['k']] = [it.get('g', g), it.get('hun', ''), it.get('m', ''), ' · '.join(r['r'] for r in core(it)),
                        [[e['w'], e['y'], e.get('m', '')] for e in ex[:3]]]
js = 'window.KIDX=' + json.dumps(out, ensure_ascii=False, separators=(',', ':')) + ';\n'
open(os.path.join(ROOT, 'data', 'kidx.js'), 'w', encoding='utf-8').write(js)
print('한자', len(out), '·', round(len(js.encode()) / 1024), 'KB')
