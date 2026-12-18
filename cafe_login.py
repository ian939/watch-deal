"""수집 전용 브라우저에 네이버 로그인을 한 번 해 둔다.  py cafe_login.py
창이 뜨면 직접 로그인한다. 로그인되면 창이 닫힌다. 로그인 상태는 data/naver_profile 에만 남는다 (git 제외)."""
import json
import os
import sys
import time

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
PROFILE = os.path.join(HERE, "data", "naver_profile")
STATE = os.path.join(HERE, "data", "naver_cookies.json")     # 네이버 로그인 쿠키는 창을 닫으면 지워지는 종류라 따로 적어 둔다


def open_ctx(p, headless):
    kw = dict(user_data_dir=PROFILE, headless=headless, locale="ko-KR",
              args=["--disable-blink-features=AutomationControlled"])
    if headless:
        kw["viewport"] = {"width": 1280, "height": 900}
    else:                       # 보이는 창은 실제 창 크기를 따른다 (고정하면 아래쪽 버튼이 화면 밖으로 잘린다)
        kw["no_viewport"] = True
        kw["args"].append("--start-maximized")
    try:
        ctx = p.chromium.launch_persistent_context(channel="chrome", **kw)      # 설치된 크롬
    except Exception:
        ctx = p.chromium.launch_persistent_context(**kw)
    for f in (STATE, os.path.join(HERE, "data", "joongna_cookies.json")):
        if os.path.exists(f):
            ctx.add_cookies(json.load(open(f, encoding="utf-8")))
    return ctx


def save(ctx):
    cookies = ctx.cookies()
    json.dump([c for c in cookies if "naver.com" in c["domain"]], open(STATE, "w", encoding="utf-8"))
    jn = [c for c in cookies if "joongna.com" in c["domain"]]      # 중고나라 로그인도 갱신된 값으로 적어 둔다 (옛 값을 다시 넣으면 로그인이 풀린다)
    if jn:
        json.dump(jn, open(os.path.join(HERE, "data", "joongna_cookies.json"), "w", encoding="utf-8"))


def logged_in(ctx):
    return any(c["name"] == "NID_AUT" for c in ctx.cookies("https://naver.com"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with sync_playwright() as p:
        ctx = open_ctx(p, False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        if not logged_in(ctx):
            page.goto("https://nid.naver.com/nidlogin.login?url=https%3A%2F%2Fcafe.naver.com%2Ff-e%2Fcafes%2F18629593%2Fmenus%2F832")
            end = time.time() + 600
            while time.time() < end and not logged_in(ctx):
                page.wait_for_timeout(2000)
        ok = logged_in(ctx)
        page.wait_for_timeout(3000)
        if ok:
            save(ctx)
        ctx.close()
    print("로그인됨" if ok else "로그인되지 않았습니다")
