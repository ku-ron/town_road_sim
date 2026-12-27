"""画面の操作をひととおり確かめる。 python3 tests/check.py [--maps 40]
動画の確認には H.264 を書き出せる Google Chrome が要る。"""
import argparse, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--maps", type=int, default=5, help="ランダム地形を何枚確かめるか")
ap.add_argument("--no-video", action="store_true")
a = ap.parse_args()
URL = (Path(__file__).resolve().parent.parent / "index.html").as_uri()
fails = []


def check(name, ok, note=""):
    print("OK " if ok else "NG ", name, note, flush=True)
    if not ok:
        fails.append(name)


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    pg = b.new_page(viewport={"width": 1280, "height": 800})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))

    def idle():
        pg.wait_for_timeout(150)
        pg.wait_for_function("document.getElementById('busy').hidden", timeout=60000)

    def names():
        return pg.locator("#gl b").all_text_contents()

    def panel(v):  # 「くわしい設定」を開く、閉じる
        if (pg.get_attribute("#mb", "aria-expanded") == "true") != v:
            pg.click("#mb")

    def number(n):
        pg.fill("#num", str(n))
        pg.press("#num", "Tab")
        idle()

    pg.goto(URL)
    idle()
    check("初期の隣国は東西", names() == ["西の国(海路)", "東の国(海路)"])

    pg.select_option("#preset", "free")
    idle()
    number(4)
    first = names()
    pg.click("#new")
    idle()
    number(4)
    check("同じ番号で同じ隣国", names() == first, " ".join(first))

    panel(True)
    pg.locator("#gl button").first.click()
    idle()
    edited = names()
    pg.reload()
    idle()
    check("変えた隣国が再読み込み後も残る", names() == edited)
    panel(True)
    pg.click("#g_rn")
    idle()
    check("自動の配置に戻せる", names() == first)

    panel(False)
    pg.evaluate("scrollTo(0,0)")
    pg.click("[data-m=up]")
    pg.mouse.move(400, 300)
    pg.mouse.down()
    pg.mouse.move(420, 380)
    pg.mouse.up()
    idle()
    v = pg.inner_text("#v0")
    pg.reload()
    idle()
    check("盛った山が再読み込み後も残る", pg.inner_text("#v0") == v)
    pg.click("#undo")
    idle()

    if not a.no_video:
        pg.click("#vopen")
        pg.select_option("#vlen", "15")
        pg.click("#vgo")
        pg.wait_for_selector("#vsave:visible", timeout=300000)
        with pg.expect_download() as d:
            pg.click("#vsave")
        check("動画を保存できる", Path(d.value.path()).stat().st_size > 100_000, d.value.suggested_filename)
        pg.click("#vclose")

    def history():
        pg.evaluate("__t.year(600)")
        return pg.evaluate("__t.pops()")

    pg.evaluate("scrollTo(0,0)")
    history()
    pg.evaluate("__t.pick(0)")
    now = pg.inner_text("#why")
    check("街を選ぶと理由が出る", "なぜ「" in now and "積み替え" in now and "うち鉄" in now)
    pg.evaluate("__t.year(200)")
    pg.evaluate("__t.pick(0)")
    early = pg.inner_text("#why")
    pg.evaluate("__t.year(600)")
    pg.evaluate("__t.pick(0)")
    check("年を戻すと理由も変わり、進めると元に戻る", early != now and pg.inner_text("#why") == now)

    with_res = history()
    panel(True)
    pg.uncheck("#o_res")
    idle()
    check("塩と鉄を外すと歴史が変わる", history() != with_res)
    pg.evaluate("__t.pick(0)")
    check("外すと塩と鉄の行が消える", "うち塩" not in pg.inner_text("#why"))
    pg.check("#o_res")
    idle()
    check("戻すと同じ歴史になる", history() == with_res)

    salt = pg.evaluate("__t.salt()")
    pg.evaluate("__t.year(200)")
    pg.evaluate("__t.year(600)")
    check("塩を多く出す所が計算で出て、年を戻しても同じ", len(salt) > 0 and pg.evaluate("__t.salt()") == salt, salt)

    def wood():
        return pg.inner_text("#s4"), pg.evaluate("document.getElementById('c').toDataURL().length")

    late = wood()
    pg.evaluate("__t.year(100)")
    early = wood()
    pg.evaluate("__t.year(600)")
    check("森が減り、年を戻すと元に戻る", int(early[0][:-1]) > int(late[0][:-1]) and wood() == late, f"{early[0]} → {late[0]}")
    pg.uncheck("#o_wood")
    idle()
    check("森の減少を外すと歴史が変わる", history() != with_res)
    pg.check("#o_wood")
    idle()
    check("森の減少を戻すと同じ歴史になる", history() == with_res)

    pg.check("#o_pack")
    idle()
    pg.check("#o_smelt")
    idle()
    both = history()
    check("山の積み替えと精錬で歴史が変わる", both != with_res)
    pg.evaluate("__t.pick(0)")
    check("理由に山の積み替えと精錬が出る", "山の積み替え" in pg.inner_text("#why") and "精錬" in pg.inner_text("#why"))
    pg.reload()
    idle()
    check("再読み込み後も設定と歴史が残る", pg.is_checked("#o_smelt") and history() == both)
    panel(True)
    pg.uncheck("#o_pack")
    idle()
    pg.uncheck("#o_smelt")
    idle()
    check("両方外すと元の歴史になる", history() == with_res)

    pg.select_option("#o_nat", "0")
    idle()
    pg.evaluate("__t.year(400)")
    check("本の規則で街ができる", "河口" in pg.inner_text("#v4"), pg.inner_text("#v4"))
    pg.select_option("#o_nat", "1")
    idle()

    for s in range(a.maps):
        pg.evaluate(f"__t.go('free',{9000 + s * 13})")
        pg.evaluate("__t.rg()")
        pg.evaluate("__t.year(600)")
        n = pg.evaluate("__t.ev()")["n"]
        ok = n >= 6 and "上りは0" in pg.inner_text("#v0") and ":0か所" in pg.inner_text("#v2")
        check(f"ランダム地形 {9000 + s * 13}", ok, f"大きい街 {n}")

    pg.set_viewport_size({"width": 390, "height": 844})
    pg.wait_for_timeout(200)
    check("スマホ幅で横にはみ出さない", pg.evaluate("document.documentElement.scrollWidth") <= 390)
    check("スクリプトのエラーなし", not errors, " / ".join(errors)[:300])
    b.close()
sys.exit(1 if fails else 0)
