#!/usr/bin/env python3
"""対応づけできなかった売上側の行のうち、AA に「N/A来月以降の入金」を書く行を出す。

使い方:
  python3 -I na_candidates.py LEDGER_JSON AAAB_JSON OUT_DIR [金額の上限=3000000]

  LEDGER_JSON : get_values で取った A1:Q<最終行>（見出し行を含む）
  AAAB_JSON   : get_values で取った AA1:AB<最終行>（見出し行を含む）。urikake_match.py の書き込み後のもの
出力 OUT_DIR:
  na_rows_auto.json   : 承認なしで書く行番号（1始まり）。ルール1（かつかい1日分）。AA・AB が空欄の行だけ
  na_rows_review.json : ユーザーに一覧を見せて承認を得てから書く行番号。ルール2（名前が合わない売上）
  na_review.csv       : 承認用の一覧（取引No、金額、摘要）
  report.txt          : 件数、内訳、書かない取引（金額が上限超）

ルール（ユーザー確認済み）:
 1. 取引日（列B）が毎月1日の売掛金の取引（売上側）で、今月の入金と対応づけられなかったものは、無条件で対象
    （承認なしで書く。かつかい以外のディーラー売上なども含む。前月の請求で、入金は翌月以降になるため）。
 1a. 列C=売掛金で、列D（補助科目）が「テンフィールズファーム」の取引は、無条件で対象（承認なしで書く。300万円超でも書く）。
     取引先を増やすときは AUTO_SUBS に足す。
 1b. 取引日（列B）が月末で、摘要に「ストアーズ」または「Paypay」（大文字小文字不問）を含む売掛金の取引も、
    無条件で対象（承認なしで書く。ユーザー指示 2026-12-02）。300万円超でも書く（月末計上の月次まとめ売上のため）。
 1c. 売上の摘要の請求書番号（5桁。10桁につながった「2166321913」も2つに分ける）も店舗コード（A559 など）も、
    未対応の入金の摘要に1つもない売上は、無条件で対象（承認なしで書く。ユーザー指示 2026-12-02）。
    Web系の少額（番号・コードなし）も、未対応の入金に手がかりがなければ対象。300万円超は書かない。
 2. それ以外の売上側の取引（預金を含まない売掛金の取引No.）は、未対応の入金の摘要と
    3文字以上の共通部分（数字・記号・汎用語を除く）がなければ候補。共通部分があるものは書かない。
    候補は一覧を見せて、ユーザーの承認を得てから書く。
 3. 売掛金額が上限（既定300万円）を超える取引は、300万円超の入金と対応しうるので書かず、報告する。
 4. AA・AB が空欄の行だけ。入金から写したリンクやすでにある N/A は変えない。
 5. 書く行は、対象の取引No.の全行（売掛金・仮受消費税・売上）。
"""
import json, sys, os, re, collections, difflib


def num(s):
    try: return int(float(str(s).replace(',', '')))
    except Exception: return 0


def clean(s):
    s = re.sub(r'【[^】]*】', '', s)
    for w in ['月請求', '請求', '入金', '振込', '売上', '様', '株式会社', '有限会社', '(株)', '(カ', 'カ)', 'ｶ)',
              '9月', '8月', '7月', 'Fee', 'FEE', '代', '分']:
        s = s.replace(w, '')
    return re.sub(r'[0-9０-９/\-\s　A-Za-z\.\(\)（）・,，_]', '', s)


def com(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b)).size


AUTO_SUBS = ['テンフィールズファーム']   # 列C=売掛金で列D（補助科目）がこれを含む取引は、入金と対応づけず N/A（ユーザー指示 2026-12-02）


def inv_nums(s):
    out = set()
    for t in re.findall(r'\d{5,}', s):
        if len(t) % 5 == 0: out |= {t[i:i + 5] for i in range(0, len(t), 5)}
    return out


def shop_codes(s):
    return set(re.findall(r'[A-Z]\d{3}', s))


def is_month_end(day):
    import calendar
    m = re.match(r'(\d+)/(\d+)/(\d+)', day)
    return bool(m) and int(m.group(3)) == calendar.monthrange(int(m.group(1)), int(m.group(2)))[1]


def main():
    led_p, aa_p, out = sys.argv[1:4]
    cap = int(sys.argv[4]) if len(sys.argv) > 4 else 3_000_000
    os.makedirs(out, exist_ok=True)
    d = json.load(open(led_p))['values']; x = json.load(open(aa_p))['values']
    h = d[0]; col = {n.replace('\n', ''): i for i, n in enumerate(h)}
    cNo, cDay, cAcc, cOpp, cMemo, cDr, cCr = (col['取引No'], col['取引日'], col['勘定科目'], col['相手勘定科目'],
                                              col['摘要'], col['借方金額'], col['貸方金額'])
    cSub = col['補助科目']
    assert x[0][0] == '銀行', ('AA の見出しが違う', x[0])
    G = collections.OrderedDict()
    for i in range(1, len(d)):
        r = d[i] + [''] * (len(h) - len(d[i])); a = (x[i] if i < len(x) else []) + ['', '']
        if '売掛金' in (r[cAcc], r[cOpp]): G.setdefault(r[cNo], []).append((i + 1, r, a))
    sales, dep = {}, {}
    for k, rows in G.items():
        bank = any('預金' in (r[cAcc] + r[cOpp]) for _, r, _ in rows)
        dr = sum(num(r[cDr]) for _, r, _ in rows if r[cAcc] == '売掛金')
        cr = sum(num(r[cCr]) for _, r, _ in rows if r[cAcc] == '売掛金')
        (dep if bank else sales)[k] = (dr, cr, rows)
    # 空欄の売上（AA・AB とも空欄の行だけを対象にするので、取引の一部だけ空欄でもその行は対象）
    S = {k: v for k, v in sales.items() if v[0] - v[1] > 0 and any(a[0] == '' and a[1] == '' for _, _, a in v[2])}
    # 未対応の入金: AA にリンクがあり、同じリンク＋ページが売上側に写されていないもの
    done = {(a[0], a[1]) for v in sales.values() for _, _, a in v[2] if a[0].startswith('http')}
    D = {k: v for k, v in dep.items() if v[2][0][2][0].startswith('http') and v[1] - v[0] > 0
         and (v[2][0][2][0], v[2][0][2][1]) not in done}
    dm = [clean(v[2][0][1][cMemo]) for v in D.values()]
    D_nums = set().union(*[inv_nums(v[2][0][1][cMemo]) for v in D.values()]) if D else set()
    D_codes = set().union(*[shop_codes(v[2][0][1][cMemo]) for v in D.values()]) if D else set()
    auto, review, held, big = [], [], 0, []
    for k, (dr, cr, rows) in S.items():
        r0 = rows[0][1]; memo = r0[cMemo]
        if any(r[cAcc] == '売掛金' and any(n in r[cSub] for n in AUTO_SUBS) for _, r, _ in rows):
            auto.append(k); continue   # 補助科目が固定の取引先（テンフィールズファーム）。300万円超でも書く
        if r0[cDay].endswith('/1'):   # 月初1日付の売掛金で今月消し込めないもの（かつかい以外も。2026-12-02 ユーザー指示）
            auto.append(k); continue
        if is_month_end(r0[cDay]) and re.search('ストアーズ|paypay|ＰＡＹＰＡＹ', memo, re.I):
            auto.append(k); continue
        if dr - cr > cap:
            big.append((k, dr - cr, memo)); continue
        if not (inv_nums(memo) & D_nums or shop_codes(memo) & D_codes):
            auto.append(k); continue
        sm = clean(memo)
        if any(com(m, sm) >= 3 for m in dm): held += 1; continue
        review.append(k)
    # 取引No.の全行（相手が「諸口」の仮受消費税の行など、売掛金を含まない行も）のうち AA・AB が空欄の行
    ALL = collections.defaultdict(list)
    for i in range(1, len(d)):
        a = (x[i] if i < len(x) else []) + ['', '']
        if d[i]: ALL[d[i][cNo]].append((i + 1, a))
    rows_of = lambda ks: sorted(i for k in ks for i, a in ALL[k] if a[0] == '' and a[1] == '')
    json.dump(rows_of(auto), open(f'{out}/na_rows_auto.json', 'w'))
    json.dump(rows_of(review), open(f'{out}/na_rows_review.json', 'w'))
    import csv
    w = csv.writer(open(f'{out}/na_review.csv', 'w', newline='', encoding='utf-8-sig'))
    w.writerow(['取引No', '売掛金額', '摘要', '行数'])
    for k in review: w.writerow([k, S[k][0] - S[k][1], S[k][2][0][1][cMemo].replace('\n', ' '), len(S[k][2])])
    with open(f'{out}/report.txt', 'w') as f:
        f.write(f'未対応の入金 {len(D)}件 / 空欄の売上 {len(S)}取引\n')
        f.write(f'承認なしで書く（かつかい1日分／月末のストアーズ・Paypay／入金側に手がかりなし）: {len(auto)}取引 {len(rows_of(auto))}行\n')
        f.write(f'承認を得てから書く（名前が合わない）: {len(review)}取引 {len(rows_of(review))}行\n')
        f.write(f'名前が合うので書かない {held}、金額が{cap}円超で書かない {len(big)}\n')
        for k, v, m in big: f.write(f'  大きい取引 {k}\t{v}\t{m[:50]}\n')
    print(open(f'{out}/report.txt').read())


if __name__ == '__main__': main()
