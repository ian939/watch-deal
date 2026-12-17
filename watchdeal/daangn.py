"""당근 검색 화면을 브라우저로 열어, 화면에 실려 오는 매물 목록을 읽는다 (로그인 없음, 전국 검색)."""
import random
from urllib.parse import quote, unquote

from . import db

STATUS = {"Ongoing": "selling", "Reserved": "reserved", "Closed": "sold"}


def _find_articles(o, out):
    if isinstance(o, dict):
        if "createdAt" in o and "price" in o and "title" in o and "href" in o:
            out.append(o)
            return
        for v in o.values():
            _find_articles(v, out)
    elif isinstance(o, list):
        for v in o:
            _find_articles(v, out)


def collect(page, con, brand, query):
    url = "https://www.daangn.com/kr/buy-sell/?search=" + quote(query)
    resp = page.goto(url, wait_until="domcontentloaded", timeout=45000)
    if not resp or resp.status != 200:
        db.log_run(con, "daangn", query, 0, 0, f"http {resp.status if resp else None}")
        return 0, 0
    page.wait_for_timeout(1500 + random.randint(0, 1500))
    ctx = page.evaluate("() => window.__remixContext ? window.__remixContext.state.loaderData : null")
    arts = []
    _find_articles(ctx, arts)
    new = 0
    for a in arts:
        href = a["href"]
        sid = unquote(href).rstrip("/").rsplit("-", 1)[-1]
        coords = (a.get("contentCoordinates") or [{}])[0] or {}
        try:
            price = int(float(a["price"])) if a.get("price") not in (None, "") else None
        except ValueError:
            price = None
        new += db.upsert(con, {
            "source": "daangn", "source_id": sid,
            "url": "https://www.daangn.com" + href,
            "title": a.get("title"), "body": a.get("content"), "price": price,
            "status": STATUS.get(a.get("status"), a.get("status")),
            "created_at": a.get("createdAt"), "updated_at": a.get("boostedAt"),
            "region": (a.get("region") or {}).get("name"),
            "lat": coords.get("latitude"), "lon": coords.get("longitude"),
            "image": a.get("thumbnail"), "query": query, "brand": brand,
        })
    db.log_run(con, "daangn", query, len(arts), new)
    return len(arts), new
