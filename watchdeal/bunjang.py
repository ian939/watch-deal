"""번개장터 검색 화면을 브라우저로 열고 아래로 내리며, 화면이 받아 오는 목록을 읽는다.
본문은 목록에 없어 가격 기준을 넘는 매물만 상세 화면을 한 번씩 연다 (이미 본문이 있으면 건너뜀)."""
import json
import random
from urllib.parse import quote

from . import db

STATUS = {"SELLING": "selling", "RESERVED": "reserved", "SOLD_OUT": "sold", "SOLD": "sold"}
MIN_DETAIL_PRICE = 1_500_000   # 줄·부품·저가 모델은 상세를 열지 않는다
MAX_MORE = 40


def _find_products(o, out):
    if isinstance(o, dict):
        if o.get("pid") and "name" in o and "price" in o:
            if not o.get("ad"):
                out[o["pid"]] = o
            return
        for v in o.values():
            _find_products(v, out)
    elif isinstance(o, list):
        for v in o:
            _find_products(v, out)


def collect(page, con, brand, query, max_more=MAX_MORE):
    """시계 카테고리 · 최근 한 달 등록 · 예약/판매완료 포함 · 최신순으로 열고 '더보기'를 끝까지 누른다."""
    items = {}

    def on_resp(r):
        if "api.bunjang.co.kr/api/search" in r.url and "filter-detail" not in r.url:
            try:
                _find_products(json.loads(r.text()), items)
            except Exception:
                pass

    url = ("https://m.bunjang.co.kr/keywords/" + quote(query)
           + "?categoryId=" + quote('["421"]') + "&minCreatedAt=" + quote('["ONE_MONTH"]')
           + "&status=" + quote('["SOLD_OUT","RESERVED"]') + "&sort=" + quote('["latest"]'))
    page.on("response", on_resp)
    try:
        page.goto(url, wait_until="networkidle", timeout=45000)
        stale = 0
        for _ in range(max_more):
            before = len(items)
            btn = page.get_by_text("더보기", exact=True)
            if btn.count():      # 첫 쪽 뒤에만 버튼이 있고, 그다음부터는 아래로 내리면 이어서 불러온다
                btn.last.scroll_into_view_if_needed(timeout=5000)
                page.wait_for_timeout(500 + random.randint(0, 700))
                btn.last.click(timeout=5000)
            else:
                page.mouse.wheel(0, -1500)          # 살짝 올렸다 내려야 다음 묶음을 부른다
                page.wait_for_timeout(300)
                page.keyboard.press("End")
            for _ in range(15):
                if len(items) > before:
                    break
                page.wait_for_timeout(300)
            stale = stale + 1 if len(items) == before else 0
            if stale >= 2:
                break
            page.wait_for_timeout(700 + random.randint(0, 1000))
    except Exception as e:
        note = "ERR " + str(e)[:150]
    else:
        note = ""
    finally:
        page.remove_listener("response", on_resp)

    new = 0
    for pid, it in items.items():
        new += db.upsert(con, {
            "source": "bunjang", "source_id": str(pid),
            "url": f"https://m.bunjang.co.kr/products/{pid}",
            "title": it.get("name"), "price": it.get("price"),
            "status": STATUS.get(it.get("status"), it.get("status")),
            "updated_at": it.get("updatedAt"),
            "seller_id": str((it.get("shop") or {}).get("uid") or ""),
            "image": (it.get("productImage") or "").replace("{res}", "480"),
            "query": query, "brand": brand,
        })
    con.commit()
    db.log_run(con, "bunjang", query, len(items), new, note)
    return len(items), new


def fill_details(page, con, limit=400):
    """본문이 비어 있는 매물의 상세 화면을 열어 본문·등록일·지역·판매자 정보를 채운다."""
    rows = con.execute(
        "SELECT source_id FROM listings WHERE source='bunjang' AND body IS NULL AND price>=? "
        "ORDER BY updated_at DESC LIMIT ?", (MIN_DETAIL_PRICE, limit)).fetchall()
    done = 0
    for row in rows:
        pid = row["source_id"]
        got = {}

        def on_resp(r, pid=pid, got=got):
            if f"/products/{pid}/detail" in r.url:
                try:
                    got["d"] = json.loads(r.text())
                except Exception:
                    pass

        page.on("response", on_resp)
        try:
            page.goto(f"https://m.bunjang.co.kr/products/{pid}", wait_until="domcontentloaded", timeout=45000)
            for _ in range(20):
                if "d" in got:
                    break
                page.wait_for_timeout(300)
        except Exception:
            pass
        finally:
            page.remove_listener("response", on_resp)
        d = (got.get("d") or {}).get("data") or {}
        p = d.get("product") or {}
        if not p:
            con.execute("UPDATE listings SET body='' WHERE source='bunjang' AND source_id=?", (pid,))
            con.commit()
            continue
        shop = d.get("shop") or {}
        geo = p.get("geo") or {}
        db.upsert(con, {
            "source": "bunjang", "source_id": pid,
            "body": p.get("description") or "", "price": p.get("price"),
            "status": STATUS.get(p.get("saleStatus"), p.get("saleStatus")),
            "created_at": p.get("describedAt"), "updated_at": p.get("updatedAt"),
            "region": geo.get("address") or p.get("geoLabel"), "lat": geo.get("lat"), "lon": geo.get("lon"),
            "seller_reviews": shop.get("reviewCount"), "seller_sales": shop.get("salesCount"),
            "raw": {"condition": p.get("condition"), "category": (p.get("category") or {}).get("name"),
                    "brand": (p.get("brand") or {}).get("name"), "metrics": p.get("metrics"),
                    "trade": p.get("trade"), "imageCount": p.get("imageCount"),
                    "shopJoin": shop.get("joinDate"), "proshop": (shop.get("proshop") or {}).get("isProshop")},
        })
        con.commit()
        done += 1
        page.wait_for_timeout(1500 + random.randint(0, 2500))   # 사람이 넘겨 보는 속도
    return done
