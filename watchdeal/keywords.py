"""내가 등록한 키워드. keywords.txt 한 줄에 하나 (# 은 메모). 예: 까르띠에 산토스"""
import re

from .queries import QUERIES

ALIAS = {"iwc": "IWC", "아이더블유씨": "IWC", "cartier": "까르띠에", "omega": "오메가", "tudor": "튜더",
         "panerai": "파네라이", "hublot": "위블로", "zenith": "제니스"}


def load(path):
    out = []
    for line in open(path, encoding="utf-8-sig"):
        line = line.split("#", 1)[0].strip()
        if line and line not in out:
            out.append(line)
    return out


def brand_of(kw):
    """키워드 첫 낱말이 브랜드면 그 브랜드. 아니면 빈 값."""
    first = kw.split()[0]
    return first if first in QUERIES else ALIAS.get(first.lower(), "")


def _norm(s):
    return re.sub(r"\s+", "", (s or "").lower())


def hit(kws, brand, model, ref, title):
    """이 매물이 걸리는 첫 키워드. 낱말이 전부 들어 있어야 한다 (브랜드 낱말은 분류된 브랜드와 비교)."""
    text = _norm(f"{model} {ref} {title}")
    for kw in kws:
        b, words = brand_of(kw), kw.split()
        if b:
            if b != brand:
                continue
            words = words[1:]
        if all(_norm(w) in text for w in words):
            return kw
    return ""
