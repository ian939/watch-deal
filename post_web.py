"""시계거래소(카페)·중고나라 판매글을 한 크롬 창에서 채운다.  py post_web.py zenith [iwc ...] [--submit]

--submit 이 없으면 채우기만 하고 창을 열어 둔다 (각 탭에서 직접 '등록' / '등록 완료').
--submit 이면 등록 버튼까지 누르고 주소가 글 주소로 바뀌었는지 본다. 안 바뀌면 창을 열어 두니 직접 누른다.
내용은 data/posts.json. 네이버·중고나라 로그인은 cafe_login 의 전용 크롬 프로필을 쓴다."""
import json
import os
import re
import sys

from playwright.sync_api import sync_playwright

import cafe_login
import post_cafe
import post_joongna

HERE = os.path.dirname(os.path.abspath(__file__))


def press(page, name, done):
    """등록 버튼을 누르고 글 주소로 넘어갔는지."""
    try:
        page.get_by_role("button", name=name, exact=True).last.click(timeout=8000)
        page.wait_for_url(done, timeout=30000)
        return page.url
    except Exception:
        return ""


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    keys = [a for a in sys.argv[1:] if not a.startswith("--")]
    submit = "--submit" in sys.argv
    posts = json.load(open(os.path.join(HERE, "data", "posts.json"), encoding="utf-8"))
    with sync_playwright() as p:
        ctx = cafe_login.open_ctx(p, False)
        cafe_ok = cafe_login.logged_in(ctx)
        if not cafe_ok:
            print("시계거래소: 네이버 로그인이 없습니다 (py cafe_login.py) — 건너뜀", flush=True)
        left = 0
        for key in keys:
            post = posts[key]
            jobs = [("중고나라", post_joongna.fill, f"jn_{key}.png", "등록 완료", re.compile(r"/product/\d+"))]
            if cafe_ok:
                jobs.insert(0, ("시계거래소", post_cafe.fill, f"post_{key}.png", "등록", re.compile(r"/articles/\d+")))
            for name, fill, shot, button, done in jobs:
                page = ctx.new_page()
                try:
                    fill(page, post, os.path.join(HERE, "probe", shot))
                except Exception as e:
                    print(f"{key} {name}: 채우다 멈춤 — {str(e)[:200]}", flush=True)
                    left += 1
                    continue
                if not submit:
                    print(f"{key} {name}: 채움 — 창에서 '{button}' 을 누르면 올라갑니다", flush=True)
                    left += 1
                    continue
                url = press(page, button, done)
                if url:
                    print(f"{key} {name}: 등록함 {url}", flush=True)
                    page.close()
                else:
                    print(f"{key} {name}: 등록 버튼이 눌리지 않음 — 창에서 직접 '{button}' 을 눌러 주세요", flush=True)
                    left += 1
        try:
            for _ in range(60 * 45 if left else 0):           # 직접 누를 것이 남았으면 45분까지 열어 둔다
                live = [pg for pg in ctx.pages if not pg.is_closed() and ("joongna.com" in pg.url or "cafe.naver.com" in pg.url)]
                if not live:
                    break
                live[0].wait_for_timeout(1000)
            cafe_login.save(ctx)
            ctx.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
