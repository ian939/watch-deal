"""중고나라 로그인 창.  py joongna_login.py  — 열린 크롬 창에서 직접 로그인하면 저장하고 닫는다 (10분 기다림)."""
import sys

from playwright.sync_api import sync_playwright

import cafe_login

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with sync_playwright() as p:
        ctx = cafe_login.open_ctx(p, False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://web.joongna.com/product/form?type=regist", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)
        try:
            if "/signin" in page.url:
                print("창에서 로그인해 주세요.", flush=True)
                page.wait_for_url("**/product/form**", timeout=600000)
                page.wait_for_timeout(3000)
            print("중고나라 로그인 확인됨", flush=True)
        except Exception:
            print("로그인하지 않고 끝남", flush=True)
        cafe_login.save(ctx)
        ctx.close()
