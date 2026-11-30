# -*- coding: utf-8 -*-
"""문법장 예문·빈칸 문제의 JLPT 수준 보고서 → src/level_report.txt (임시 분석용)"""
import json, os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from build import _tagger
from jlpt_level import annotate
from build_bunpo import load_parts, load_q, plan
sys.stdout.reconfigure(encoding='utf-8')
tg = _tagger(); P = plan(); lvof = {x['id']: x['lv'] for x in P['items']}
lines, cntK, cntW, bad = [], collections.Counter(), collections.Counter(), []
nS = nK = nW = 0
for it in load_parts():
    lv = lvof[it['id']]
    for j, y, k in it['ex']:
        nS += 1; ann, hk, hw, ok = annotate(tg, j, y, lv)
        if not ok: bad.append(f'{it["id"]} ex {j} / {y}')
        if hk: nK += 1; cntK.update(hk); lines.append(f'N{lv} {it["id"]} ex  {ann}')
        if hw: nW += 1; cntW.update(hw); lines.append(f'N{lv} {it["id"]} ex  단어 {"·".join(hw)} — {j}')
for i, z in load_q().items():
    lv = lvof[i]; full = z['s'].replace('（　　）', z['a'])
    nS += 1; ann, hk, hw, ok = annotate(tg, full, z['y'], lv)
    if not ok: bad.append(f'{i} qz {full} / {z["y"]}')
    if hk: nK += 1; cntK.update(hk); lines.append(f'N{lv} {i} qz  {ann}')
    if hw: nW += 1; cntW.update(hw); lines.append(f'N{lv} {i} qz  단어 {"·".join(hw)} — {full}')
head = [f'문장 {nS} · 급수 밖 한자가 든 문장 {nK} · 급수 밖 단어가 든 문장 {nW} · 읽기 맞춤 실패 {len(bad)}',
        '한자 낱말 상위: ' + ' '.join(f'{w}{c}' for w, c in cntK.most_common(60)),
        '단어 상위: ' + ' '.join(f'{w}{c}' for w, c in cntW.most_common(80))]
open(os.path.join(HERE, 'level_report.txt'), 'w', encoding='utf-8').write('\n'.join(head + ['--- 맞춤 실패'] + bad + ['---'] + lines) + '\n')
print('\n'.join(head)); print('맞춤 실패 예:', bad[:8])
