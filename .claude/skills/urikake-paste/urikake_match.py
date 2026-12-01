#!/usr/bin/env python3
"""売掛金の入金明細（AA・AB）を、売上側の取引No.へ写すための対応表と書き込み用JSONを作る。

使い方:
  python3 -I urikake_match.py LEDGER_JSON AAAB_JSON OUT_DIR [最大件数=100] [シートID]

  LEDGER_JSON : get_values で取った 見出し行を含む A1:Q<最終行> （保存されたJSONファイル）
  AAAB_JSON   : get_values で取った 見出し行を含む AA1:AB<最終行>（同じ行数）
  OUT_DIR     : 出力先（plan.json / report.txt / req0.json, req1.json ... ）
  最大件数    : 合算で使う売上の取引数の上限（既定100）
  シートID    : updateCells の sheetId（URLの gid）

出力:
  report.txt : 1対1・合算で確定した対応、未対応の内訳（承認用）
  plan.json  : {"行番号": ["AAのリンク","ABのページ"], ...}（書き込む行）
  req*.json  : update_spreadsheet にそのまま渡せる updateCells の配列（約40行ずつ）
列の位置は見出し行から探す（列が挿入されてもずれない）。
"""
import json, sys, collections, os, difflib
import numpy as np

def num(s):
    try: return int(float(str(s).replace(',', '')))
    except Exception: return 0

def common(a, b):
    """2つの摘要の最長共通部分文字列の長さ（空白除く）。"""
    a = a.replace(' ', '').replace('\u3000', ''); b = b.replace(' ', '').replace('\u3000', '')
    return difflib.SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b)).size

def main():
    led_p, aa_p, out = sys.argv[1:4]
    maxn = int(sys.argv[4]) if len(sys.argv) > 4 else 100
    sheet_id = int(sys.argv[5]) if len(sys.argv) > 5 else 0
    os.makedirs(out, exist_ok=True)
    d = json.load(open(led_p))['values']; x = json.load(open(aa_p))['values']
    h = d[0]; col = {name.replace('\n', ''): i for i, name in enumerate(h)}
    cNo, cDay, cAcc, cOpp, cMemo, cDr, cCr = (col['取引No'], col['取引日'], col['勘定科目'], col['相手勘定科目'],
                                              col['摘要'], col['借方金額'], col['貸方金額'])
    assert x[0][0] == '銀行' and x[0][1].replace('\n', '') == '銀行該当ページ', ('AA・ABの見出しが違う', x[0])
    G = collections.OrderedDict()
    for i in range(1, len(d)):
        r = d[i] + [''] * (len(h) - len(d[i])); a = (x[i] if i < len(x) else []) + ['', '']
        if '売掛金' in (r[cAcc], r[cOpp]):
            G.setdefault(r[cNo], []).append((i + 1, r, a))
    sales, dep = {}, {}
    for k, rows in G.items():
        bank = any('預金' in (r[cAcc] + r[cOpp]) for _, r, _ in rows)
        dr = sum(num(r[cDr]) for _, r, _ in rows if r[cAcc] == '売掛金')
        cr = sum(num(r[cCr]) for _, r, _ in rows if r[cAcc] == '売掛金')
        (dep if bank else sales)[k] = (dr, cr, rows)
    # 入金は AA が入力済みの取引、売上は AA・AB が空欄の行がある取引だけ
    dep = {k: v for k, v in dep.items() if v[2][0][2][0].startswith('http')}
    # すでに売上側へ写した入金（同じリンク＋ページ行が売上側の行に入っている）は対象外
    done = {(a[0], a[1]) for v in sales.values() for _, _, a in v[2] if a[0].startswith('http')}
    dep = {k: v for k, v in dep.items() if (v[2][0][2][0], v[2][0][2][1]) not in done}
    S = [(k, v[0] - v[1]) for k, v in sales.items()
         if v[0] - v[1] > 0 and all(a[0] == '' and a[1] == '' for _, _, a in v[2])]
    D = [(k, v[1] - v[0]) for k, v in dep.items()]
    sc = collections.Counter(v for _, v in S); dc = collections.Counter(v for _, v in D)
    assign, used = {}, set()
    for k, c in D:
        if sc.get(c) == 1 and dc[c] == 1:
            s = [s for s, v in S if v == c][0]; assign[k] = [s]; used.add(s)
    n1 = len(assign); fin = collections.Counter(); notes = []
    for k, c in [(k, c) for k, c in D if k not in assign]:
        items = [(s, v) for s, v in S if s not in used and v <= c]
        if c > 3_000_000 or not items:
            fin['探索せず(300万円超/候補なし)'] += 1; notes.append((k, c, '探索せず')); continue
        n = len(items); dp = np.zeros((n + 1, c + 1), dtype=np.uint8); dp[0, 0] = 1
        for j, (s, v) in enumerate(items, 1):
            dp[j] = dp[j - 1]; dp[j, v:] = np.minimum(dp[j, v:] + dp[j - 1, :c + 1 - v], 2)
        t = int(dp[n, c])
        if t == 0: fin['該当なし'] += 1; notes.append((k, c, '該当なし')); continue
        if t >= 2: fin['複数通り'] += 1; notes.append((k, c, '複数通り')); continue
        sel, cc = [], c
        for j in range(n, 0, -1):
            if dp[j - 1, cc] >= 1: continue
            sel.append(items[j - 1][0]); cc -= items[j - 1][1]
        if cc == 0 and len(sel) <= maxn:
            dn = dep[k][2][0][1][cMemo]
            if min(common(dn, sales[q][2][0][1][cMemo]) for q in sel) < 3:
                fin['合算は1通りだが名前が無関係(要確認)'] += 1; notes.append((k, c, '要確認:名前が無関係な組み合わせ ' + ','.join(sel))); continue
            assign[k] = sel; used.update(sel); fin['合算で一意'] += 1
        else: fin[f'件数超過(>{maxn})'] += 1; notes.append((k, c, '件数超過'))
    plan = {}
    for k, ss in assign.items():
        a = dep[k][2][0][2]
        for s in ss:
            for i, r, aa in sales[s][2]: plan[str(i)] = [a[0], a[1]]
    json.dump(plan, open(f'{out}/plan.json', 'w'), ensure_ascii=False)
    reqs = [{"updateCells": {"start": {"sheetId": sheet_id, "rowIndex": int(i) - 1, "columnIndex": 26},
             "rows": [{"values": [{"userEnteredValue": {"stringValue": v[0]}}, {"userEnteredValue": {"stringValue": v[1]}}]}],
             "fields": "userEnteredValue"}} for i, v in sorted(plan.items(), key=lambda t: int(t[0]))]
    for n0 in range(0, len(reqs), 40):
        json.dump(reqs[n0:n0 + 40], open(f'{out}/req{n0 // 40}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    nm = lambda rows: rows[0][1][cMemo].replace('　', ' ').strip()
    with open(f'{out}/report.txt', 'w') as f:
        f.write(f'入金 {len(D)}件 / 売上(未入力) {len(S)}件\n確定 {len(assign)}件（1対1 {n1}、合算 {len(assign)-n1}）／書き込み {len(plan)}行\n未対応の内訳 {dict(fin)}\n\n')
        f.write('入金取引No\t入金日\t入金額\t入金摘要\t→売上取引No(件数)\t売上摘要\n')
        for k, ss in assign.items():
            r0 = dep[k][2][0][1]
            f.write(f'{k}\t{r0[cDay]}\t{dep[k][1]-dep[k][0]}\t{nm(dep[k][2])}\t{",".join(ss)}({len(ss)})\t{nm(sales[ss[0]][2])}\n')
        f.write('\n--- 未対応 ---\n')
        for k, c, why in notes: f.write(f'{k}\t{c}\t{why}\t{nm(dep[k][2])}\n')
    print(open(f'{out}/report.txt').read()[:600])

if __name__ == '__main__': main()
