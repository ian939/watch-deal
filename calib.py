"""예상 재판매가 보정.  py calib.py
지금 올라온 호가는 실제로 팔리는 값보다 높다. 내 과거 판매가(data/trades.csv)와 직접 정한 기준가(data/anchors.csv)로
'호가 대비 실제 판매가 비율'을 모델별로 구해 data/calib.json 에 적는다. deals.py 가 이 파일을 읽는다.
두 입력 파일과 결과는 data/ 안에만 둔다 (저장소에 올리지 않음).

anchors.csv 열: 브랜드,모델,소재,연식,판매가(만원),조건,제외,메모
  기준가는 그 모델·소재 매물에 그대로 쓴다 (연식·구성만 조정). '제외'(정규식)에 걸리는 변형(XL·크로노·다이아 등)은
  기준가 대신 '호가 × 비율'을 쓰고, 그 비율은 '조건'(정규식)에 맞는 매물의 호가와 기준가를 견줘 구한다."""
import csv
import json
import math
import os
import re
import statistics as st
import sys

sys.argv, _argv = [sys.argv[0]], sys.argv
import price_table as pt                      # noqa: E402
sys.argv = _argv
from watchdeal.models import classify, material   # noqa: E402

K = 1.5            # 표본이 적은 모델을 브랜드 평균 쪽으로 당기는 세기 (거래 1.5건어치)


def trade_year(text):
    m = re.search(r"(?<!\d)(20[0-2]\d)(?!\d)", text) or re.search(r"(?<![\d.])([01]\d|2[0-6])\s?(?:년|\.\s?\d{1,2}(?!\d))", text)
    if not m:
        return None
    y = int(m.group(1))
    return y if y > 100 else 2000 + y


def group_ask(coarse, year, match=None):
    """그 모델·소재가 지금 올라오는 호가(풀세트, 그 연식 기준)의 중앙값."""
    v = [pt.predict(it, year, "풀세트") for it in pt.items if it["coarse"] == coarse and not it["sold"]
         and (not match or re.search(match, (it["r"]["title"] or "") + " " + (it["ref"] or ""), re.I))]
    v = [x for x in v if x]
    return st.median(v) if len(v) >= 2 else None


def main():
    rows, skipped = [], []
    for r in csv.DictReader(open("data/trades.csv", encoding="utf-8-sig")):
        if not r["판매"] or float(r["판매"]) < 150:
            continue
        text = f"{r['브랜드']} {r['모델']}"
        brand, model = classify(text, "")
        if not brand or model == "(모델 미분류)":
            skipped.append(text)
            continue
        coarse, year = (brand, model, material(text, "")), trade_year(r["모델"])
        ask = group_ask(coarse, year)
        if not ask:                           # 소재를 안 적은 거래(예: NTTD=티타늄) → 그 모델에서 매물이 가장 많은 소재로 본다
            cnt = {}
            for it in pt.items:
                if it["coarse"][:2] == coarse[:2]:
                    cnt[it["coarse"]] = cnt.get(it["coarse"], 0) + 1
            if cnt:
                coarse = max(cnt, key=cnt.get)
                ask = group_ask(coarse, year)
        if not ask:
            skipped.append(text + " (지금 비교할 매물 없음)")
            continue
        if not 0.5 <= float(r["판매"]) * 10000 / ask <= 1.1:      # 한정판·다른 세대 등 서로 다른 시계를 견준 것으로 본다
            skipped.append(text + f" (호가의 {float(r['판매']) * 10000 / ask:.0%} — 다른 시계로 보고 뺌)")
            continue
        rows.append(dict(coarse=coarse, year=year, sold=float(r["판매"]), ask=ask / 10000, ratio=float(r["판매"]) * 10000 / ask,
                         recent=r["시트"][:2] >= "24", text=text))
    use = [r for r in rows if r["recent"]]
    lg = lambda rs: [math.log(r["ratio"]) for r in rs]
    g = st.median(lg(use))
    brand = {}
    for b in sorted({r["coarse"][0] for r in rows}):
        rs = [r for r in use if r["coarse"][0] == b] or [r for r in rows if r["coarse"][0] == b]
        brand[b] = ((sum(lg(rs)) + K * g) / (len(rs) + K), len(rs))
    group = {}
    for c in sorted({r["coarse"] for r in rows}):
        rs = [r for r in use if r["coarse"] == c] or [r for r in rows if r["coarse"] == c]     # 2024년 이후 거래 우선, 없으면 2023년
        group["|".join(c)] = dict(ratio=math.exp((sum(lg(rs)) + K * brand[c[0]][0]) / (len(rs) + K)), n=len(rs), src="내 거래")
    if os.path.exists("data/anchors.csv"):
        for r in csv.DictReader(open("data/anchors.csv", encoding="utf-8-sig")):
            c = (r["브랜드"], r["모델"], r["소재"])
            ask = group_ask(c, int(r["연식"]) if r["연식"] else None, r.get("조건") or None)
            if not ask:
                print("기준가를 못 씀 (지금 매물 3건 미만):", c)
                continue
            group["|".join(c)] = dict(ratio=float(r["판매가"]) * 10000 / ask, n=0, src="직접 지정", anchor=float(r["판매가"]) * 10000,
                                        year=int(r["연식"]) if r["연식"] else None, exclude=r.get("제외") or "")
    out = dict(glob=math.exp(g), brand={b: dict(ratio=math.exp(v), n=n) for b, (v, n) in brand.items()}, group=group)
    json.dump(out, open("data/calib.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"쓴 거래 {len(rows)}건 (2024년 이후 {len(use)}건), 못 쓴 거래 {len(skipped)}건")
    print(f"전체: 실제 판매가 = 호가의 {out['glob']:.0%}")
    print("브랜드: " + ", ".join(f"{b} {v['ratio']:.0%}({v['n']}건)" for b, v in out["brand"].items()))
    print("\n모델 | 소재 | 근거 | 호가 대비 | 2020년 풀세트: 지금 호가 → 예상 판매가")
    for k, v in sorted(group.items(), key=lambda x: (x[0].split("|")[0], -x[1]["n"])):
        c = tuple(k.split("|"))
        ask = group_ask(c, 2020)
        print(f"{c[0]} {c[1]} | {c[2]} | {v['src']} {v['n'] or ''} | {v['ratio']:.0%} | " + (f"{ask / 10000:,.0f} → {ask * v['ratio'] / 10000:,.0f}" if ask else "-"))
    if "-v" in sys.argv:
        print("\n못 쓴 거래:", *skipped, sep="\n  ")


if __name__ == "__main__":
    main()
