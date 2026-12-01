"""総合振込の照会票PDF（りそな）から明細を取り出す。使い方:
    python3 -I tools/soufuri_pdf_parse.py <PDFのあるフォルダ> <出力JSON>
各PDFを tools/extract_pdf_items.py で文字に分け、PDF内の記述順（座標ではなく順番）で明細を組み立てる。
座標で行をまとめると、名前が折り返す行・ページ末の行でずれるため。
出力: {ファイル名: [{page, row(ページ内の何行目), kana, name, pay(支払金額), xfer(振込金額), vals}]}
必ず、見出しの件数・支払金額合計と一致することを確認する（このスクリプトも不一致なら警告を出す）。
"""
import json, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
HW = re.compile(r'[｡-ﾟ]')
HEAD = {'りそな銀行', '帳票作成日時', 'ページ', '/', '経理'}

def num(s):
    s = s.replace(',', '').strip()
    return int(s) if re.fullmatch(r'\d+', s) else None

def parse(pages):
    recs = []
    for pn, pg in enumerate(pages, 1):
        cur = None; state = 'idle'; prev = None
        for x, y, s in pg:
            it = (x, y, s)
            if it == prev: continue          # 太字で二重に出る文字を除く
            prev = it
            if x < 40 and s.strip() and s not in HEAD and '***' not in s and '終了' not in s:
                if state != 'name':
                    cur = dict(page=pn, kana='', name='', vals=[]); recs.append(cur); state = 'name'
                if HW.search(s): cur['kana'] += s
                else: cur['name'] += s
            elif state in ('name', 'amt') and 520 < x < 1100 and num(s) is not None and (state == 'amt' or x < 625):
                state = 'amt'; cur['vals'].append(num(s))
    # 見出し行・注記を除く
    recs = [r for r in recs if not r['name'].startswith(('取引状態', '※'))]
    for r in recs:
        v = r['vals']
        if not v: continue   # ページ末で座標がずれた行は、手で補う（金額が空になる）
        r['pay'] = v[0]
        r['xfer'] = v[2] if (len(v) == 4 and v[0] == v[2]) else v[1]
        if r['xfer'] == 0: r['xfer'] = r['pay']
    c = {}
    for r in recs:
        c[r['page']] = c.get(r['page'], 0) + 1; r['row'] = c[r['page']]
    return recs

def header(pages):
    t = [s for x, y, s in pages[0]]
    cnt = tot = None
    for i, s in enumerate(t):
        if s == '件数' and cnt is None: cnt = int(t[i + 2])
        if s == '支払金額合計' and tot is None: tot = int(t[i + 2].replace(',', ''))
    return cnt, tot

if __name__ == '__main__':
    d, out = sys.argv[1], sys.argv[2]
    res = {}
    for fn in sorted(os.listdir(d)):
        if not fn.lower().endswith('.pdf'): continue
        tmp = tempfile.mktemp(suffix='.json')
        subprocess.run([sys.executable, '-I', os.path.join(HERE, 'extract_pdf_items.py'), os.path.join(d, fn), tmp], check=True, capture_output=True)
        pages = json.load(open(tmp)); os.remove(tmp)
        recs = parse(pages); cnt, tot = header(pages)
        noval = [r for r in recs if not r['vals']]
        recs = [r for r in recs if r['vals']]
        got = (len(recs), sum(r['pay'] for r in recs))
        print(fn, 'OK' if got == (cnt, tot) else 'NG 見出し=%s 取得=%s（金額が取れなかった行 %d：ページ末で座標がずれた行。手で補う）' % ((cnt, tot), got, len(noval)))
        res[fn] = recs
    json.dump(res, open(out, 'w'), ensure_ascii=False)
