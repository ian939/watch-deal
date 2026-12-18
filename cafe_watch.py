"""시계거래소(네이버카페) 새 글 확인.  작업 스케줄러가 하루 4번(08·13·18·22시) 부른다.

카페는 로그인이 필요해 Aside(로그인된 브라우저)에게 읽기만 시킨다: 브랜드별 검색 첫 쪽에서
마지막으로 본 글번호보다 큰 글만 열어 양식 항목을 받아 온다 → DB 에 넣고 → watch.py 로 후보 계산·알림.
글쓰기·댓글·쪽지·채팅은 하지 않는다. 작성자 이름·연락처는 받지 않는다.   py cafe_watch.py [--dry]
"""
import glob
import json
import os
import subprocess
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)
from watch import NOWIN, log, run          # noqa: E402
from watchdeal import cafe, db             # noqa: E402

ASIDE = os.path.expandvars(r"%LOCALAPPDATA%\Aside\CLI\current\aside.exe")
SESSIONS = os.path.expanduser(r"~\.aside\u\0\sessions")
TERMS = ["오메가", "까르띠에", "튜더", "IWC", "파네라이", "위블로", "제니스"]

PROMPT = """읽기 전용 작업입니다. 글쓰기, 댓글, 쪽지, 채팅, 좋아요, 앱채팅 링크 등 어떤 것도 누르지 말고 읽기만 하세요.
네이버 카페 시계거래소(clubid 18629593) 게시판 menuid 832 에서 새로 올라온 판매글만 읽습니다.
1) 다음 검색어를 차례로 검색합니다: {terms}. 주소는 https://cafe.naver.com/f-e/cafes/18629593/menus/832?page=1&size=50&ta=SUBJECT&p=1M&q=검색어 입니다.
   목록에서 글번호(article id)가 {last} 보다 큰 글만 모읍니다 (id, head=말머리, title, date=목록에 보이는 그대로, term=검색어). 첫 쪽의 글이 전부 {last} 보다 크면 page 를 올려 한 쪽 더 봅니다 (최대 3쪽).
2) 모은 글 중 말머리가 [삽니다] 가 아닌 것을 글번호 중복 없이 하나씩 엽니다. 주소는 https://cafe.naver.com/f-e/cafes/18629593/articles/글번호 입니다.
   각 글에서 양식 항목을 뽑습니다: 모델번호, 모델명, 스템핑일자, 리테일가, 판매가격, 구성품, 상태, 수리 여부, 자유 설명 글 전체(최대 1500자), 본문 사진 개수, 작성일시, 현재 말머리. 양식 항목을 못 찾으면 본문 글 전체를 raw 에 넣습니다.
3) 사람이 넘겨 보는 속도로 쪽·글마다 2~4초 무작위로 쉬고, 코드 반복문으로 처리하세요.
4) 연락처, 전화번호, 앱채팅 링크, 이메일, 작성자 닉네임, 아이디는 저장하지 말고, 설명 안의 전화번호 형태는 지우세요.
5) 결과는 이번 세션 artifacts 폴더에 cafe_new.json 한 파일로 저장합니다. 형식: {{"list": [{{id, head, title, date, term}}], "bodies": [{{id, term, head, title, posted, model_no, model_name, stamp, retail, price, parts, condition, repair, desc, photos, raw, error}}]}}. 새 글이 없으면 빈 배열로 저장합니다. 못 읽은 글은 error 에 사유만 적고 넘어갑니다.
6) 로그인이 풀려 있으면 로그인하지 말고 멈추세요. 캡차, 접근 제한, 경고 화면이 나오면 즉시 멈추세요. 이 경우 cafe_new.json 에 {{"stopped": "사유"}} 만 저장합니다.
마지막에 새 글 건수, 실패 건수, 저장 파일 경로만 한국어로 간단히 보고."""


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
    con.close()
    log(f"카페 시작: 글번호 {last} 뒤부터")
    start = time.time()
    try:
        p = subprocess.run([ASIDE, "exec", "--agent", "claude-code", "--title", "시계거래소 새 글 읽기", "--timeout", "25m",
                            PROMPT.format(terms=", ".join(TERMS), last=last)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=28 * 60, creationflags=NOWIN)
        tail = ((p.stdout or "") + (p.stderr or "")).strip()[-300:]
    except Exception as e:
        log("카페: Aside 실행 실패 " + repr(e)[:200])
        return
    files = [f for f in glob.glob(os.path.join(SESSIONS, "*", "artifacts", "cafe_new.json")) if os.path.getmtime(f) >= start]
    if not files:
        why = "Aside 크레딧이 없습니다 (402)" if "Insufficient credits" in tail else "결과 파일이 없습니다. " + tail.replace("\n", " ")[-150:]
        fail(why, dry)
        return
    d = json.load(open(max(files, key=os.path.getmtime), encoding="utf-8"))
    if d.get("stopped"):
        fail("멈춤 — " + str(d["stopped"])[:200], dry)
        return
    items = [x for x in d.get("list", []) if int(x["id"]) > last]
    if not items:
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
