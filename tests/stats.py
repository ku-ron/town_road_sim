"""大きい街がどんな場所にできるかを、条件を変えて数える(ページ内「40枚の地図でまとめると」の元)。
  python3 tests/stats.py                 全条件を40枚ずつ(1条件につき数分)
  python3 tests/stats.py noboat --maps 8 条件と枚数を絞る
各値は「街の割合 / 住める土地全体の割合」。隣国なし、気候は中間、西風。"""
import argparse, json
from collections import defaultdict
from pathlib import Path
from playwright.sync_api import sync_playwright

CASES = {
    "base": {"boat": 1, "stay": 1, "ship": 1},           # 既定
    "noship": {"boat": 1, "stay": 1, "ship": 0},         # 積み替えの人手を数えない
    "noboat": {"boat": 0, "stay": 1, "ship": 1},         # 船を使わない
    "noboat-nostay": {"boat": 0, "stay": 0, "ship": 1},  # さらに難所の手前で泊まらない
}
ap = argparse.ArgumentParser()
ap.add_argument("cases", nargs="*", default=list(CASES))
ap.add_argument("--maps", type=int, default=40)
a = ap.parse_args()
URL = (Path(__file__).resolve().parent.parent / "index.html").as_uri()
LABEL = {"mouth": "河口", "ford": "浅瀬", "pass": "峠のふもと", "conf": "合流点", "coast": "海辺", "any3": "本の三つ"}

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page()
    pg.goto(URL)
    pg.wait_for_timeout(300)
    pg.wait_for_function("document.getElementById('busy').hidden", timeout=90000)
    pg.evaluate("__t.gates([])")
    for name in a.cases:
        tot, m = defaultdict(lambda: [0, 0]), 0
        for s in range(a.maps):
            kind = ["range", "basin", "inner", "isle"][s % 4]
            pg.evaluate(f"__t.go('{kind}',{1000 + s * 37},{json.dumps({'nat': 1, **CASES[name]})})")
            pg.evaluate("__t.year(600)")
            e = pg.evaluate("__t.ev()")
            if not e.pop("n"):
                continue
            m += 1
            for k, v in e.items():
                tot[k][0] += v[0]
                tot[k][1] += v[1]
        print(name, f"{m}枚", "  ".join(f"{LABEL[k]} {v[0] / m:.0%}/{v[1] / m:.0%}" for k, v in tot.items()), flush=True)
    b.close()
