"""중고나라 판매글 채워 넣기.  py post_joongna.py zenith iwc
판매글 쓰기 화면에 사진·상품명·설명·가격을 채우고 **멈춘다. '등록 완료'는 누르지 않는다.**
내용은 data/posts.json (git 제외). 연락처는 넣지 않는다 (중고나라가 개인 연락처 기재를 제재함)."""
import glob
import json
import os
import sys

from playwright.sync_api import sync_playwright

import cafe_login

HERE = os.path.dirname(os.path.abspath(__file__))
FORM = "https://web.joongna.com/product/form?type=regist"


def fill(page, post, shot):
    page.goto(FORM, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(3000)
    if "/signin" in page.url:                                  # 로그인이 풀렸으면 창에서 직접 로그인할 때까지 기다린다
        print("중고나라 로그인이 풀렸습니다 — 열린 창에서 로그인해 주세요 (10분 기다림)", flush=True)
        page.wait_for_url("**/product/form**", timeout=600000)
    page.wait_for_selector("input[type=file]", state="attached", timeout=30000)
    page.wait_for_timeout(2000)
    files = sorted(glob.glob(os.path.join(post["folder"], "*.jpg")))[:10]
    page.locator("input[type=file]").first.set_input_files(files)
    page.wait_for_timeout(8000)
    page.get_by_placeholder("상품명을 입력해주세요").fill(post["jn_title"])
    page.wait_for_timeout(1500)
    page.locator("textarea").first.fill(post["jn_body"])
    price = page.locator("#productPrice")                     # 읽기 전용으로 시작한다 — 눌러서 풀리면 친다
    price.scroll_into_view_if_needed()
    price.click()
    page.wait_for_timeout(800)
    sheet = page.get_by_placeholder("가격을 입력해 주세요.", exact=True)     # '판매가 설정' 옆 창
    sheet.click()
    page.keyboard.type(str(post["price"]), delay=40)
    page.wait_for_timeout(500)
    page.get_by_role("button", name="입력 완료").click()
    page.wait_for_timeout(1200)
    info = "가격칸: " + str(price.evaluate("e => e.value"))
    page.wait_for_timeout(2500)
    page.screenshot(path=shot, full_page=True)
    return info


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    posts = json.load(open(os.path.join(HERE, "data", "posts.json"), encoding="utf-8"))
    with sync_playwright() as p:
        ctx = cafe_login.open_ctx(p, False)
        for key in sys.argv[1:]:
            page = ctx.new_page()
            try:
                txt = fill(page, posts[key], os.path.join(HERE, "probe", f"jn_{key}.png"))
                print(f"{key}: 채움\n{txt}\n-----", flush=True)
            except Exception as e:
                print(f"{key}: 실패 {str(e)[:300]}", flush=True)
        print("창에서 확인 후 직접 '등록 완료'를 누르세요.", flush=True)
        try:
            for _ in range(60 * 45):
                live = [pg for pg in ctx.pages if not pg.is_closed() and "joongna.com" in pg.url]
                if not live:
                    break
                live[0].wait_for_timeout(1000)
            cafe_login.save(ctx)
            ctx.close()
        except Exception:
            pass
