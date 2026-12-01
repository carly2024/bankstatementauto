"""PDFの明細（人ごとの振込額）を、元帳の事業部・現場ごとの金額に振り分ける。

使いどころ: 元帳に「1人ずつ」の内訳がなく、別の取引No.（未払金の計上）に
事業部／現場ごとの行（外注費＋仮払消費税など）があるとき。
各明細が1つのグループにだけ属するなら、グループの合計と一致する分け方が1通りに決まることがある
（例: ネイル 8明細 → ソファ宝来／木津／生駒。全6,561通りのうち1通りだけ合った）。

使えないとき: 人件費が複数の現場・事業部に按分されている場合（太陽光アルバイトの現場別、
業務委託28Mの事業部別）。グループ数が明細数より多い、または解が0件になる。

使い方:
    from partition import solve_partition
    n, first, sec = solve_partition([254619, 195439, ...], [265869, 254619, 512782])
    # n: 解の数（上限 cap で打ち切り）、first: 各明細の所属グループ番号のリスト（解が1つ以上のとき）
"""
import time


def solve_partition(amounts, targets, cap=2000, tmax=60):
    """amounts の各要素を targets のどれか1つに割り当て、各グループの合計が targets と一致する分け方を数える。"""
    order = sorted(range(len(amounts)), key=lambda k: -amounts[k])
    rem = list(targets)
    asg = [None] * len(amounts)
    state = {'n': 0, 'first': None, 't0': time.time()}

    def rec(p):
        if state['n'] >= cap or time.time() - state['t0'] > tmax:
            return
        if p == len(order):
            if all(x == 0 for x in rem):
                state['n'] += 1
                if state['first'] is None:
                    state['first'] = list(asg)
            return
        k = order[p]
        a = amounts[k]
        tried = set()
        for g in range(len(rem)):
            if rem[g] >= a and rem[g] not in tried:
                tried.add(rem[g])  # 残額が同じグループは同等なので重複を省く（解の数は割り当ての同値類の数になる）
                rem[g] -= a
                asg[k] = g
                rec(p + 1)
                rem[g] += a

    if sum(amounts) != sum(targets):
        return 0, None, 0.0
    rec(0)
    return state['n'], state['first'], time.time() - state['t0']
