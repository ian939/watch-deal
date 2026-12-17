"""저평가 매물 후보 뽑기 + 연락 초안.  py deals.py [--out 경로.md] [--html 경로.html ...]
아무에게도 연락하지 않는다. 파일만 만든다 (md, 보기용 html, 알림용 data/deals.json)."""
import json
import math
import os
import re
import sys

sys.argv, _argv = [sys.argv[0]], sys.argv           # price_table 이 자기 인자를 읽으므로 잠시 비운다
import price_table as pt                              # noqa: E402  (시세 모델과 매물 목록을 그대로 쓴다)
sys.argv = _argv
import argparse                                       # noqa: E402
from datetime import datetime, timedelta, timezone    # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="data/deals.md")
ap.add_argument("--html", nargs="*", default=["docs/index.html"])       # docs/ 는 GitHub Pages 가 그대로 내보내는 폴더
ap.add_argument("--days", type=int, default=30)
ap.add_argument("--min-profit", type=int, default=500_000)
ap.add_argument("--budget", default="5000000-15000000")
a = ap.parse_args()
LO, HI = (int(x) for x in a.budget.split("-"))
NEGO = 0.05            # 내가 되팔 때 호가에서 깎아 줄 폭 (가정)
OVERHAUL = 400_000     # 오버홀 30~50만원의 가운데
ETC = 50_000           # 이동·소모품
WATCH_ROOM = 0.15      # 목표 매입가보다 이만큼까지 비싼 매물은 '관찰'로 남긴다
ASK_ROOM = 0.07        # 판매자에게 기대할 수 있는 네고 폭 (가정)
since = (datetime.now(timezone.utc) - timedelta(days=a.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
CAL = json.load(open("data/calib.json", encoding="utf-8")) if os.path.exists("data/calib.json") else None   # py calib.py 가 만든다
fine_n = {}
for it in pt.items:
    fine_n[it["fine"]] = fine_n.get(it["fine"], 0) + 1


def in_area(r):
    """서울 + 수도권 지하철권 (위·경도 상자로 대충). 좌표가 없으면 글에서 지역 말을 찾는다."""
    if r["lat"] and r["lon"]:
        return "가능" if 37.0 <= r["lat"] <= 37.95 and 126.55 <= r["lon"] <= 127.45 else "지역 밖"
    s = (r["region"] or "") + " " + (r["title"] or "") + " " + (r["body"] or "")
    if re.search(r"서울|경기|인천|강남|강북|송파|마포|분당|판교|일산|수원|용인|성남|부천|안양|김포|하남|고양|의정부|구리|남양주|광명|과천|동탄|화성|평택", s):
        return "가능"
    if re.search(r"부산|대구|광주|대전|울산|창원|제주|전주|청주|천안|포항|진주|강릉|원주|춘천|여수|순천|목포|구미|경주", s):
        return "지역 밖"
    return "불명"


def realized(it):
    """호가 → 실제로 팔리는 값의 비율과 근거. 보정 파일이 없으면 예전처럼 호가에서 NEGO 만큼만 깎는다."""
    if not CAL:
        return 1 - NEGO, "호가 기준"
    g = CAL["group"].get("|".join(it["coarse"]))
    if g and g.get("anchor") and not (g["exclude"] and re.search(g["exclude"], (it["r"]["title"] or "") + " " + (it["ref"] or ""), re.I)):
        c, age = pt.coef[it["brand"]], lambda y: min(pt.MAX_AGE, max(0, pt.NOW - y))
        v = g["anchor"] * math.exp(c["age"] * (age(it["year"]) - age(g["year"])) if it["year"] and g["year"] else 0)   # 최근 연식일수록 조금씩 더 붙는다
        v *= math.exp({"풀세트": 0, "보증서만": c["보증서만"], "보증서 없음": c["보증서 없음"], "불명": c["구성 불명"]}[it["pkg"]])
        return v / pt.predict(it, it["year"], it["pkg"]), f"직접 지정한 기준가 ({g['year']}년 {g['anchor'] / 10000:,.0f}만)"
    if g:
        return g["ratio"], "직접 지정한 기준가" if g["src"] == "직접 지정" else f"실거래 기록 {g['n']}건"
    b = CAL["brand"].get(it["brand"])
    if b:
        return b["ratio"], f"{it['brand']} 다른 모델 실거래 {b['n']}건"
    return CAL["glob"], "전체 실거래 평균"


def flags(it, exp):
    r, f = it["r"], []
    s = (r["title"] or "") + "\n" + (r["body"] or "")
    if it["price"] < exp * 0.6:
        f.append("같은 조건 호가의 60% 미만 — 너무 쌈")
    if re.search(r"선입금|선결제|입금\s?먼저|택배\s?만|택배거래만|직거래\s?(불가|안)|카톡\s?아이디|오픈\s?채팅|텔레그램", s):
        f.append("선입금·택배만·외부 메신저 문구")
    if re.search(r"해외\s?(구매|직구|스탬핑)|병행|일본\s?(구매|스탬핑)|홍콩", s):
        f.append("해외·병행 스탬핑")
    if re.search(r"가품|이미테이션|레플|정품\s?여부\s?모름|감정\s?안", s):
        f.append("정품 관련 문구 확인")
    if re.search(r"수리\s?필요|고장|작동\s?안|멈춤|오차\s?큼|부품용|유리\s?(깨|파손)|습기", s):
        f.append("고장·수리 필요")
    if r["source"] == "bunjang" and r["seller_reviews"] is not None and r["seller_reviews"] < 3:
        f.append(f"판매자 후기 {r['seller_reviews']}건")
    if not it["ref"]:
        f.append("레퍼런스 번호 없음 — 모델 확인 필요")
    if it["pkg"] == "불명":
        f.append("구성 안 적음")
    if not it["year"]:
        f.append("연식 안 적음")
    if fine_n.get(it["fine"], 0) < 5:
        f.append(f"시세 표본 {fine_n.get(it['fine'], 0)}건뿐")
    return f


def draft(it, offer):
    ask = []
    if it["pkg"] == "불명":
        ask.append("보증서와 박스 등 구성품이 어떻게 되는지")
    if not it["year"]:
        ask.append("보증서 스탬핑 연월이 언제인지")
    if not re.search(r"오버홀|점검", (it["r"]["body"] or "")):
        ask.append("오버홀이나 수리 이력이 있는지")
    ask.append("폴리싱 여부와 눈에 띄는 흠집이 있는지")
    msg = "안녕하세요, 올려 주신 시계 보고 연락드립니다. 아직 판매 중이신가요?\n"
    msg += "몇 가지만 여쭙겠습니다.\n" + "\n".join(f"- {q}" for q in ask) + "\n"
    msg += "서울이나 지하철로 갈 수 있는 곳이면 직거래로 바로 뵐 수 있습니다."
    if offer and offer < it["price"]:
        msg += f"\n상태가 말씀대로라면 {offer // 10000:,}만원에 바로 거래하고 싶은데 가능하실까요?"
    return msg


cands = []
for it in pt.items:
    r = it["r"]
    when = r["created_at"] or r["updated_at"] or ""
    if it["sold"] or r["status"] != "selling" or when < since or not (LO <= it["price"] <= HI):
        continue
    exp = pt.predict(it, it["year"], it["pkg"])       # 이 조건의 시계가 세 채널 평균으로 올라오는 호가
    if not exp:
        continue
    ratio, basis = realized(it)
    resale = exp * ratio
    body = (r["body"] or "") + (r["title"] or "")
    age = (pt.NOW - it["year"]) if it["year"] else None
    no_oh = not re.search(r"오버홀\s?(완료|했|함|받|이력)|점검\s?완료", body)
    need_oh = no_oh and age is not None and age >= 10          # 10년 넘은 것만 오버홀 비용을 뺀다. 6~9년은 확인 표시만
    cost = ETC + (OVERHAUL if need_oh else 0)
    profit = resale - it["price"] - cost
    offer = int((resale - cost - a.min_profit) // 50000 * 50000)       # 이 값에 사면 순차익 50만원
    if profit >= a.min_profit:
        kind = "바로 후보"
    elif offer >= it["price"] * (1 - ASK_ROOM):
        kind = "네고 후보"
    elif offer >= it["price"] * (1 - WATCH_ROOM):
        kind = "관찰"               # 아직 비싸다. 가격을 내리면 후보가 된다
    else:
        continue
    n, key = fine_n.get(it["fine"], 0), it["fine"][3]
    if key and not key.startswith("크기 ") and n >= 5:
        grade = "높음"          # 같은 레퍼런스 5건 이상과 비교
    elif key and n >= (3 if not key.startswith("크기 ") else 8) and it["year"] and it["pkg"] != "불명":
        grade = "중간"          # 같은 레퍼런스 3~4건, 또는 같은 크기 8건 이상 + 연식·구성 확인됨
    else:
        grade = "낮음"
    area = in_area(r)
    if area == "지역 밖":
        continue
    fl = flags(it, exp)
    if no_oh and age is not None and 6 <= age < 10:
        fl.append("6년 이상 — 오버홀 이력 확인")
    cands.append(dict(it=it, exp=exp, ask=exp, basis=basis, ratio=ratio, resale=resale, cost=cost, need_oh=need_oh, profit=profit, offer=offer, kind=kind, grade=grade, n=n,
                      area=area, flags=fl, when=when[:10]))

cands.sort(key=lambda c: (("바로 후보", "네고 후보", "관찰").index(c["kind"]), "높중낮".index(c["grade"][0]), len([f for f in c["flags"] if "너무 쌈" in f or "선입금" in f or "고장" in f]), -c["profit"]))
man = pt.man
out = ["# 저평가 매물 후보", "",
       f"- 만든 시각: {datetime.now().strftime('%Y-%m-%d %H:%M')} · 최근 {a.days}일 등록 · 판매중 · 호가 {man(LO)}~{man(HI)}만원 · 서울·수도권(또는 지역 불명)",
       "- **아무에게도 연락하지 않았다.** 아래 초안은 보고 고쳐서 직접 보내는 용도다",
       "- 계산: 예상 재판매가 = 같은 조건(레퍼런스·소재·연식·구성) 매물의 예상 호가 × 실제 판매 비율"
       + (f" (과거 실제 판매가와 직접 지정한 기준가로 모델별로 구함, 전체 평균 {CAL['glob']:.0%})" if CAL else f" {1 - NEGO:.0%}"),
       f"  순차익 = 예상 재판매가 − 호가 − 비용(기타 {man(ETC)}만 + 오버홀 {man(OVERHAUL)}만: 10년 넘었고 오버홀 언급이 없을 때)",
       f"- 바로 후보 = 호가 그대로 사도 순차익 {man(a.min_profit)}만원 이상. 네고 후보 = 호가에서 {ASK_ROOM:.0%} 안쪽으로 깎으면 되는 것. 관찰 = {WATCH_ROOM:.0%} 안쪽 (아직 비쌈)",
       "- **주의: 싸게 나온 이유(상태·가품·오분류)가 따로 있는 경우가 많다.** 확인 표시를 먼저 볼 것. 여성용·쿼츠는 뺐다",
       "- 시세 신뢰도: 높음 = 같은 레퍼런스 5건 이상과 비교 / 중간 = 같은 레퍼런스 3~4건 또는 같은 크기 8건 이상(연식·구성 확인됨) / 낮음 = 그 외. **낮음은 모델이 섞인 묶음과 비교한 것이라 대부분 착시다**",
       ""] + [f"{k}: " + ", ".join(f"신뢰도 {g} {sum(c['kind'] == k and c['grade'] == g for c in cands)}건" for g in ("높음", "중간", "낮음")) for k in ("바로 후보", "네고 후보", "관찰")] + [""]
for kind in ("바로 후보", "네고 후보", "관찰"):
    sel = [c for c in cands if c["kind"] == kind]
    out += [f"## {kind} ({len(sel)}건)", "",
            "| # | 신뢰도 | 비교 건수 | 모델 | 소재 | 레퍼런스 | 연식 | 구성 | 호가 | 같은 조건 호가 | 예상 재판매가 | 근거 | 비용 | 순차익 | 제안가 | 채널 | 지역 | 등록일 |", "|--:|---|--:|---|---|---|--:|---|--:|--:|--:|---|--:|--:|--:|---|---|---|"]
    for i, c in enumerate(sel, 1):
        it = c["it"]
        out.append(f"| {i} | {c['grade']} | {c['n']} | {it['brand']} {it['model']} | {it['mat']} | {it['ref'] or '-'} | {it['year'] or '-'} | {it['pkg']} | {man(it['price'])} | "
                   f"{man(c['ask'])} | {man(c['resale'])} | {c['basis']} | {man(c['cost'])} | **{man(c['profit'])}** | {man(c['offer'])} | {it['src']} | {it['r']['region'] or c['area']} | {c['when']} |")
    out.append("")
    detail = [(i, c) for i, c in enumerate(sel, 1) if c["grade"] != "낮음" and kind != "관찰"]
    for i, c in detail:
        it = c["it"]
        out += [f"### {kind} {i}. {it['r']['title']}", "", f"- 주소: {it['r']['url']}",
                f"- 시세 신뢰도 {c['grade']} (비교 {c['n']}건) · {it['brand']} {it['model']} {it['mat']} {it['ref']} · 연식 {it['year'] or '모름'} · {it['pkg']}",
                f"- 호가 {man(it['price'])}만 → 예상 재판매가 {man(c['resale'])}만, 순차익 {man(c['profit'])}만 (오버홀 {'포함' if c['need_oh'] else '제외'})",
                "- 확인: " + (" / ".join(c["flags"]) if c["flags"] else "특이 신호 없음"), "", "```", draft(it, c["offer"] if kind == "네고 후보" else None), "```", ""]
    out += [f"(초안은 신뢰도 높음·중간 {len(detail)}건만 붙였다. 낮음은 표만 참고)", ""]
open(a.out, "w", encoding="utf-8").write("\n".join(out))

# 보기용 화면과 알림용 자료. 판매자 이름·연락처는 넣지 않는다 (공개 글 주소와 제목만)
recs = []
for c in cands:
    it, r = c["it"], c["it"]["r"]
    recs.append(dict(id=f"{r['source']}-{r['source_id']}", kind=c["kind"], grade=c["grade"], n=c["n"], brand=it["brand"], model=it["model"],
                     mat=it["mat"], ref=it["ref"] or "", year=it["year"], pkg=it["pkg"], price=it["price"], ask=round(c["ask"]), basis=c["basis"], resale=round(c["resale"]),
                     cost=c["cost"], need_oh=c["need_oh"], profit=round(c["profit"]), offer=c["offer"], src=it["src"],
                     region=r["region"] or ("수도권" if c["area"] == "가능" else "지역 모름"), when=c["when"], title=r["title"] or "",
                     url=r["url"], image=r["image"] or "", flags=c["flags"], draft=draft(it, c["offer"] if c["kind"] == "네고 후보" else None)))
meta = dict(made=datetime.now().strftime("%Y-%m-%d %H:%M"), min_profit=a.min_profit,
            cond=f"최근 {a.days}일 등록 · 판매중 · 호가 {man(LO)}~{man(HI)}만원 · 서울·수도권",
            how=[x.lstrip("- ").replace("**", "") for x in out[4:9]])
blob = json.dumps(dict(meta=meta, items=recs), ensure_ascii=False)
open("data/deals.json", "w", encoding="utf-8").write(blob)
page = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "watchdeal", "page.html"), encoding="utf-8").read()
mark = '/*DATA*/{"meta":{},"items":[]}'
assert mark in page
page = page.replace(mark, blob.replace("</", "<\\/"))
for path in a.html:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    open(path, "w", encoding="utf-8").write(page)
    print("화면:", path)
print("\n".join(out[:10]))
for line in out:
    if line.startswith(("바로 후보:", "네고 후보:", "관찰:")) or "| 높음 |" in line or "| 중간 |" in line:
        print(line[:200])
