"""수집 실행.  py run.py daangn | bunjang | joongna | details | all  [--brand 오메가] [--limit 400]"""
import argparse
import random
import sys

from playwright.sync_api import sync_playwright

from watchdeal import bunjang, daangn, db, joongna
from watchdeal.queries import all_queries, bunjang_queries

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("what", choices=["daangn", "bunjang", "joongna", "details", "all"])
ap.add_argument("--brand")
ap.add_argument("--limit", type=int, default=400)
a = ap.parse_args()

con = db.connect()
with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_context(locale="ko-KR", viewport={"width": 1280, "height": 900}).new_page()
    for name, mod in (("daangn", daangn), ("bunjang", bunjang), ("joongna", joongna)):
        if a.what not in (name, "all"):
            continue
        for brand, q in (all_queries if name == 'daangn' else bunjang_queries)(a.brand):
            try:
                found, new = mod.collect(page, con, brand, q)
                con.commit()
                print(f"{name:8} {q:16} 찾음 {found:4}  새 매물 {new:4}", flush=True)
            except Exception as e:
                db.log_run(con, name, q, 0, 0, "ERR " + str(e)[:200])
                print(f"{name:8} {q:16} 실패: {str(e)[:120]}", flush=True)
            page.wait_for_timeout(2000 + random.randint(0, 3000))
    if a.what in ("details", "bunjang", "all"):
        n = bunjang.fill_details(page, con, a.limit)
        print(f"번개장터 상세 {n}건 채움", flush=True)
    if a.what in ("details", "joongna", "all"):
        n = joongna.fill_details(page, con, a.limit)
        print(f"중고나라 상세 {n}건 채움", flush=True)
    browser.close()
for r in con.execute("SELECT source, COUNT(*) n, SUM(body IS NOT NULL AND body!='') b FROM listings GROUP BY source"):
    print(dict(r))
