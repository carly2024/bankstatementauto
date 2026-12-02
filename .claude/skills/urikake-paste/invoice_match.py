#!/usr/bin/env python3
"""請求書番号（5桁）で、入金と売上を対応づける（urikake_match.py で決まらなかった分向け）。

使い方: python3 -I invoice_match.py LEDGER_JSON AAAB_JSON OUT_JSON
  LEDGER_JSON: A1:Q<最終行>、AAAB_JSON: AA1:AB<最終行>（書き込み後の最新）
採用条件: 入金の摘要の5桁番号を含む売上の取引を集め、その売掛金の合計（または一意な部分集合）が入金額と一致。
出力: {"res": [[入金No, 金額, [売上No...], 方式]], "none": [...]}（書き込み用の組み立ては別途）
店舗コード（A559 など）の一致も目で確認すること（2026-12-02 の94件は全件一致）。
"""
import json, re, sys, collections, itertools
num = lambda s: int(float(s.replace(',', '') or 0)) if s else 0
g = lambda r, i: r[i] if len(r) > i else ''
d = json.load(open(sys.argv[1]))['values']; x = json.load(open(sys.argv[2]))['values']
G = collections.OrderedDict()
for i in range(1, len(d)):
    r = d[i]; a = (x[i] + ['', ''])[:2] if i < len(x) else ['', '']
    if '売掛金' in (g(r, 2) + g(r, 8)): G.setdefault(g(r, 0), []).append((i + 1, r, a))
sales, dep = {}, {}
for k, rows in G.items():
    bank = any('預金' in g(r, 2) + g(r, 8) for _, r, _ in rows)
    dr = sum(num(g(r, 15)) for _, r, _ in rows if g(r, 2) == '売掛金'); cr = sum(num(g(r, 16)) for _, r, _ in rows if g(r, 2) == '売掛金')
    (dep if bank else sales)[k] = (dr, cr, rows)
done = {(a[0], a[1]) for v in sales.values() for _, _, a in v[2] if a[0].startswith('http')}
dep = {k: v for k, v in dep.items() if v[2][0][2][0].startswith('http') and (v[2][0][2][0], v[2][0][2][1]) not in done}
sales = {k: v for k, v in sales.items() if v[0] - v[1] > 0 and all(a == ['', ''] for _, _, a in v[2])}
memo = lambda v: g(v[2][0][1], 14)
def nums(s):
    out = set()
    for t in re.findall(r'\d{5,}', s):
        if len(t) % 5 == 0: out |= {t[i:i + 5] for i in range(0, len(t), 5)}   # 「2166321913」＝21663 と 21913
    return out
code = lambda s: set(re.findall(r'[A-Z]\d{3}', s))
sn = {k: nums(memo(v)) for k, v in sales.items()}
amt_of = lambda s: sales[s][0] - sales[s][1]
res, none = [], []
for k, v in dep.items():
    amt = v[1] - v[0]; dn = nums(memo(v))
    cand = [s for s in sales if sn[s] & dn]
    if not dn:   # 入金に番号がない（リーグ代など）→ 同じ店舗コードの売上で合計が一致する組を探す
        cs = code(memo(v)); cand = [s for s in sales if cs and code(memo(sales[s])) & cs]
        if not cand: none.append((k, amt, '番号なし')); continue
    if cand and sum(map(amt_of, cand)) == amt: res.append((k, amt, cand, '全候補の合計一致')); continue
    found = [c for n in range(1, len(cand) + 1) for c in itertools.combinations(cand, n) if len(cand) <= 16 and sum(map(amt_of, c)) == amt]
    if len(found) == 1: res.append((k, amt, list(found[0]), '部分集合で一意'))
    else: none.append((k, amt, f'候補{len(cand)}件/一致{len(found)}通り'))
use = collections.Counter(s for r in res for s in r[2])
assert all(c == 1 for c in use.values()), '売上の二重使用あり'
json.dump({'res': res, 'none': none}, open(sys.argv[3], 'w'), ensure_ascii=False)
print(len(res), '確定候補 /', len(none), '未対応')
