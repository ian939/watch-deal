"""이 컴퓨터(또는 GitHub 실행기)에서 세 사이트의 공개 검색 화면이 열리는지만 본다. 저장하지 않는다."""
import sqlite3
import sys

from playwright.sync_api import sync_playwright

from watchdeal import bunjang, daangn, db, joongna

sys.stdout.reconfigure(encoding="utf-8")
con = sqlite3.connect(":memory:")
con.row_factory = sqlite3.Row
con.executescript(db.SCHEMA)
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"   # 실행기는 리눅스라 윈도우 크롬 이름으로
    page = b.new_context(locale="ko-KR", viewport={"width": 1280, "height": 900}, user_agent=ua).new_page()
    for name, fn in (("daangn", lambda: daangn.collect(page, con, "튜더", "튜더 블랙베이")),
                     ("bunjang", lambda: bunjang.collect(page, con, "튜더", "튜더", max_more=1)),
                     ("joongna", lambda: joongna.collect(page, con, "튜더", "튜더", max_pages=1))):
        try:
            print(name, "찾음", fn()[0])
        except Exception as e:
            print(name, "실패", str(e)[:200])
    print("상세", "번개", bunjang.fill_details(page, con, 2), "중고나라", joongna.fill_details(page, con, 2))
    b.close()
for r in con.execute("SELECT source, query, found, note FROM runs"):
    print(tuple(r))
