"""키워드 감시 한 바퀴.  작업 스케줄러가 30분마다 부른다.

  py watch.py            keywords.txt 의 키워드로 당근·번개장터·중고나라 새 글 확인 → 후보 다시 계산 → 걸리면 텔레그램
  py watch.py --dry      보내지 않고 보낼 내용만 기록
  py watch.py --no-collect   수집은 건너뛰고 계산·알림만
  py watch.py --push     알림을 보냈으면 후보 화면(docs/index.html)도 올린다

1차 필터 = deals.py 의 조건 그대로 (예산·수도권·판매중·여성용/쿼츠 제외·깎아서라도 순차익 50만원).
시계거래소(카페)는 로그인된 브라우저로 사람이 읽어야 해서 여기서는 보지 않는다.
기록은 data/watch.log.  판매자에게는 아무것도 보내지 않는다.
"""
import argparse
import os
import random
import subprocess
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
LOG, LOCK, KW = "data/watch.log", "data/watch.lock", "keywords.txt"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def log(msg):
    line = f"{datetime.now():%m-%d %H:%M:%S} {msg}"
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    if sys.stdout:
        try:
            print(line, flush=True)
        except Exception:
            pass


def run(*cmd):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable.replace("pythonw", "python"), *cmd], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=env, creationflags=NOWIN)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def collect(kws, headless):
    from playwright.sync_api import sync_playwright
    from watchdeal import bunjang, daangn, db, joongna, keywords
    from watchdeal.queries import QUERIES
    con, total = db.connect(), 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=[] if headless else ["--window-position=-2400,0", "--window-size=1280,900"])
        ua = browser.new_context().new_page().evaluate("navigator.userAgent").replace("Headless", "")   # 중고나라는 'HeadlessChrome' 을 막는다
        page = browser.new_context(locale="ko-KR", viewport={"width": 1280, "height": 900}, user_agent=ua).new_page()
        jobs = []
        for kw in kws:
            brand = keywords.brand_of(kw)
            only_brand = brand and len(kw.split()) == 1
            # 브랜드만 적은 줄: 당근은 브랜드 이름만으로는 옷·향수가 섞여 모델 검색어 묶음으로 나눠 찾는다
            for q in (QUERIES[brand] if only_brand else [kw]):
                jobs.append(("daangn", q, lambda q=q, brand=brand: daangn.collect(page, con, brand, q)))
            jobs.append(("bunjang", kw, lambda kw=kw, brand=brand: bunjang.collect(page, con, brand, kw, max_more=1)))      # 시계 카테고리 최신순
            jobs.append(("joongna", kw, lambda kw=kw, brand=brand: joongna.collect(page, con, brand, kw, max_pages=1)))     # 최신순 50건
        for name, q, fn in jobs:
            try:
                found, new = fn()
                con.commit()
                total += new
                if new or not found:
                    log(f"  {name:8} {q}: 찾음 {found}, 새 글 {new}")
            except Exception as e:
                log(f"  {name:8} {q}: 실패 {str(e)[:120]}")
            page.wait_for_timeout(1500 + random.randint(0, 2500))
        b = bunjang.fill_details(page, con, 30)          # 새 글의 본문·지역
        j = joongna.fill_details(page, con, 30)
        browser.close()
    return total, b + j


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--no-collect", action="store_true")
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--show", action="store_true", help="브라우저 창을 화면 밖에 띄운다 (창 없이 열면 막힐 때)")
    ap.add_argument("--grade", default="높음,중간")
    a = ap.parse_args()
    os.makedirs("data", exist_ok=True)
    if os.path.exists(LOCK) and time.time() - os.path.getmtime(LOCK) < 25 * 60:
        log("앞 바퀴가 아직 돌고 있어 건너뜀")
        return
    open(LOCK, "w").write(str(os.getpid()))
    try:
        from watchdeal import keywords
        if not os.path.exists(KW):
            log(f"{KW} 가 없습니다")
            return
        kws = keywords.load(KW)
        if not kws:
            log(f"{KW} 에 키워드가 없습니다")
            return
        log(f"시작: 키워드 {len(kws)}개")
        if not a.no_collect:
            new, det = collect(kws, not a.show)
            log(f"수집 끝: 새 글 {new}건, 본문 채움 {det}건")
        code, out = run("deals.py")
        if code:
            log("후보 계산 실패: " + out.strip()[-400:])
            return
        cmd = ["notify.py", "deals", "--keywords", KW, "--grade", a.grade] + ([] if a.push else ["--no-page"]) + (["--dry"] if a.dry else [])
        code, out = run(*cmd)
        log("알림: " + out.strip()[:1500])
        if a.push and not a.dry and "보냄:" in out:
            for g in (["git", "add", "docs/index.html"], ["git", "commit", "-q", "-m", "후보 화면 갱신"], ["git", "push", "-q"]):
                r = subprocess.run(g, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NOWIN)
                if r.returncode:
                    log("화면 올리기 실패: " + (r.stderr or r.stdout).strip()[:200])
                    break
    except Exception as e:
        log("오류: " + repr(e)[:400])
    finally:
        try:
            os.remove(LOCK)
        except OSError:
            pass


if __name__ == "__main__":
    main()
