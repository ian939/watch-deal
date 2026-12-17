"""레퍼런스별 시세표.  py price_table.py [--days 90] [--out 경로.md]
호가(로그)를 '모델·소재·레퍼런스 고정값 + 연식 + 구성 + 거래완료 + 채널'로 브랜드별 회귀해,
구성·연식이 다른 매물을 같은 조건(풀세트·그 레퍼런스의 중앙 연식)으로 환산한 기준 시세를 낸다."""
import argparse
import csv
import math
import os
import re
import statistics as st
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import numpy as np

from watchdeal import db
from watchdeal.models import JUNK, classify, excluded, material, size
from watchdeal.queries import BUNJANG_QUERIES
from watchdeal.refs import package, reference, stamp_year

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("--days", type=int, default=90)
ap.add_argument("--min", type=int, default=1_500_000)
ap.add_argument("--max", type=int, default=30_000_000)
ap.add_argument("--out", default="data/price_table.md")
a = ap.parse_args()
NOW = 2026
MAX_AGE = 15
since = (datetime.now(timezone.utc) - timedelta(days=a.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
MONTH_Q = {q for qs in BUNJANG_QUERIES.values() for q in qs}

con = db.connect()
items, seen, dropped = [], set(), {}
KEEP_ALL = os.environ.get("WD_KEEP_ALL") == "1"      # 여성용·쿼츠도 넣어서 볼 때
for r in con.execute("SELECT * FROM listings WHERE price BETWEEN ? AND ? AND status!='wanted'", (a.min, a.max)):
    if JUNK.search(r["title"] or ""):
        continue
    brand, model = classify(r["title"], r["body"])
    if not brand or model == "(모델 미분류)":
        continue
    when = r["created_at"] or (r["updated_at"] if r["source"] == "bunjang" and r["query"] in MONTH_Q else None)
    if not when or when < since:
        continue
    why = excluded(brand, model, r["title"], r["body"], size(r["title"], r["body"]))
    if why and not KEEP_ALL:
        dropped[why] = dropped.get(why, 0) + 1
        continue
    key = (brand, re.sub(r"\W", "", (r["title"] or "").lower())[:22], r["price"])   # 같은 글을 여러 번·여러 곳에 올린 것
    if key in seen:
        continue
    seen.add(key)
    items.append(dict(r=r, brand=brand, model=model, mat=material(r["title"], r["body"]), size=size(r["title"], r["body"]),
                      ref=reference(brand, r["title"], r["body"], r["raw"]), year=stamp_year(r["title"], r["body"], r["raw"]),
                      pkg=package(r["title"], r["body"], r["raw"]), price=r["price"], sold=r["status"] == "sold", src=r["source"]))

refn = defaultdict(int)
for it in items:
    if it["ref"]:
        refn[(it["brand"], it["ref"])] += 1
for it in items:
    it["coarse"] = (it["brand"], it["model"], it["mat"])
    # 비교 묶음: 같은 레퍼런스(3건 이상) → 없으면 같은 크기 → 그것도 없으면 모델·소재 전체
    it["fine"] = it["coarse"] + ((it["ref"],) if it["ref"] and refn[(it["brand"], it["ref"])] >= 3
                                 else ("크기 " + it["size"],) if it["size"] else ("",))

# ---- 브랜드별 회귀 ----
COV = ["age", "age_unknown", "보증서만", "보증서 없음", "구성 불명", "거래완료", "카페", "번개장터"]


def covs(it):
    age = min(MAX_AGE, max(0, NOW - it["year"])) if it["year"] else 0
    return [age, 0 if it["year"] else 1, it["pkg"] == "보증서만", it["pkg"] == "보증서 없음", it["pkg"] == "불명",
            it["sold"], it["src"] == "cafe", it["src"] == "bunjang"]


def fit(its):
    keep = list(range(len(its)))
    for _ in range(2):                      # 한 번 맞춘 뒤 크게 벗어난 글(오분류·세트·다이아 커스텀 등)을 빼고 다시
        sub = [its[i] for i in keep]
        keys = sorted({it["fine"] for it in sub})
        kidx = {k: i for i, k in enumerate(keys)}
        X = np.zeros((len(sub), len(keys) + len(COV)))
        y = np.array([math.log(it["price"]) for it in sub])
        C = np.array([covs(it) for it in sub], dtype=float)
        for i, it in enumerate(sub):
            X[i, kidx[it["fine"]]] = 1
        X[:, len(keys):] = C
        beta = np.linalg.lstsq(X.T @ X + 1e-6 * np.eye(X.shape[1]), X.T @ y, rcond=None)[0]
        res = y - X @ beta
        keep = [keep[i] for i in range(len(sub)) if abs(res[i]) < 0.45]
    return dict(zip(COV, beta[len(keys):])), sub, C


# 구성·거래완료·채널 효과는 전 브랜드를 합쳐 한 번에 추정한다 (브랜드 하나로는 '보증서 없음' 표본이 너무 적어 값이 튄다).
# 연식 효과만 브랜드별로 따로 보되, 연식을 아는 표본이 적은 브랜드는 전체 값 쪽으로 당긴다.
G, gsub, gC = fit(items)
coef, fe, resid_sd = {}, {}, {}
for brand in sorted({it["brand"] for it in items}):
    its = [it for it in items if it["brand"] == brand]
    own, sub, C = fit(its)
    nyear = sum(1 for it in sub if it["year"])
    w = nyear / (nyear + 150)
    c = dict(G)
    c["age"] = min(0.0, w * own["age"] + (1 - w) * G["age"])
    c["_own_age"], c["_n"], c["_nyear"] = own["age"], len(sub), nyear
    cm = C.mean(axis=0)
    c["_cmean"] = cm
    coef[brand] = c
    # 고정값(묶음별 수준): 조정폭을 뺀 나머지의 평균. 채널은 그 브랜드의 평균 구성으로 맞춘다.
    vec = np.array([c[k] for k in COV])
    adj = np.array([math.log(it["price"]) for it in sub]) - C @ vec + (cm[6] * c["카페"] + cm[7] * c["번개장터"])
    acc = defaultdict(list)
    for it, v in zip(sub, adj):
        acc[it["fine"]].append(v)
    res = []
    for k, vs in acc.items():
        fe[k] = float(np.median(vs))
        res += [v - fe[k] for v in vs]
    resid_sd[brand] = float(np.std(res))


def predict(it, year=None, pkg="풀세트"):
    """채널 평균·판매중 호가 기준 예상가. 고정값이 없는 묶음이면 None."""
    k = it["fine"] if it["fine"] in fe else None
    if k is None:
        return None
    c = coef[it["brand"]]
    v = fe[k]
    if year:
        v += c["age"] * min(MAX_AGE, max(0, NOW - year))
    else:
        v += c["age_unknown"]
    v += {"풀세트": 0, "보증서만": c["보증서만"], "보증서 없음": c["보증서 없음"], "불명": c["구성 불명"]}[pkg]
    return math.exp(v)


def man(v):
    return f"{v / 10000:,.0f}"


def pct(b):
    return f"{(math.exp(b) - 1) * 100:+.0f}%"


def main():
    out = [f"# 레퍼런스별 시세표 (최근 {a.days}일 등록 매물)", "",
           f"- 만든 시각: {datetime.now().strftime('%Y-%m-%d %H:%M')} · 매물 {len(items)}건 (당근·번개장터·시계거래소, 같은 글 중복 제거)",
           "- 금액은 만원, 전부 **호가** 기준이다. 실제 거래가는 이보다 낮다",
           "- **기준 시세** = 구성·연식·채널이 제각각인 매물을 회귀로 같은 조건으로 맞춘 값: `풀세트 · 기준 연식 · 판매중 · 세 채널 평균`",
           "- 다른 조건의 값은 아래 '조정폭'을 곱해 구한다. 예) 기준 시세 600, 보증서 없음 -12% → 약 528",
           "- 건수가 적은 줄(3~4건)은 참고만. 소재를 안 적은 글은 스틸로 들어간다", "",
           "## 1. 구성·연식에 따른 조정폭 (브랜드별 추정)", "",
           "| 브랜드 | 표본 | 1년 오래될 때마다 | 보증서만(박스 없음) | 보증서 없음 | 구성 안 적음 | 거래완료 글 | 카페(당근 대비) | 번개장터(당근 대비) | 설명 못 한 편차 |",
           "|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
    out.append(f"| (전 브랜드 공통) | {len(gsub)} | {pct(G['age'])} | {pct(G['보증서만'])} | {pct(G['보증서 없음'])} | {pct(G['구성 불명'])} | "
               f"{pct(G['거래완료'])} | {pct(G['카페'])} | {pct(G['번개장터'])} | |")
    for b, c in sorted(coef.items(), key=lambda kv: -kv[1]["_n"]):
        out.append(f"| {b} | {c['_n']} | {pct(c['age'])} (자체 추정 {pct(c['_own_age'])}, 연식 아는 글 {c['_nyear']}) | 공통 | 공통 | 공통 | 공통 | 공통 | 공통 | ±{resid_sd[b] * 100:.0f}% |")
    out += ["", f"- 연식 효과는 {MAX_AGE}년까지만 직선으로 보고 그 뒤는 같다고 가정했다. 브랜드 전체 평균이라 모델마다 다를 수 있다",
            "- 구성·거래완료·채널 효과는 전 브랜드를 합쳐 추정한 값 하나를 쓴다. 연식 효과만 브랜드별 (표본이 적으면 공통 값 쪽으로 당김)",
            "- '설명 못 한 편차'는 같은 조건인데도 호가가 벌어지는 폭 (상태·다이얼·판매자 성향 등)", ""]


    def table(groups, title, note, minn):
        rows_ = []
        for k, its in groups.items():
            if len(its) < minn or its[0]["fine"] not in fe and not any(i["fine"] in fe for i in its):
                continue
            p = sorted(i["price"] for i in its)
            years = [i["year"] for i in its if i["year"]]
            by = int(st.median(years)) if years else None
            preds = [predict(i, by, "풀세트") for i in its]
            preds = [x for x in preds if x]
            if not preds:
                continue
            base = st.median(preds)
            c = coef[k[0]]
            known = [i for i in its if i["pkg"] != "불명"]
            rows_.append((k, len(its), p, years, by, base, c, sum(i["pkg"] == "풀세트" for i in known) / len(known) if known else None,
                          sum(i["sold"] for i in its)))
        out.extend([f"## {title}", "", note, ""])
        for brand in sorted({r[0][0] for r in rows_}, key=lambda b: -sum(r[1] for r in rows_ if r[0][0] == b)):
            out.extend([f"### {brand}", "",
                        "| 모델 | 소재 | 레퍼런스 | 건수 | 호가 범위 | 호가 중앙 | 연식 범위 | 기준 연식 | **기준 시세** (풀세트) | 보증서만 | 보증서 없음 | 1년당 | 풀세트 비율 | 거래완료 |",
                        "|---|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|"])
            for k, n, p, years, by, base, c, full, nsold in sorted((r for r in rows_ if r[0][0] == brand), key=lambda r: (r[0][1], r[0][2], -r[1])):
                out.append(f"| {k[1]} | {k[2]} | {k[3] or '-'} | {n} | {man(p[0])}~{man(p[-1])} | {man(st.median(p))} | "
                           + (f"{min(years)}~{max(years)}" if years else "-") + f" | {by or '불명'} | **{man(base)}** | "
                           f"{man(base * math.exp(c['보증서만']))} | {man(base * math.exp(c['보증서 없음']))} | "
                           f"{man(base * (math.exp(c['age']) - 1))} | " + (f"{full:.0%}" if full is not None else "-") + f" | {nsold} |")
            out.append("")


    by_ref = defaultdict(list)
    by_model = defaultdict(list)
    for it in items:
        if it["fine"][3] and not it["fine"][3].startswith("크기 "):
            by_ref[it["fine"]].append(it)
        by_model[it["coarse"] + ("",)].append(it)
    table(by_ref, "2. 레퍼런스별 (같은 번호가 3건 이상)", "레퍼런스 번호가 글에 적힌 매물만. 번호는 판매자가 적은 그대로라 오타·끝자리 생략이 섞여 있다.", 3)
    # 모델 단위 표의 기준 시세는 그 모델 묶음 안 매물들의 예상가 중앙값 (번호 있는 것·없는 것 모두)
    table(by_model, "3. 모델·소재별 (번호 없는 글 포함, 5건 이상)", "레퍼런스를 안 적은 글까지 합친 것. 한 줄 안에 크기·다이얼·세대가 섞여 있어 범위가 넓다.", 5)
    open(a.out, "w", encoding="utf-8").write("\n".join(out))

    # ---- 매물별: 조건을 맞춘 예상 호가 대비 얼마나 싼가 ----
    rows = []
    for it in items:
        e = predict(it, it["year"], it["pkg"])
        if not e or it["sold"]:
            continue
        c = coef[it["brand"]]
        e *= math.exp(c["카페"] * ((it["src"] == "cafe") - c["_cmean"][6]) + c["번개장터"] * ((it["src"] == "bunjang") - c["_cmean"][7]))
        r = it["r"]
        rows.append([round((it["price"] / e - 1) * 100), it["brand"], it["model"], it["mat"], it["ref"], it["size"], it["year"] or "",
                     it["pkg"], it["price"] // 10000, round(e / 10000), r["status"], (r["created_at"] or r["updated_at"] or "")[:10],
                     r["region"] or "", it["src"], r["title"], r["url"]])
    with open(a.out.rsplit(".", 1)[0] + "_매물.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["예상 대비(%)", "브랜드", "모델", "소재", "레퍼런스", "크기", "연식", "구성", "호가(만원)", "예상 호가(만원)", "상태",
                    "등록일", "지역", "소스", "제목", "주소"])
        w.writerows(sorted(rows, key=lambda x: x[0]))
    print("\n".join(out[:22]))
    print("...", len(out), "줄,", len(by_ref), "레퍼런스 묶음,", len(rows), "매물")


if __name__ == "__main__":
    main()
