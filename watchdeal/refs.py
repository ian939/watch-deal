"""매물에서 레퍼런스 번호 · 연식(스탬핑 연도) · 구성을 뽑는다. 카페는 양식 칸을 먼저 쓰고, 나머지는 제목·본문 글에서 찾는다."""
import json
import re

REF_RX = {
    "오메가": [r"(?<!\d)(\d{3})[.\s]?(\d{2})[.\s]?(\d{2})[.\s]?(\d{2})[.\s]?(\d{2})[.\s]?(\d{3})(?!\d)", r"(?<![\d.])(\d{4})\.(\d{2})(?:\.00)?(?![\d])"],
    "까르띠에": [r"(?<![a-z0-9])(?:cr)?(w[a-z]{2,3}\d{4}|w\d{5}[a-z0-9]{2}|w\d[a-z]{2}\d{4}|w[a-z]\d{6}|wj[a-z]{2}\d{4}|hp[a-z]\d{5})(?![a-z0-9])"],
    "튜더": [r"(?<![a-z0-9])m?(7\d{4}[a-z]{0,3}\d?[a-z]{0,2}|2[58]\d{3}[a-z]{0,2}|91\d{3}|12\d{3}|28\d{3})(?:-\d{4})?(?![a-z0-9])"],
    "IWC": [r"iw\s?-?\s?(\d{4})[\s-]?(\d{2})(?!\d)"],
    "파네라이": [r"pam\s?[-_]?\s?0*(\d{3,4})(?!\d)"],
    "위블로": [r"(?<!\d)(\d{3})\.([a-z]{2})\.(\d{4})\.([a-z]{2})(?:\.[a-z0-9]{3,6})?"],
    "제니스": [r"(?<!\d)(\d{2})\.(\d{4})\.(\d{3,4}[a-z]?)(?:[/.](\d{2}))?"],
}


def reference(brand, title, body, raw=None):
    texts = []
    if raw:
        try:
            texts.append((json.loads(raw) or {}).get("model_no") or "")
        except Exception:
            pass
    texts += [title or "", (body or "")[:600]]
    for text in texts:
        t = text.lower()
        for i, rx in enumerate(REF_RX.get(brand, [])):
            m = re.search(rx, t)
            if not m:
                continue
            g = [x for x in m.groups() if x]
            if brand == "오메가":
                return ".".join(g)
            if brand == "IWC":
                return "IW" + g[0] + g[1]
            if brand == "파네라이":
                return f"PAM{int(g[0]):05d}"
            if brand == "튜더":
                ref = g[0].upper()
                if re.fullmatch(r"(19|20)\d\d\d?", ref):
                    continue
                return "M" + ref
            if brand == "위블로":
                return ".".join(x.upper() for x in g)
            if brand == "제니스":
                return ".".join(g[:3]).upper()
            return g[0].upper()
    return ""


def _yy(v):
    y = int(v)
    if y < 100:
        y += 2000 if y <= 26 else 1900
    return y if 1985 <= y <= 2026 else None


YEAR_RX = [
    r"(?<!\d)(20[0-2]\d|19[89]\d)\s?[.\-/]\s?(?:0?[1-9]|1[0-2])(?!\d)",                       # 2023.07 / 2023-7
    r"(?<!\d)(20[0-2]\d|19[89]\d|[012]\d)\s?년\s?(?:\d{1,2}\s?월)?\s?(?:\d{1,2}\s?일)?\s?(?:식|형|스탬핑|스템핑|스탬프|구매|구입|개런티|보증|국내|백화점|매장|부티크)",
    r"(?:스탬핑|스템핑|스탬프|구매일|구입일|개런티|보증서)\s?(?:일자|날짜|은|는|:)?\s?(20[0-2]\d|19[89]\d|[012]\d)\s?년",
    r"(?<!\d)(20[0-2]\d|[12]\d)\s?년\s?\d{1,2}\s?월",                                       # 23년 7월
    r"(?<!\d)(20[0-2]\d|[12]\d)\s?년\s?식",
]


def stamp_year(title, body, raw=None):
    if raw:
        try:
            s = (json.loads(raw) or {}).get("stamp") or ""
            m = re.search(r"(?<!\d)(20[0-2]\d|19[89]\d)(?!\d)", s) or re.search(r"(?<!\d)([012]\d)\s?(?:년|[.\-/])", s)
            if m and _yy(m.group(1)):
                return _yy(m.group(1))
        except Exception:
            pass
    for text in (title or "", (body or "")[:500]):
        # 오버홀·수리 날짜는 연식이 아니다
        text = re.sub(r"[^\n.]{0,25}(오버홀|수리|점검|폴리싱|배터리|교체)[^\n.]{0,25}", " ", text)
        for rx in YEAR_RX:
            m = re.search(rx, text)
            if m and _yy(m.group(1)):
                return _yy(m.group(1))
    return None


def package(title, body, raw=None):
    """풀세트 / 보증서만 / 보증서 없음 / 불명"""
    parts = ""
    if raw:
        try:
            parts = (json.loads(raw) or {}).get("parts") or ""
        except Exception:
            pass
    for s in (parts, (title or "") + "\n" + (body or "")[:700]):
        if not s.strip():
            continue
        if re.search(r"(보증서|개런티|게런티|워런티|카드)\s?(는|은|가|이)?\s?(없|분실|x\b|제외|미포함)|단품|시계만|본품만|노\s?박스\s?노\s?개런티", s, re.I):
            return "보증서 없음"
        full = re.search(r"풀\s?(세트|셋|셑|구성|박스|박|팩)|full\s?set|전체\s?구성|구성품\s?(모두|전부|일체)", s, re.I)
        nobox = re.search(r"박스\s?(는|은|가)?\s?(없|제외|분실|x\b)|노\s?박스|박스\s?제외", s, re.I)
        if full and not nobox:
            return "풀세트"
        if re.search(r"보증서|개런티|게런티|워런티|스탬핑|스템핑|보증\s?카드", s, re.I):
            return "보증서만" if nobox else ("풀세트" if re.search(r"박스|케이스", s) else "보증서만")
    return "불명"
