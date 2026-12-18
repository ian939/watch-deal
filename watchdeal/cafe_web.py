"""시계거래소(네이버카페) 새 글을 수집 전용 브라우저(로그인 한 번 해 둔 크롬 프로필)로 읽는다. 읽기만 한다.
목록 = 게시판 832 의 브랜드별 검색 화면이 받아 오는 자료, 본문 = 글 화면이 받아 오는 자료.
작성자 이름·연락처는 저장하지 않는다 (양식의 '연락처' 줄은 버리고 전화번호 꼴은 지운다)."""
import html
import json
import random
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

KST = timezone(timedelta(hours=9))
CAFE = 18629593
TERMS = ["오메가", "까르띠에", "튜더", "IWC", "파네라이", "위블로", "제니스"]
FIELDS = {"모델번호": "model_no", "모델명": "model_name", "스템핑일자": "stamp", "리테일가": "retail", "판매가격": "price",
          "구성품": "parts", "시계상태": "condition", "수리여부": "repair", "하고 싶으신 말": "desc"}
PHONE = re.compile(r"01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}")


class Stop(Exception):
    """로그인 풀림·접근 제한. 더 읽지 않는다."""


def _text(content_html):
    t = re.sub(r"<(br|/p|/div|/li)[^>]*>", "\n", content_html or "", flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "", t)).replace("​", "").replace("\xa0", " ")
    t = t.split("★ 시계거래소 앱 다운로드")[0]
    return PHONE.sub("", re.sub(r"\n\s*\n+", "\n", t)).strip()


def parse_body(content_html):
    """양식 항목을 뽑는다. 양식이 없으면 글 전체를 raw 로."""
    out, cur = {}, None
    for line in _text(content_html).splitlines():
        m = re.match(r"\s*\d{1,2}\s*[.)]\s*([^:：]{2,12}?)\s*[:：]\s*(.*)", line)
        if m:
            name = m.group(1).strip()
            cur = FIELDS.get(name)
            if cur:
                out[cur] = m.group(2).strip()
            continue
        if cur == "desc" and line.strip():
            out["desc"] = (out.get("desc", "") + "\n" + line.strip()).strip()
    if "desc" in out:
        out["desc"] = out["desc"][:1500]
    if not any(out.get(k) for k in ("model_no", "model_name", "price")):
        out = {"raw": _text(content_html)[:1500]}
    return out


def _wait(page):
    page.wait_for_timeout(2000 + random.randint(0, 2000))          # 사람이 넘겨 보는 속도


def new_list(page, last, max_pages=3):
    """브랜드별 검색 첫 쪽에서 글번호가 last 보다 큰 글. 첫 쪽이 전부 새 글이면 한 쪽 더."""
    out = {}
    for term in TERMS:
        for n in range(1, max_pages + 1):
            got = []

            def on(r, got=got):
                if "/search/articles" in r.url:
                    try:
                        got.append(r.json())
                    except Exception:
                        pass

            page.on("response", on)
            try:
                resp = page.goto(f"https://cafe.naver.com/f-e/cafes/{CAFE}/menus/832?page={n}&size=50&ta=SUBJECT&p=1M&q={quote(term)}",
                                 wait_until="domcontentloaded", timeout=45000)
                for _ in range(30):
                    if got:
                        break
                    page.wait_for_timeout(300)
            finally:
                page.remove_listener("response", on)
            if not resp or resp.status != 200 or not got:
                raise Stop(f"목록을 받지 못함 ({term} {n}쪽, http {resp.status if resp else None})")
            arts = [a["item"] for a in (got[0].get("result") or {}).get("articleList", []) if a.get("type") == "ARTICLE"]
            fresh = [a for a in arts if a["articleId"] > last]
            for a in fresh:
                out.setdefault(a["articleId"], dict(id=a["articleId"], head=f"[{a.get('headName') or ''}]", term=term,
                                                    title=re.sub(r"<[^>]+>", "", html.unescape(a.get("subject") or "")),
                                                    date=(a.get("addDate") or "")[:16].replace("T", " ")))
            _wait(page)
            if not arts or len(fresh) < len(arts):
                break
    return list(out.values())


def read_body(page, it):
    """글 화면을 열고(본문은 화면 안 틀에 그려져 따로 실려 오지 않는다), 같은 로그인으로 본문 자료를 받는다."""
    got = []
    try:
        page.goto(f"https://cafe.naver.com/f-e/cafes/{CAFE}/articles/{it['id']}", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(800)
        r = page.context.request.get(f"https://apis.naver.com/cafe-web/cafe-articleapi/v2.1/cafes/{CAFE}/articles/{it['id']}?useCafeId=true",
                                     headers={"referer": "https://cafe.naver.com/"}, timeout=30000)
        try:
            got.append((r.status, r.json()))
        except Exception:
            got.append((r.status, {}))
    except Exception:
        pass
    b = dict(id=it["id"], term=it["term"], head=it["head"], title=it["title"])
    if not got:
        return {**b, "error": "본문 자료가 오지 않음"}
    status, d = got[0]
    res = d.get("result") or {}
    if status == 401 or "로그인" in str(res.get("reason", "")):
        raise Stop("네이버 로그인이 풀렸습니다. py cafe_login.py 로 다시 로그인하세요")
    art = res.get("article")
    if status != 200 or not art:
        return {**b, "error": str(res.get("reason") or f"http {status}")[:80]}
    b.update(parse_body(art.get("contentHtml")))
    b["head"] = f"[{art.get('head') or it['head'].strip('[]')}]"
    b["photos"] = (art.get("contentHtml") or "").count("<img")
    if art.get("writeDate"):
        b["posted"] = datetime.fromtimestamp(int(art["writeDate"]) / 1000, KST).strftime("%Y-%m-%d %H:%M")
    return b


def collect(ctx, last, retry=(), limit=150):
    """(목록, 본문들, 멈춘 사유). retry = 전에 본문을 못 읽은 글. 멈춰도 그때까지 읽은 것은 돌려준다."""
    page = ctx.new_page()
    items, bodies, stopped = [], [], ""
    try:
        items = new_list(page, last)
        fails = 0
        for it in sorted(items + list(retry), key=lambda x: x["id"])[:limit]:
            if it["head"] == "[삽니다]":
                continue
            b = read_body(page, it)
            bodies.append(b)
            fails = fails + 1 if b.get("error") else 0
            if fails >= 5:
                raise Stop("본문 연속 5건 실패")
            _wait(page)
    except Stop as e:
        stopped = str(e)
    return items, bodies, stopped
