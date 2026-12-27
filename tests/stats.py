"""大きい街がどんな場所にできるかを、条件を変えて数える(ページ内「40枚の地図でまとめると」の元)。
  python3 tests/stats.py                 全条件を40枚ずつ
  python3 tests/stats.py noboat --maps 8 条件と枚数を絞る
  python3 tests/stats.py --jobs 2        同時に動かすブラウザの数(既定は4)
各値は「街の割合 / 住める土地全体の割合」。隣国なし、気候は中間、西風。"""
import argparse, json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright

CASES = {
    "res": {"boat": 1, "stay": 1, "ship": 1, "res": 1},            # 塩と鉄あり、森の減少なし
    "base": {"boat": 1, "stay": 1, "ship": 1, "res": 0},           # 塩と鉄なし。以下も同じ
    "noship": {"boat": 1, "stay": 1, "ship": 0, "res": 0},         # 積み替えの人手を数えない
    "noboat": {"boat": 0, "stay": 1, "ship": 1, "res": 0},         # 船を使わない
    "noboat-nostay": {"boat": 0, "stay": 0, "ship": 1, "res": 0},  # さらに難所の手前で泊まらない
    "noboat-res": {"boat": 0, "stay": 1, "ship": 1, "res": 1},     # 船を使わず、塩と鉄あり
    "pack": {"boat": 1, "stay": 1, "ship": 1, "res": 1, "pack": 1},               # 塩と鉄あり、山の積み替え
    "smelt": {"boat": 1, "stay": 1, "ship": 1, "res": 1, "smelt": 1},             # 塩と鉄あり、精錬
    "both": {"boat": 1, "stay": 1, "ship": 1, "res": 1, "pack": 1, "smelt": 1},   # 塩と鉄あり、山の積み替えと精錬
    "wood": {"boat": 1, "stay": 1, "ship": 1, "res": 1, "wood": 1},                # 塩と鉄あり、森の減少(いまの既定)
    "wood-nofuel": {"boat": 1, "stay": 1, "ship": 1, "res": 1, "wood": 1},         # 同じ。ただし薪の手間を街の人口に効かせない
    "wood-smelt": {"boat": 1, "stay": 1, "ship": 1, "res": 1, "smelt": 1, "wood": 1},
    "noboat-both": {"boat": 0, "stay": 1, "ship": 1, "res": 1, "pack": 1, "smelt": 1},
}
URL = (Path(__file__).resolve().parent.parent / "index.html").as_uri()
LABEL = {"mouth": "河口", "ford": "浅瀬", "pass": "峠のふもと", "conf": "合流点", "coast": "海辺", "any3": "本の三つ", "res": "鉄と内陸の塩の産地",
         "left": "森の残り", "pop": "総人口", "big": "上位3つの街の平均人口", "fuelCut": "薪で減る人口(大きい街)", "fuelShip": "薪を船で運ぶ割合(大きい街)", "salt1": "最大の塩の産地の割合", "iron": "鉄の産地", "saltin": "内陸の塩の産地", "saltern": "塩を多く出す海辺", "hill": "山地の縁", "kiln": "精錬所",
         "hillRest": "山地の縁(精錬所の近くを除く)", "passRest": "峠のふもと(精錬所の近くを除く)", "passPop": "峠のふもとの人口", "hillPop": "山地の縁の人口"}


def run(maps, salt=None):
    """地図の番号ごとに、頼まれた条件をまとめて計算する"""
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(URL)
        pg.wait_for_timeout(300)
        pg.wait_for_function("document.getElementById('busy').hidden", timeout=90000)
        pg.evaluate("__t.gates([])")
        if salt is not None:
            pg.evaluate(f"__t.coef({{climate:{salt}}})")
        for s, names in maps:
            kind = ["range", "basin", "inner", "isle"][s % 4]
            for name in names:
                pg.evaluate(f"__t.force({{haul:{0 if name == 'wood-nofuel' else 30}}})")
                pg.evaluate(f"__t.go('{kind}',{1000 + s * 37},{json.dumps({'nat': 1, 'pack': 0, 'smelt': 0, 'wood': 0, **CASES[name]})})")
                pg.evaluate("__t.year(600)")
                ev = pg.evaluate("__t.ev()")
                ev["left"] = [pg.evaluate("__t.left() ?? 1"), 1]
                top = pg.evaluate("__t.salt()[0]")
                ev["salt1"] = [top[3] if top else 0, 1]
                fuel = [q for q in pg.evaluate("__t.fuel()") if q[2] is not None]
                ev["pop"] = [pg.evaluate("__t.total()"), 1]
                ev["big"] = [sum(q[1] for q in pg.evaluate("__t.fuel()")[:3]) / 3, 1]
                ev["fuelCut"] = [1 - sum(q[4] for q in fuel) / len(fuel) if fuel else 0, 1]
                ev["fuelShip"] = [sum(q[3] for q in fuel) / len(fuel) if fuel else 0, 1]
                out.append((s, name, ev, top))
        b.close()
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="*", default=list(CASES))
    ap.add_argument("--maps", type=int, default=40)
    ap.add_argument("--salt", type=float, help="塩を作る手間の気候による差(既定40)を変えて試す")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    work = [(s, a.cases) for s in range(a.maps)]
    with ProcessPoolExecutor(a.jobs) as ex:
        rows = sorted((r for part in ex.map(run, [work[k :: a.jobs] for k in range(a.jobs)], [a.salt] * a.jobs) for r in part if r[2].pop("n")), key=lambda r: r[:2])
    for name in a.cases:
        tot, es = defaultdict(lambda: [0, 0]), [e for _, c, e, _ in rows if c == name]
        for e in es:
            for k, v in e.items():
                tot[k][0] += v[0]
                tot[k][1] += v[1]
        m = len(es)
        print(name, f"{m}枚", "  ".join(f"{LABEL[k]} {v[0] / m:,.0f}" if k in ("pop", "big") else f"{LABEL[k]} {v[0] / m:.0%}/{v[1] / m:.0%}" for k, v in tot.items()), flush=True)
    # 同じ地図、同じ年で、森の減少のあるなしだけを変えて、最大の塩の産地を比べる
    if {"res", "wood"} <= set(a.cases):
        A, B = ({r[0]: r[3] for r in rows if r[1] == c} for c in ("res", "wood"))
        far = [s for s in A if A[s] and B.get(s) and ((A[s][1] - B[s][1]) ** 2 + (A[s][2] - B[s][2]) ** 2) ** 0.5 > 6]
        print(f"最大の塩の産地が15kmより離れた所に変わった地図 {len(far)}/{len(A)}、内陸が最大の地図 {sum(v and v[0] == '内陸' for v in A.values())} → {sum(v and v[0] == '内陸' for v in B.values())}")
