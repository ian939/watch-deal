"""텔레그램 알림.  나에게만 보낸다 — 판매자에게는 아무것도 보내지 않는다.

  py notify.py setup            봇에게 아무 말이나 보낸 뒤 실행 → 내 채팅방 번호를 찾아 .env 에 적는다
  py notify.py test             시험 문자 한 통
  py notify.py deals [--dry]    새로 생긴 후보만 묶어서 한 통 (data/deals.json 기준, 보낸 것은 다시 안 보냄)
                                --keywords keywords.txt 를 붙이면 등록한 키워드에 걸리는 글만

.env (이 폴더, git 에 올리지 않음):
  TELEGRAM_BOT_TOKEN=...        BotFather 가 준 값
  TELEGRAM_CHAT_ID=...          setup 이 채워 준다
  PAGE_URL=https://...          후보 화면 주소 (있으면 알림에 링크가 붙는다)
"""
import argparse
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = os.path.join(HERE, ".env")
SRC = {"cafe": "시계거래소", "daangn": "당근", "bunjang": "번개장터", "joongna": "중고나라"}


def read_env():
    env = {}
    if os.path.exists(ENV):
        for line in open(ENV, encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                env[k.strip()] = v.strip()
    return env


def write_env(key, value):
    lines = open(ENV, encoding="utf-8").read().splitlines() if os.path.exists(ENV) else []
    lines = [x for x in lines if not x.startswith(key + "=")] + [f"{key}={value}"]
    open(ENV, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def api(token, method, **params):
    data = urllib.parse.urlencode(params).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/{method}", data=data, timeout=20) as res:
            return json.load(res)["result"]
    except urllib.error.HTTPError as e:                       # 토큰이 주소에 들어 있으므로 주소는 찍지 않는다
        sys.exit(f"텔레그램 오류 {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")


def send(env, text):
    for i in range(0, len(text), 3800):                       # 한 통 4096자 제한
        api(env["TELEGRAM_BOT_TOKEN"], "sendMessage", chat_id=env["TELEGRAM_CHAT_ID"], text=text[i:i + 3800],
            parse_mode="HTML", disable_web_page_preview="true")


def need(env, *keys):
    miss = [k for k in keys if not env.get(k)]
    if miss:
        sys.exit(f".env 에 {', '.join(miss)} 가 없습니다. ({ENV})")


def setup(env):
    need(env, "TELEGRAM_BOT_TOKEN")
    me = api(env["TELEGRAM_BOT_TOKEN"], "getMe")
    ups = api(env["TELEGRAM_BOT_TOKEN"], "getUpdates")
    chats = [u["message"]["chat"] for u in ups if "message" in u and u["message"]["chat"]["type"] == "private"]
    if not chats:
        sys.exit(f"봇 @{me['username']} 에게 온 말이 없습니다. 텔레그램에서 봇을 열고 아무 말이나 보낸 뒤 다시 실행하세요.")
    ids = {c["id"] for c in chats}
    if len(ids) > 1:
        sys.exit(f"봇에게 말을 건 사람이 {len(ids)}명입니다. 본인 번호를 골라 .env 에 TELEGRAM_CHAT_ID 로 직접 적으세요: {sorted(ids)}")
    write_env("TELEGRAM_CHAT_ID", chats[-1]["id"])
    env["TELEGRAM_CHAT_ID"] = str(chats[-1]["id"])
    send(env, "시계 매물 알림이 연결됐습니다. 새 후보가 생기면 여기로 보냅니다.")
    print(f"연결됨: 봇 @{me['username']} → 채팅방 {chats[-1]['id']} (.env 에 저장)")


def man(v):
    return f"{round(v / 10000):,}"


def deals(env, a):
    d = json.load(open(os.path.join(HERE, "data", "deals.json"), encoding="utf-8"))
    con = sqlite3.connect(os.path.join(HERE, "data", "watch.db"))
    con.execute("create table if not exists notified (id text, price integer, sent_at text, primary key (id, price))")
    seen = {(r[0], r[1]) for r in con.execute("select id, price from notified")}
    grades, kinds = a.grade.split(","), a.kind.split(",")
    new = [x for x in d["items"] if x["grade"] in grades and x["kind"] in kinds and (x["id"], x["price"]) not in seen]   # 가격이 바뀌면 다시 알린다
    if a.keywords:                                            # 등록한 키워드에 걸리는 글만
        from watchdeal import keywords
        kws = keywords.load(a.keywords)
        for x in new:
            x["kw"] = keywords.hit(kws, x["brand"], x["model"], x["ref"], x["title"])
        new = [x for x in new if x["kw"]]
    new.sort(key=lambda x: -x["profit"])
    if not new:
        print("새 후보 없음")
        return
    page = env.get("PAGE_URL", "").rstrip("/")
    lines = [f"<b>{'키워드 매물' if a.keywords else '새 후보'} {len(new)}건</b> ({d['meta']['made']} 기준, 추정값)"]
    for x in new[:a.max]:
        risk = [f for f in x["flags"] if any(w in f for w in ("너무 쌈", "선입금", "고장", "정품"))]
        spec = " · ".join(str(v) for v in (x["ref"], x["year"] or "연식 모름", "구성 모름" if x["pkg"] == "불명" else x["pkg"]) if v)
        lines += ["", *([f"🔎 {escape(x['kw'])}"] if x.get("kw") else []), f"<b>{escape(x['brand'])} {escape(x['model'])}</b> {escape(x['mat'])} [{x['kind'][:2]}·신뢰도 {x['grade']}]",
                  escape(spec),
                  f"호가 {man(x['price'])} → 예상 {man(x['resale'])} · 순차익 <b>{man(x['profit'])}</b>만"
                  + (f" · 제안가 {man(x['offer'])}" if x["kind"] == "네고 후보" else ""),
                  f"{SRC.get(x['src'], x['src'])} · {escape(x['region'])} · {x['when']}"]
        if risk:
            lines.append("⚠ " + escape(" / ".join(risk)))
        links = [f'<a href="{escape(x["url"])}">매물</a>']
        if page and not a.no_page:
            links.append(f'<a href="{page}/#{urllib.parse.quote(x["id"])}">계산·초안</a>')
        lines.append(" | ".join(links))
    if len(new) > a.max:
        lines += ["", f"외 {len(new) - a.max}건" + (f' — <a href="{page}/">전체 보기</a>' if page else "")]
    text = "\n".join(lines)
    if a.dry:
        print(text)
        return
    need(env, "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
    send(env, text)
    now = datetime.now().isoformat(timespec="seconds")
    con.executemany("insert or ignore into notified values (?, ?, ?)", [(x["id"], x["price"], now) for x in new])   # 안 보여 준 것도 본 것으로 친다 (다음에 또 쏟아지지 않게)
    con.commit()
    print(f"보냄: {min(len(new), a.max)}건 (새 후보 {len(new)}건)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["setup", "test", "deals"])
    ap.add_argument("--dry", action="store_true", help="보내지 않고 내용만 출력")
    ap.add_argument("--grade", default="높음,중간")
    ap.add_argument("--kind", default="바로 후보,네고 후보")
    ap.add_argument("--max", type=int, default=12)
    ap.add_argument("--keywords", help="키워드 목록 파일. 주면 거기 걸리는 글만 알린다")
    ap.add_argument("--no-page", action="store_true", help="후보 화면 링크를 붙이지 않는다 (화면을 아직 안 올렸을 때)")
    a = ap.parse_args()
    env = read_env()
    if a.cmd == "setup":
        setup(env)
    elif a.cmd == "test":
        need(env, "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
        send(env, "시험 알림입니다.")
        print("보냄")
    else:
        deals(env, a)
