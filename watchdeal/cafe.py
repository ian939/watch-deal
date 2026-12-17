"""시계거래소(네이버카페) 자료 넣기. 카페는 Aside(로그인된 브라우저)로 사람이 보듯 읽어 JSON 으로 받아 오고,
여기서는 그 파일을 listings 에 넣기만 한다.   py -m watchdeal.cafe data/cafe"""
import glob
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import db

KST = timezone(timedelta(hours=9))
STATUS = {"[판매완료]": "sold", "[팝니다]": "selling", "[판매 및 교환]": "selling", "[교환]": "selling", "[삽니다]": "wanted"}


FORM_KEYS = ("model_no", "model_name", "stamp", "retail", "price", "parts", "condition", "repair")


def clean_field(v):
    if not v:
        return ""
    lines = [re.sub(r"\(ex\.[^)]*\)|\(해당연도[^)]*\)", "", ln).strip() for ln in str(v).splitlines()]
    lines = [ln for ln in lines if ln and not re.fullmatch(r"[O0o\-.\s점]*O[O0o\-.\s점]*", ln)]
    return lines[0] if lines else ""


def parse_price(s):
    """'650만원', '6,500,000원', '1,250' (만원 생략) → 원"""
    if not s:
        return None
    s = str(s).replace(",", "").replace(" ", "")
    m = re.search(r"(\d+(?:\.\d+)?)억(\d+)?", s)
    if m:
        return int(float(m.group(1)) * 100_000_000) + int(m.group(2) or 0) * 10_000
    m = re.search(r"(\d+(?:\.\d+)?)(천만|만)", s)
    if m:
        return int(float(m.group(1)) * (10_000_000 if m.group(2) == "천만" else 10_000))
    m = re.search(r"\d+", s)
    if not m:
        return None
    v = int(m.group())
    if v < 100:
        return None
    return v * 10_000 if v < 100_000 else v      # 6자리 미만은 만원 단위로 적은 것


def parse_date(s, today=None):
    if not s:
        return None
    today = today or datetime.now(KST)
    s = str(s).strip()
    m = re.search(r"(20\d\d)[.\-/]\s?(\d{1,2})[.\-/]\s?(\d{1,2})\.?\s*(?:(\d{1,2}):(\d{2}))?", s)
    if m:
        y, mo, d, h, mi = (int(x) if x else 0 for x in m.groups())
        dt = datetime(y, mo, d, h, mi, tzinfo=KST)
    else:
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", s)
        if not m:
            return None
        dt = today.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(folder):
    con = db.connect()
    lists = {}
    for f in glob.glob(str(Path(folder) / "list_*.json")):
        term = Path(f).stem.split("_", 1)[1]
        mtime = datetime.fromtimestamp(Path(f).stat().st_mtime, KST)
        for it in json.load(open(f, encoding="utf-8")):
            lists.setdefault(str(it["id"]), {**it, "term": term, "_today": mtime})
    bodies = {}
    for bf in sorted(glob.glob(str(Path(folder) / "bodies*.json"))):
        for b in json.load(open(bf, encoding="utf-8")):
            if b.get("error") and str(b["id"]) in bodies:
                continue
            for k in FORM_KEYS:          # 양식의 안내 문구('OOOO (해당연도 백화점가)' 등)를 걷어낸다
                b[k] = clean_field(b.get(k))
            bodies[str(b["id"])] = b
    new = 0
    for aid, it in lists.items():
        b = bodies.get(aid, {})
        head = b.get("head") or it.get("head") or ""
        form = [f"{k}: {b[v]}" for k, v in (("모델번호", "model_no"), ("모델명", "model_name"), ("스템핑", "stamp"),
                                             ("리테일가", "retail"), ("구성품", "parts"), ("상태", "condition"),
                                             ("수리", "repair")) if b.get(v)]
        body = "\n".join(form + [b.get("desc") or b.get("raw") or ""]).strip() if b and not b.get("error") else None
        price = parse_price(b.get("price")) or parse_price(re.search(r"\d[\d,.]*\s?(?:만|억)", it["title"]).group()
                                                           if re.search(r"\d[\d,.]*\s?(?:만|억)", it["title"]) else None)
        new += db.upsert(con, {
            "source": "cafe", "source_id": aid,
            "url": f"https://cafe.naver.com/f-e/cafes/18629593/articles/{aid}",
            "title": it["title"], "body": body, "price": price,
            "status": STATUS.get(head, "selling"),
            "created_at": parse_date(b.get("posted")) or parse_date(it.get("date"), it["_today"]),
            "query": it["term"], "brand": it["term"],
            "raw": {k: b.get(k) for k in ("model_no", "model_name", "stamp", "retail", "price", "parts", "condition",
                                          "repair", "photos", "error")} if b else None,
        })
    con.commit()
    db.log_run(con, "cafe", "import", len(lists), new, f"bodies {len(bodies)}")
    return len(lists), len(bodies), new


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print("목록 %d건, 본문 %d건, 새 매물 %d건" % load(sys.argv[1] if len(sys.argv) > 1 else "data/cafe"))
