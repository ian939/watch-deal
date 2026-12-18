"""중고나라(web.joongna.com) 검색 화면을 브라우저로 열어, 화면에 실려 오는 매물 목록을 읽는다 (로그인 없음).
목록은 최신순 50건씩 ?page=N 으로 넘어간다. 본문과 좌표는 상세 화면에만 있다."""
import json
import random
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from . import db

MIN_PRICE = 1_500_000        # 이보다 싼 것은 줄·부품·저가 시계라 저장하지 않는다
MAX_PAGES = 12
DAYS = 35
STATUS = {0: "selling", 1: "reserved", 2: "reserved", 3: "sold"}
KST = timezone(timedelta(hours=9))


def _flight(html):
    """화면 원문에 조각조각 실린 자료를 이어 붙인다."""
    return "".join(json.loads('"' + m + '"') for m in re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', html))


def _objects(s, start):
    """start 로 시작하는 JSON 객체를 전부 꺼낸다."""
    out = []
    for m in re.finditer(re.escape(start), s):
        i, j, depth, instr, esc = m.start(), m.start(), 0, False, False
        while j < len(s):
            c = s[j]
            if instr:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    instr = False
            elif c == '"':
                instr = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        try:
            out.append(json.loads(s[i:j + 1]))
        except ValueError:
            pass
    return out


def _utc(kst_text):
    try:
        return datetime.strptime(kst_text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=KST).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None


def collect(page, con, brand, query, max_pages=MAX_PAGES):
    since = (datetime.now(timezone.utc) - timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = new = 0
    for n in range(1, max_pages + 1):
        resp = page.goto(f"https://web.joongna.com/search/{quote(query)}?sortType=RECENT_SORT&page={n}", wait_until="domcontentloaded", timeout=45000)
        if not resp or resp.status != 200:
            db.log_run(con, "joongna", query, found, new, f"http {resp.status if resp else None} (쪽 {n})")
            break
        items = [x for x in _objects(_flight(resp.text()), '{"seq":') if "price" in x and "title" in x and x.get("objectType", "product") == "product"]
        if not items:
            break
        old = 0
        for x in items:
            when = _utc(x.get("sortDate"))
            if when and when < since:
                old += 1
                continue
            if not x.get("price") or x["price"] < MIN_PRICE:
                continue
            found += 1
            new += db.upsert(con, {
                "source": "joongna", "source_id": str(x["seq"]), "url": f"https://web.joongna.com/product/{x['seq']}",
                "title": x.get("title"), "price": int(x["price"]), "status": STATUS.get(x.get("state"), "selling"),
                "created_at": when, "updated_at": when, "region": (x.get("locationNames") or [x.get("mainLocationName")])[0],
                "image": x.get("url"), "query": query, "brand": brand,
            })
        if old > len(items) // 2:               # 최신순이라 여기부터는 기간 밖
            break
        page.wait_for_timeout(1500 + random.randint(0, 2000))
    db.log_run(con, "joongna", query, found, new)
    return found, new


def fill_details(page, con, limit=400):
    """본문이 비어 있는 매물의 상세 화면을 열어 본문과 직거래 좌표를 채운다."""
    rows = con.execute("SELECT source_id FROM listings WHERE source='joongna' AND body IS NULL ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    done = 0
    for row in rows:
        sid, body, lat, lon = row["source_id"], "", None, None
        try:
            resp = page.goto(f"https://web.joongna.com/product/{sid}", wait_until="domcontentloaded", timeout=45000)
            s = _flight(resp.text()) if resp and resp.status == 200 else ""
            m = re.search(r'"productDescription":("(?:[^"\\]|\\.)*")', s)
            if m:
                body = json.loads(m.group(1))
            g = re.search(r'"lon":([\d.]+),"lat":([\d.]+)', s)
            if g:
                lon, lat = float(g.group(1)), float(g.group(2))
        except Exception:
            pass
        con.execute("UPDATE listings SET body=?, lat=COALESCE(?, lat), lon=COALESCE(?, lon) WHERE source='joongna' AND source_id=?", (body, lat, lon, sid))
        con.commit()
        done += bool(body)
        page.wait_for_timeout(1500 + random.randint(0, 2500))
    return done
