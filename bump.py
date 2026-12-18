"""매일 아침 판매글 올려 주기.  py bump.py [--dry] [--only daangn|bunjang]

USB 로 연결한 폰에서
- 번개장터: 내 상품 관리 → '랜덤 UP'
- 당근: 판매관리의 판매중 글마다 '끌어올리기'. 아직 날짜가 안 된 글("…뒤에 끌어올릴 수 있어요")은 건너뛴다 — 다음 날 다시 본다.
돈이 드는 것(광고·홍보)은 누르지 않는다. 예상과 다른 화면이 나오면 누르지 않고 멈춘다.
안 되거나 이상하면 텔레그램으로 알린다. 기록은 data/bump.log.  --dry 는 누르기 직전까지만 간다 (알림도 보내지 않음)."""
import os
import re
import sys
import time

import post_phone as ph

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "data", "bump.log")
PAID = ("결제", "구매", "원 ", "이용권", "포인트 차감", "광고")       # 이런 말이 뜨면 돈이 드는 화면일 수 있다


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    if sys.stdout:
        print(line, flush=True)


def texts(nodes):
    return " / ".join(t for t in (n["text"].replace("\n", " ") or n["desc"] for n in nodes) if t)[:300]


def ready():
    """폰이 연결돼 있고 화면이 열려 있는지."""
    if "\tdevice" not in ph.adb("devices"):
        raise ph.Stop("폰이 PC 에 연결돼 있지 않음 (USB·디버깅 허용 확인)")
    ph.sh("input keyevent 224")            # 화면 켜기
    time.sleep(1)
    ph.sh("wm dismiss-keyguard")           # 밀어서 여는 잠금이면 풀린다
    time.sleep(1.5)
    if "deviceLocked=1" in ph.sh("dumpsys trust"):
        raise ph.Stop("폰이 잠겨 있음 (비밀번호·지문 잠금은 풀 수 없음)")
    if ph.find(ph.ui(), "unintentional_title", field=("rid",)):     # 삼성 '오동작 방지 필터' — adb 로 밀어도 안 풀린다
        raise ph.Stop("폰에 '오동작 방지 필터' 가 떠 있음 (설정 > 디스플레이 > 실수로 인한 터치 방지 끄기, 또는 폰을 엎어 두지 않기)")


def bunjang(dry):
    ph.launch(ph.BUNJANG, fresh=True)
    ph.tap_if("보지 않기", wait=2)
    ph.tap_text("내것팔기", wait=2.5)
    ph.tap_text("내상품관리", exact=True, wait=4)
    nodes = ph.ui()
    cnt = ph.find(nodes, "상품 ", field=("text",))
    up = ph.find(nodes, "btnRandomUp", field=("rid",))
    if not up:
        raise ph.Stop("번개장터: '랜덤 UP' 버튼을 찾지 못함")
    if cnt and re.search(r"상품 0개", cnt["text"]):
        return "판매중 글 없음"
    ph.tap(up["cx"], up["cy"], 2.5)
    ph.wait_for("랜덤으로 UP할까요")
    if dry:
        ph.tap_text("닫기", exact=True)
        return "누르기 직전까지 확인 (dry)"
    ph.tap_text("네", exact=True, wait=3)
    nodes = ph.ui()
    said = texts([n for n in nodes if n["rid"] in ("txtTitle", "txtContent", "txtLeft", "txtRight", "message")][:6])
    box = ph.find(nodes, "txtRight", field=("rid",)) or ph.find(nodes, "txtLeft", field=("rid",))
    if box:                                 # 또 창이 떴다 — 내용을 보고, 돈 얘기면 닫는다
        if any(w in said for w in PAID) or "UP" not in said:
            ph.key(4)
            raise ph.Stop(f"번개장터: 랜덤 UP 뒤에 예상 못 한 창 — {said}")
        close = ph.find(nodes, "확인", exact=True) or ph.find(nodes, "닫기", exact=True)
        if close:
            ph.tap(close["cx"], close["cy"], 1.5)
        return f"랜덤 UP 함 ({said})"
    return "랜덤 UP 함"


def daangn(dry):
    ph.launch(ph.DAANGN, fresh=True)
    ph.tap_text("나의 당근", exact=True, wait=3)
    for _ in range(4):
        m = ph.find(ph.ui(), "판매관리", exact=True)
        if m:
            ph.tap(m["cx"], m["cy"], 4)
            break
        ph.swipe(1800, 1300, 1500)
    else:
        raise ph.Stop("당근: '판매관리' 를 찾지 못함")
    ph.wait_for("판매중")
    done, out = set(), []
    for _ in range(12):                     # 글이 많으면 내려가며 본다
        nodes = ph.ui()
        btns = [n for n in nodes if n["desc"] == "끌어올리기" and 300 < n["cy"] < 2250]
        todo = None
        for b in btns:
            above = [n for n in nodes if n["cls"] == "TextView" and n["b"][0] > 300 and n["text"] and b["cy"] - 420 < n["cy"] < b["cy"]]
            title = above[0]["text"] if above else f"글@{b['cy']}"
            if title not in done:
                todo = (b, title)
                break
        if not todo:
            before = texts(nodes)
            ph.swipe(1800, 1000, 1500)
            if texts(ph.ui()) == before:
                break
            continue
        b, title = todo
        done.add(title)
        ph.tap(b["cx"], b["cy"], 4)
        nodes = ph.ui()
        head = texts(nodes[:6])
        if ph.find(nodes, "뒤에") and ph.find(nodes, "끌어올릴 수 있어요"):
            wait = (ph.find(nodes, "뒤에") or {"text": ""})["text"].split("\n")[0]
            out.append(f"{title[:14]}…: 아직 ({wait})")
        else:
            go = [n for n in nodes if (n["text"] == "끌어올리기" or n["desc"] == "끌어올리기")]
            if not go:
                ph.key(4)
                raise ph.Stop(f"당근: 끌어올리기 화면이 예상과 다름 — {head}")
            if dry:
                out.append(f"{title[:14]}…: 끌어올릴 수 있음 (dry, 안 누름)")
            else:
                ph.tap(go[-1]["cx"], go[-1]["cy"], 4)
                after = texts(ph.ui()[:8])
                if any(w in after for w in ("결제", "이용권")):
                    ph.key(4)
                    raise ph.Stop(f"당근: 끌어올리기 뒤에 예상 못 한 화면 — {after}")
                out.append(f"{title[:14]}…: 끌어올림")
        for _ in range(3):                  # 판매관리 목록으로 돌아간다
            if ph.find(ph.ui(), "판매관리", exact=True):
                break
            ph.key(4, 2)
        else:
            raise ph.Stop("당근: 판매관리로 돌아가지 못함")
    return "; ".join(out) or "판매중 글 없음"


def main():
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8")
    dry = "--dry" in sys.argv
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else ""
    problems = []
    try:
        ph.take_phone()
        ready()
        for name, key, fn in (("번개장터", "bunjang", bunjang), ("당근", "daangn", daangn)):
            if only and only != key:
                continue
            try:
                log(f"{name}: {fn(dry)}")
            except ph.Stop as e:
                problems.append(str(e) if name in str(e) else f"{name}: {e}")
            except Exception as e:
                problems.append(f"{name}: 오류 {type(e).__name__} {str(e)[:150]}")
        ph.sh("input keyevent 3")
    except ph.Stop as e:
        problems.append(str(e))
    except Exception as e:
        problems.append(f"오류 {type(e).__name__} {str(e)[:150]}")
    ph.free_phone()
    for p in problems:
        log("문제: " + p)
    if problems and not dry:
        try:
            import notify
            env = notify.read_env()
            if env.get("TELEGRAM_BOT_TOKEN") and env.get("TELEGRAM_CHAT_ID"):
                notify.send(env, "판매글 올려 주기(끌어올리기·랜덤 UP)에 문제가 있습니다:\n" + "\n".join("· " + notify.escape(p) for p in problems))
        except Exception as e:
            log(f"텔레그램 알림 실패: {e}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
