# -*- coding: utf-8 -*-
"""
🔊 음성 버튼용 낱개 음성 → data/audio/c/{id}.mp3 + data/clips.js (window.CLIPS = {m: {열쇠: id}})
  왜 낱개인가: 큰 파일(voc01.mp3 60MB) 안의 구간을 찾아 재생하면 누를 때마다 인터넷으로 위치를 찾느라 2~3초 걸리고,
              아이폰에서 위치 건너뛰기가 어긋나 소리가 안 나는 일이 있었음 → 글 하나 = 작은 파일 하나(수 KB), 처음부터 재생
  대상: src/say_items.json (node src/harvest_say.js — 앱의 음성 버튼이 넘기는 글 전부)
  읽기: 단어 = build_vocd.ja_word(표기를 분석기와 대조 → 다르면 가나) · 문장 = build_listen.tts_text(낱말별 대조)
        가나 = 그대로(は·へ로 시작하면 가타카나 — 조사로 읽힘 방지) · 한 장 공략 = say.json 발음형
  음성: ja-JP-NanamiNeural (단어 듣기·문법장과 같은 여성 음성) · 32kbps 모노
사용: node src/harvest_say.js → python src/build_clips.py
"""
import asyncio, hashlib, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from build import _tagger, ROOT, write_index
from build_listen import VOICE, CACHE, tts_text, pcm, SR
from build_pos import cpath, too_short, kata
from build_vocd import ja_word
sys.stdout.reconfigure(encoding='utf-8')
CDIR = os.path.join(ROOT, 'data', 'audio', 'c')

# N4 연습의 손으로 쓴 문장 (今来た→こんらいた 도 SJPT 검수에서 발견): 음성 엔진·분석기가 다르게 읽기 쉬운 말 (私→わたくし, 日本→にっぽん, 重そう→じゅうそう, 何を→なんを, 世界中→せかいちゅう)
J_FIX = [('私', 'わたし'), ('日本', 'にほん'), ('重そう', 'おもそう'), ('何を', 'なにを'), ('何も', 'なにも'), ('世界中', 'せかいじゅう'), ('明日', 'あした'), ('五月十日', 'ごがつとおか'), ('何人家族', 'なんにんかぞく'), ('町に', 'まちに'), ('町は', 'まちは'), ('二十日', 'はつか'), ('八百円', 'はっぴゃくえん'), ('七時', 'しちじ'), ('間に合', 'まにあ'), ('来ない', 'こない'), ('今来た', 'いまきた'),('み方が', 'みかたが'), ('り方が', 'りかたが'), ('き方が', 'きかたが'), ('え方が', 'えかたが'), ('方が', 'ほうが')]

# 음성 엔진이 낱말만 따로 읽을 때 틀리기 쉬운 말 (氷→ひょう 등, Whisper 검수 audit_n4audio.py 로 찾음) — 가나로 넣음
KANA_W = set(json.load(open(os.path.join(HERE, 'clip_kana.json'), encoding='utf-8'))) if os.path.exists(os.path.join(HERE, 'clip_kana.json')) else set()

def tts_of(tagger, kind, w, y, infos):
    if kind == 'w' and f'{w}|{y}' in KANA_W: kind = 'k'
    if kind == 'w': return ja_word(tagger, w, y, infos)
    if kind == 's':
        try: return tts_text(tagger, w, y, infos, w[:12])
        except ValueError: return y.replace(' ', '').replace('　', '')
    if kind == 'g': return y
    if kind == 'j':                                        # 읽기가 따로 없는 완성문(N4 연습) — 글 그대로 읽히되, 잘못 읽기 쉬운 말은 가나로
        for a, b in J_FIX: w = w.replace(a, b)
        return w
    t = y                                                   # 가나
    if re.fullmatch(r'[ぁ-ゖー]+', t) and t[0] in 'はへ': t = kata(t)
    return t + ('' if t.endswith('ー') else '。')

async def synth(jobs, conc=6):
    import edge_tts
    sem = asyncio.Semaphore(conc); done = [0]
    async def one(text, fn):
        async with sem:
            for attempt in range(4):
                try:
                    await edge_tts.Communicate(text, VOICE['f']).save(fn + '.part'); os.replace(fn + '.part', fn); break
                except Exception:
                    if attempt == 3: print('ERR 음성 실패', text, flush=True); return
                    await asyncio.sleep(3 * (attempt + 1))
            done[0] += 1
            if done[0] % 500 == 0: print(f'  음성 {done[0]}/{len(jobs)}', flush=True)
    await asyncio.gather(*(one(t, f) for t, f in jobs))

# 앞뒤 무음 덜어 내기: 음성 엔진은 짧은 낱말도 앞 0.2초·뒤 수백 ms 무음을 붙여 1.87초로 만듦 → 누르자마자 소리가 나도록
# 앞은 0.03초, 뒤는 0.12초만 남김 (-50dB 아래 = 무음 — 약한 첫소리 す·ふ 는 이보다 커서 잘리지 않음)
TRIM = 'silenceremove=start_periods=1:start_silence=0.03:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_silence=0.12:start_threshold=-50dB,areverse'
REENCODE = '--reencode' in sys.argv

def encode(t):
    src, dst = cpath(VOICE['f'], t), os.path.join(CDIR, hashlib.sha1(t.encode()).hexdigest()[:10] + '.mp3')
    if os.path.exists(dst) and not REENCODE: return
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-af', TRIM, '-ac', '1', '-ar', '24000', '-codec:a', 'libmp3lame', '-b:a', '32k', dst + '.tmp.mp3'], check=True)
    os.replace(dst + '.tmp.mp3', dst)

def main():
    os.makedirs(CDIR, exist_ok=True); os.makedirs(CACHE, exist_ok=True)
    items = json.load(open(os.path.join(HERE, 'say_items.json'), encoding='utf-8'))
    tagger = _tagger(); infos = []
    keys, texts = {}, {}
    for key, kind, w, y in items:
        t = tts_of(tagger, kind, w, y, infos)
        keys[key] = t; texts[t] = 1
    todo = [(t, cpath(VOICE['f'], t)) for t in texts if not os.path.exists(cpath(VOICE['f'], t))]
    print(f'열쇠 {len(keys)} · 음성 글 {len(texts)} · 새로 만들 것 {len(todo)}', flush=True)
    if todo: asyncio.run(synth(todo))
    for attempt in range(3):
        bad = [t for t in texts if not os.path.exists(cpath(VOICE['f'], t)) or too_short(cpath(VOICE['f'], t), t)]
        if not bad: break
        print(f'빠지거나 잘린 음성 {len(bad)}개 → 다시 ({attempt + 1})', flush=True)
        for t in bad:
            for f in (cpath(VOICE['f'], t), cpath(VOICE['f'], t)[:-4] + '.wav'):
                if os.path.exists(f): os.remove(f)
        asyncio.run(synth([(t, cpath(VOICE['f'], t)) for t in bad], conc=3))
    bad = [t for t in texts if not os.path.exists(cpath(VOICE['f'], t))]
    if bad: print(f'ERR 음성이 끝내 없는 글 {len(bad)}개:', bad[:20]); return 1
    print('낱개 파일 만드는 중…', flush=True)
    with ThreadPoolExecutor(8) as ex: list(ex.map(encode, list(texts)))
    ids = {t: hashlib.sha1(t.encode()).hexdigest()[:10] for t in texts}
    m = {k: ids[t] for k, t in keys.items()}
    js = 'window.CLIPS=' + json.dumps(dict(m=m), ensure_ascii=False, separators=(',', ':')) + ';\n'
    open(os.path.join(ROOT, 'data', 'clips.js'), 'w', encoding='utf-8').write(js)
    write_index()
    used = set(ids.values())
    stale = [f for f in os.listdir(CDIR) if f.endswith('.mp3') and f[:-4] not in used]
    for f in stale: os.remove(os.path.join(CDIR, f))
    size = sum(os.path.getsize(os.path.join(CDIR, f)) for f in os.listdir(CDIR))
    rep = [f'음성 열쇠 {len(m)} · 낱개 파일 {len(used)}개 · {size / 1e6:.1f}MB · 지운 옛 파일 {len(stale)} · clips.js {len(js.encode()) / 1e3:.0f}KB',
           f'가나로 바꿔 읽힌 낱말 {sum(1 for i in infos if "음성은" in i)}건 · 참고 {len(infos)}건']
    open(os.path.join(HERE, 'verify_clips.txt'), 'w', encoding='utf-8').write('\n'.join(rep + ['INFO ' + i for i in infos]) + '\n')
    print('\n'.join(rep))
    return 0

if __name__ == '__main__':
    sys.exit(main())
