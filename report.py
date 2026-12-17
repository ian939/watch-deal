"""최근 N일 매물 현황표를 만든다.  py report.py [--days 30] [--min 1500000] [--out 경로.md]"""
import argparse
import statistics as st
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from watchdeal import db
from watchdeal.queries import BUNJANG_QUERIES
from watchdeal.models import JUNK, classify, material, package, size

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("--days", type=int, default=30)
ap.add_argument("--min", type=int, default=1_500_000, help="이 금액 미만은 줄·부품·저가 모델로 보고 뺀다")
ap.add_argument("--max", type=int, default=30_000_000)
ap.add_argument("--out", default="data/report.md")
ap.add_argument("--rows", type=int, default=3, help="이 건수 미만인 줄은 표에서 뺀다")
a = ap.parse_args()

MONTH_QUERIES = {q for qs in BUNJANG_QUERIES.values() for q in qs}
since = (datetime.now(timezone.utc) - timedelta(days=a.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
con = db.connect()
rows = con.execute("SELECT * FROM listings WHERE price BETWEEN ? AND ?", (a.min, a.max)).fetchall()
g = defaultdict(list)
skipped = defaultdict(int)
for r in rows:
    if JUNK.search(r["title"] or ""):
        skipped["본품 아님(제목 키워드)"] += 1
        continue
    brand, model = classify(r["title"], r["body"])
    if not brand:
        skipped["대상 브랜드 아님"] += 1
        continue
    when = r["created_at"]
    if not when and r["source"] == "bunjang" and r["query"] in MONTH_QUERIES:
        when = r["updated_at"]      # '최근 한 달 등록' 필터로 걸린 매물 — 상세를 아직 안 읽어 등록일만 모름
    if not when or when < since:
        skipped[f"{a.days}일보다 오래됨"] += 1
        continue
    g[(brand, model, material(r['title'], r['body']))].append(r)


def man(v):
    return f"{v / 10000:,.0f}"


def q(vals, p):
    vals = sorted(vals)
    return vals[min(len(vals) - 1, int(len(vals) * p))]


out = [f"# 최근 {a.days}일 매물 현황", "",
       f"- 만든 시각: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
       f"- 가격 {man(a.min)}만~{man(a.max)}만원 매물만. 금액 단위는 만원, **호가** 기준 (실제 거래가는 이보다 낮음)",
       "- 등록일: 당근·카페는 최초 등록일, 번개장터는 본문을 읽은 매물은 최초 등록일·아니면 끌올 시각",
       "- 카페(시계거래소)는 본문을 읽어 가격을 확인한 글만 들어간다",
       "- 모델·소재 구분은 제목(없으면 본문 앞부분) 키워드로 한 분류라 틀린 것이 섞여 있다. 소재를 안 적은 글은 스틸로 들어간다",
       f"- {a.rows}건 미만인 줄은 표에서 뺐다 (CSV 에는 전부 있음)", ""]
src_n = defaultdict(int)
for rs in g.values():
    for r in rs:
        src_n[r["source"]] += 1
out.append("소스별 건수: " + ", ".join(f"{k} {v}" for k, v in src_n.items()))
out.append("제외: " + ", ".join(f"{k} {v}" for k, v in skipped.items()))
out.append("")
brands = sorted({k[0] for k in g}, key=lambda b: -sum(len(v) for k, v in g.items() if k[0] == b))
for b in brands:
    out += [f"## {b}", "", "| 모델 | 소재 | 등록 | 판매중 | 예약 | 거래완료 | 호가 하위25% | 호가 중앙 | 호가 상위25% | 거래완료 중앙 | 풀세트·보증서 비율 |",
            "|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
    tot = defaultdict(int)
    for k, v in g.items():
        if k[0] == b:
            tot[k[1]] += len(v)
    for (bb, m, mat), rs in sorted(((k, v) for k, v in g.items() if k[0] == b), key=lambda kv: (-tot[kv[0][1]], kv[0][1], -len(kv[1]))):
        if len(rs) < a.rows:
            continue
        sell = [r["price"] for r in rs if r["status"] != "sold"]
        sold = [r["price"] for r in rs if r["status"] == "sold"]
        pk = sum(package(r["title"], r["body"]) in ("풀세트", "보증서 있음") for r in rs if r["body"])
        nb = sum(1 for r in rs if r["body"])
        out.append(f"| {m} | {mat} | {len(rs)} | {sum(r['status'] == 'selling' for r in rs)} | {sum(r['status'] == 'reserved' for r in rs)} | {len(sold)} | "
                   + (f"{man(q(sell, .25))} | {man(st.median(sell))} | {man(q(sell, .75))}" if sell else "- | - | -")
                   + f" | {man(st.median(sold)) if sold else '-'} | {f'{pk / nb:.0%}' if nb else '-'} |")
    out.append("")

# ---- 가격 수준: 거래완료 매물 (등록일 기준 최근 12개월) ----
import csv
from watchdeal.models import year
y1 = (datetime.now(timezone.utc) - timedelta(days=365)).strftime("%Y-%m-%d")
m3 = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%d")
sold = defaultdict(list)
allrows = []


def _ref(r):
    if r["source"] != "cafe" or not r["raw"]:
        return ""
    import json
    return (json.loads(r["raw"]) or {}).get("model_no") or ""


for r in rows:
    if JUNK.search(r["title"] or ""):
        continue
    brand, model = classify(r["title"], r["body"])
    if not brand:
        continue
    when = r["created_at"] or (r["updated_at"] if r["source"] == "bunjang" and r["query"] in MONTH_QUERIES else None)
    mat = material(r["title"], r["body"])
    allrows.append([brand, model, mat, size(r["title"], r["body"]), r["status"], r["price"] // 10000, (when or "")[:10], package(r["title"], r["body"]),
                    year(r["title"], r["body"]) or "", r["region"] or "", r["source"], _ref(r), r["title"], r["url"]])
    if r["status"] == "sold" and when and when[:10] >= y1:
        sold[(brand, model, mat)].append((when[:10], r["price"]))
out += ["# 가격 수준 — 거래완료 매물 (최근 12개월 등록분)", "",
        "- 거래완료로 표시된 매물의 **마지막 호가**. 실제로는 여기서 조금 더 깎였을 수 있다",
        "- 대부분 당근 자료 (번개장터는 최근 한 달분만). 날짜는 판 날이 아니라 등록한 날", "",
        "| 브랜드 | 모델 | 소재 | 12개월 건수 | 12개월 중앙 | 하위25% | 상위25% | 최근 3개월 건수 | 최근 3개월 중앙 |", "|---|---|---|--:|--:|--:|--:|--:|--:|"]
for (b, m, mat), v in sorted(sold.items(), key=lambda kv: (kv[0][0], kv[0][1], -len(kv[1]))):
    if len(v) < 3:
        continue
    p = [x[1] for x in v]
    p3 = [x[1] for x in v if x[0] >= m3]
    out.append(f"| {b} | {m} | {mat} | {len(p)} | {man(st.median(p))} | {man(q(p, .25))} | {man(q(p, .75))} | {len(p3)} | {man(st.median(p3)) if p3 else '-'} |")
out.append("")
csv_path = a.out.rsplit(".", 1)[0] + ".csv"
with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["브랜드", "모델", "소재", "크기", "상태", "가격(만원)", "등록일", "구성", "연식", "지역", "소스", "모델번호(카페)", "제목", "주소"])
    w.writerows(sorted(allrows, key=lambda x: (x[0], x[1], x[2], str(x[3]), x[6]), reverse=True))
open(a.out, "w", encoding="utf-8").write("\n".join(out))
print("\n".join(out))
