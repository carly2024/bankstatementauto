"""摘要（漢字）をカナに変換し、PDFの受取人名（カナ）との類似度を出す。
pykakasi が必要（pip install pykakasi）。使い方:
    from name_match import score
    score(cluster_rows, pdf_line)   # cluster_rows: [(行番号, 行リスト)]、pdf_line: {'name':..., ...}
"""
import difflib, re, unicodedata
import pykakasi

_kks = pykakasi.kakasi()
_SUFFIX = r'(マシン|ゴルフ|ダーツ|ビールサーバー)?(レンタル料|賃料|業務委託(費|料)?|アルバイト給与|給与)|振込手数料|\d+月分|\d+月末振込分[①②]?|\d+/\d+'


def reading(s):
    """文字列をひらがなの読みにする（法人格・記号は除く）。"""
    s = unicodedata.normalize('NFKC', s)
    s = re.sub(r'\([株有同合財社医特学]\)|[㈱㈲]|株式会社|有限会社|合同会社|カ\)|ド\)|ユ\)|ザイ\)|シヤ\)', '', s)
    s = s.replace('（カ', '').replace('（ド', '')
    out = ''.join(d['hira'] for d in _kks.convert(s))
    out = ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in out)
    out = out.translate(str.maketrans('ぁぃぅぇぉっゃゅょゎ', 'あいうえおつやゆよわ'))
    return re.sub(r'[^ぁ-ん]', '', out)


def _ledger_text(row):
    s = unicodedata.normalize('NFKC', row[14]).replace('\n', ' ')  # 列O=摘要
    return re.sub(_SUFFIX, '', s)


def _sim(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0


def score(cluster_rows, line):
    ln = reading(line['name'])
    best = 0
    for _, r in cluster_rows:
        t = _ledger_text(r)
        toks = [x for x in re.split(r'[\s　]+', t) if x]
        cands = [reading(t)] + [reading(''.join(toks[:n])) for n in (1, 2, 3) if len(toks) >= n]
        cands += [reading(x) for x in toks[:4]]
        for c in cands:
            if not c:
                continue
            s = _sim(c, ln)
            if c in ln or ln in c:
                s = max(s, 0.85 * min(len(c), len(ln)) / max(len(c), len(ln)) + 0.15)
            best = max(best, s)
    return best

# 採用の目安: 最良スコア >= 0.6 かつ 2位との差 >= 0.08 かつ 他のグループがその明細に高得点を出していない。
