# -*- coding: utf-8 -*-
"""
🔊 낱개 음성 검수: data/clips.js 의 모든 열쇠 → 파일이 있는지 · 너무 작지 않은지 · 무작위 표본을 풀어서 길이·앞 무음 확인
사용: python audit_clips.py [표본 수]
"""
import json, os, random, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from build import ROOT
sys.stdout.reconfigure(encoding='utf-8')

def main(n=300):
    s = open(os.path.join(ROOT, 'data', 'clips.js'), encoding='utf-8').read()
    M = json.loads(s[s.index('=') + 1:].rstrip().rstrip(';'))['m']
    cdir = os.path.join(ROOT, 'data', 'audio', 'c')
    ids = set(M.values())
    missing = [i for i in ids if not os.path.exists(os.path.join(cdir, i + '.mp3'))]
    small = [i for i in ids if i not in missing and os.path.getsize(os.path.join(cdir, i + '.mp3')) < 2000]
    print(f'열쇠 {len(M)} · 파일 {len(ids)} · 없는 파일 {len(missing)} · 2KB 미만 {len(small)}')
    random.seed(1); smp = random.sample(sorted(ids), min(n, len(ids)))
    lead, durs, bad = [], [], []
    for i in smp:
        f = os.path.join(cdir, i + '.mp3')
        r = subprocess.run(['ffmpeg', '-v', 'info', '-i', f, '-af', 'silencedetect=n=-40dB:d=0.05', '-f', 'null', '-'], capture_output=True, text=True, encoding='utf-8', errors='replace')
        d = re.search(r'Duration: (\d+):(\d+):([\d.]+)', r.stderr)
        if r.returncode or not d: bad.append(i); continue
        dur = int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)); durs.append(dur)
        st = re.findall(r'silence_start: ([\d.]+)', r.stderr); en = re.findall(r'silence_end: ([\d.]+)', r.stderr)
        lead.append(float(en[0]) if st and float(st[0]) < 0.02 and en else 0.0)
    durs.sort(); lead.sort()
    print(f'표본 {len(smp)} · 풀기 실패 {len(bad)} · 길이 중앙 {durs[len(durs)//2]:.2f}s (최소 {durs[0]:.2f} 최대 {durs[-1]:.2f}) · 앞 무음 중앙 {lead[len(lead)//2]:.2f}s 최대 {lead[-1]:.2f}s')
    if small: print('작은 파일 예:', [k for k, v in M.items() if v in set(small[:5])][:5])
    return 1 if missing or bad else 0

if __name__ == '__main__':
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 300))
