# -*- coding: utf-8 -*-
"""
🎧 N4 연습(n4.html) 음성 검수 — 녹음을 Whisper large-v3 로 받아 적어 바른 읽기와 대조
  대상: N4 연습이 재생하는 녹음 중, 음성 엔진에 한자가 그대로 들어간 것 (가나로 넣은 것은 읽기가 틀릴 수 없음)
    · 한자읽기 낱말·밑줄 모양·예문 (src/n4_say.json) · 문법장 빈칸 정답문 · 손으로 쓴 문장(j) · 독해 지문
  바른 읽기: 작성한 읽기(y) — 손으로 쓴 문장(j)은 형태소 분석기 읽기에 J_FIX 를 반영
  결과: src/audit_n4audio.jsonl (이어서 하기) · src/audit_n4audio.txt (닮은 정도 낮은 순)
사용: python src/audit_n4audio.py
"""
import difflib, hashlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from build import _tagger, analyzer_reading, kata2hira, ROOT
from build_clips import tts_of, J_FIX
PUNCT = re.compile(r'[\s。、．，,.!！?？「」『』…・〜～\-"\'“”‘’()（）:：;；ー]')
norm = lambda s: PUNCT.sub('', kata2hira(s))
LOG = os.path.join(HERE, 'audit_n4audio.jsonl')

def load_js(name):
    s = open(os.path.join(ROOT, 'data', name), encoding='utf-8').read()
    return json.loads(s[s.index('=') + 1:].rstrip().rstrip(';'))

def jobs(tg):
    items = {k: (kind, w, y) for k, kind, w, y in json.load(open(os.path.join(HERE, 'say_items.json'), encoding='utf-8'))}
    scope = {k for k, *_ in json.load(open(os.path.join(HERE, 'n4_say.json'), encoding='utf-8'))}
    scope |= {k for k, (kind, w, y) in items.items() if kind == 'j'}
    scope |= {p['qz'][3] for p in load_js('bunpo.js')['items'] if p.get('qz')}
    scope |= {d['text'] for d in load_js('dokkai.js')['items'] if d['t'] != 'info'}
    sj = os.path.join(HERE, 'sjpt_say.json')                 # SJPT 모의고사(sjpt.html) 질문·모범 답·그림 문제
    if os.path.exists(sj): scope |= set(json.load(open(sj, encoding='utf-8')))
    J = dict(J_FIX)
    for k in sorted(scope):
        if k not in items: continue
        kind, w, y = items[k]
        tt = tts_of(tg, kind, w, y, [])
        if not re.search(r'[一-鿿]', tt): continue
        if kind in ('j', 'g'):
            want = analyzer_reading(tg, w if kind == 'j' else tt)
            for a, b in [('わたくし', 'わたし'), ('にっぽん', 'にほん'), ('じゅうそう', 'おもそう'), ('なんを', 'なにを'), ('なんも', 'なにも'), ('せかいちゅう', 'せかいじゅう'), ('みょうにち', 'あした'), ('あす', 'あした')]: want = want.replace(a, b)
        else: want = y
        fn = os.path.join(ROOT, 'data', 'audio', 'c', hashlib.sha1(tt.encode()).hexdigest()[:10] + '.mp3')
        yield dict(key=k, kind=kind, want=want, tts=tt, fn=fn)

def main():
    from faster_whisper import WhisperModel
    tg = _tagger()
    model = WhisperModel('large-v3', device='cuda', compute_type='float16')
    done = set()
    if os.path.exists(LOG):
        for line in open(LOG, encoding='utf-8'): done.add(json.loads(line)['key'])
    todo = [j for j in jobs(tg) if j['key'] not in done]
    print(f'대상 {len(todo) + len(done)} · 이미 {len(done)} · 남은 {len(todo)}', flush=True)
    with open(LOG, 'a', encoding='utf-8') as out:
        for n, j in enumerate(todo, 1):
            segs, _ = model.transcribe(j['fn'], language='ja', beam_size=1, condition_on_previous_text=False, without_timestamps=True,
                                       max_new_tokens=200, repetition_penalty=1.2, no_repeat_ngram_size=4)
            h = ''.join(s.text for s in segs).strip()
            got = norm(analyzer_reading(tg, h)); want = norm(j['want'])
            sc = difflib.SequenceMatcher(None, want, got).ratio()
            r = {k: v for k, v in j.items() if k != 'fn'}; r.update(got=h, got_kana=got, score=round(sc, 3))
            out.write(json.dumps(r, ensure_ascii=False) + '\n'); out.flush()
            if n % 200 == 0: print(f'{len(done) + n}', flush=True)
    rows = sorted((json.loads(l) for l in open(LOG, encoding='utf-8')), key=lambda r: r['score'])
    head = f'검수 {len(rows)} · 1.0 미만 {sum(r["score"] < 1 for r in rows)} · 0.85 미만 {sum(r["score"] < 0.85 for r in rows)}'
    lines = [head] + [f"{r['score']:.2f} [{r['kind']}] {r['key'][:40]} | 바른 읽기 {r['want'][:40]} | 들린 것 {r['got'][:40]} ({r['got_kana'][:40]}) | 엔진 입력 {r['tts'][:40]}" for r in rows if r['score'] < 1]
    open(os.path.join(HERE, 'audit_n4audio.txt'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print(head)

if __name__ == '__main__':
    main()
