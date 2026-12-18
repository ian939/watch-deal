"""시계거래소(네이버카페) 새 글 확인.  작업 스케줄러가 하루 4번(08·13·18·22시) 부른다.

수집 전용 크롬 프로필(py cafe_login.py 로 네이버 로그인을 한 번 해 둔 것)로 브랜드별 검색 첫 쪽을 열어
마지막으로 본 글번호보다 큰 글만 읽는다 → DB 에 넣고 → watch.py 로 후보 계산·알림.
읽기만 한다 (글쓰기·댓글·쪽지·채팅 없음). 작성자 이름·연락처는 저장하지 않는다.   py cafe_watch.py [--dry]
"""
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)
from watch import log, run                 # noqa: E402
from watchdeal import cafe, cafe_web, db   # noqa: E402

TERMS = cafe_web.TERMS


def fail(why, dry):
    """못 읽었으면 기록하고 나에게 알린다 (조용히 넘어가지 않게)."""
    log("카페: " + why)
    if not dry:
        import notify
        env = notify.read_env()
        if env.get("TELEGRAM_BOT_TOKEN") and env.get("TELEGRAM_CHAT_ID"):
            notify.send(env, "시계거래소 새 글을 읽지 못했습니다: " + notify.escape(why))


def main():
    dry = "--dry" in sys.argv
    con = db.connect()
    last = con.execute("SELECT MAX(CAST(source_id AS INTEGER)) FROM listings WHERE source='cafe'").fetchone()[0] or 0
    retry = [dict(id=int(r["source_id"]), head="[팝니다]", term=r["query"], title=r["title"], date="") for r in con.execute(
        "SELECT source_id, query, title FROM listings WHERE source='cafe' AND body IS NULL AND status!='wanted' "
        "AND first_seen >= datetime('now', '-5 days') AND (raw IS NULL OR raw NOT LIKE '%\"error\": \"%')")]     # 전에 본문을 못 읽은 글
    con.close()
    log(f"카페 시작: 글번호 {last} 뒤부터" + (f", 본문 다시 읽기 {len(retry)}건" if retry else ""))
    from playwright.sync_api import sync_playwright
    import cafe_login
    try:
        with sync_playwright() as p:
            ctx = cafe_login.open_ctx(p, True)
            if not cafe_login.logged_in(ctx):
                ctx.close()
                fail("네이버 로그인이 없습니다. py cafe_login.py 로 로그인하세요", dry)
                return
            items, bodies, stopped = cafe_web.collect(ctx, last, retry)
            cafe_login.save(ctx)            # 갱신된 로그인 쿠키
            ctx.close()
    except Exception as e:
        fail("브라우저 오류 " + repr(e)[:200], dry)
        return
    if stopped:
        fail("멈춤 — " + stopped, dry)
    d = {"list": items + retry, "bodies": bodies}
    items = d["list"]
    if not bodies and not [x for x in items if int(x["id"]) > last]:
        log("카페: 새 글 없음")
        return
    folder = os.path.join("data", "cafe_inc", datetime.now().strftime("%Y%m%d_%H%M"))
    os.makedirs(folder)
    for t in TERMS:
        sub = [x for x in items if x.get("term") == t]
        if sub:
            json.dump(sub, open(os.path.join(folder, f"list_{t}.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(d.get("bodies", []), open(os.path.join(folder, "bodies.json"), "w", encoding="utf-8"), ensure_ascii=False)
    n_list, n_body, new = cafe.load(folder)
    log(f"카페: 목록 {n_list}건, 본문 {n_body}건, 새 매물 {new}건")
    code, out = run("watch.py", "--no-collect", *(["--dry"] if dry else []))       # 후보 다시 계산 + 알림
    if code:
        log("카페 뒤 계산 실패: " + out.strip()[-300:])


if __name__ == "__main__":
    main()
