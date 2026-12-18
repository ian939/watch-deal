"""당근·번개장터 판매글을 USB 로 연결한 폰에서 올린다.  py post_phone.py zenith [iwc ...] [--only daangn|bunjang] [--submit]

폰(갤럭시 Z 플립3, 1080x2640)에 USB 디버깅을 켜고 연결해 둔다. 두 앱은 로그인돼 있어야 한다.
--submit 이 없으면 마지막 등록 버튼 앞에서 멈춘다 (폰 화면에서 보고 직접 누른다).
글 내용은 data/posts.json (git 제외): folder, price, dg_title, dg_body, bj_title, bj_body, ref(모델번호, 선택).

한글은 adb 로 직접 칠 수 없어서, 이 PC 가 잠깐 띄운 화면을 폰 브라우저로 열어 '복사' 를 누른 뒤 앱에 붙여 넣는다.
사진은 찍은 시각을 지금으로 고쳐 폰에 넣는다 — 앱의 사진 목록 맨 앞에 1번부터 차례로 나오게 하려는 것이다.
화면 위치를 좌표로 누르는 곳이 있어 앱 화면이 바뀌면 고쳐야 한다. 예상과 다르면 누르지 않고 멈춘다."""
import datetime
import glob
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import piexif

HERE = os.path.dirname(os.path.abspath(__file__))
ADB = shutil.which("adb") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk", "platform-tools", "adb.exe")
PORT = 8765
DAANGN, BUNJANG = "com.towneers.www", "kr.co.quicket"
PHONE_DIR = "/sdcard/Pictures/watch_post"
FEE_NOTE = "\n\n번개페이(안전결제)로 결제하실 경우 수수료는 구매자분 부담입니다."
COLS = (300, 660, 1022)                 # 사진 목록 세 칸의 선택 동그라미 x
PITCH = 361                             # 사진 목록 한 줄 높이


class Stop(Exception):
    pass


LOCK = os.path.join(HERE, "data", "phone.lock")


def take_phone(wait=420):
    """폰은 한 번에 한 작업만 쓴다 (채팅 응대·끌어올리기·글 올리기). 다른 작업이 쓰는 중이면 기다린다."""
    end = time.time() + wait
    while os.path.exists(LOCK) and time.time() - os.path.getmtime(LOCK) < 15 * 60:
        if time.time() > end:
            raise Stop("폰을 다른 작업이 계속 쓰고 있음")
        time.sleep(10)
    open(LOCK, "w").write(str(os.getpid()))


def free_phone():
    try:
        os.remove(LOCK)
    except OSError:
        pass


def adb(*a, raw=False, check=False):
    r = subprocess.run([ADB, *a], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if check and r.returncode:
        raise Stop(f"adb {' '.join(a)[:60]} 실패: {r.stderr.decode('utf-8', 'ignore')[:200]}")
    return r.stdout if raw else r.stdout.decode("utf-8", "ignore")


def sh(cmd):
    return adb("shell", cmd)


def tap(x, y, wait=1.0):
    sh(f"input tap {int(x)} {int(y)}")
    time.sleep(wait)


def key(code, wait=1.2):
    sh(f"input keyevent {code}")
    time.sleep(wait)


def swipe(y1, y2, ms=500, wait=1.5):
    sh(f"input swipe 540 {y1} 540 {y2} {ms}")
    time.sleep(wait)


def ui():
    """지금 화면의 글자·설명이 달린 요소 목록."""
    for _ in range(4):
        sh("uiautomator dump /sdcard/ui.xml")
        x = adb("exec-out", "cat", "/sdcard/ui.xml")
        if "<node" in x:
            break
        time.sleep(1)
    x = x.replace("\u00a0", " ")           # 앱이 줄바꿈 방지 공백을 섞어 쓴다 — 찾을 때 걸리지 않게 보통 공백으로
    out = []
    for m in re.finditer(r"<node[^>]*>", x):
        n = m.group(0)
        g = lambda k: (re.search(k + r'="([^"]*)"', n) or [0, ""])[1]
        b = [int(v) for v in re.findall(r"\d+", g("bounds"))]
        if len(b) == 4:
            out.append({"text": g("text").replace("&#10;", "\n"), "desc": g("content-desc"), "cls": g("class").split(".")[-1],
                        "rid": g("resource-id").split("/")[-1], "b": b, "cx": (b[0] + b[2]) // 2, "cy": (b[1] + b[3]) // 2})
    return out


def find(nodes, s, exact=False, field=("text", "desc")):
    for n in nodes:
        for f in field:
            if (n[f] == s) if exact else (s in n[f]):
                return n
    return None


def wait_for(s, sec=12, exact=False):
    end = time.time() + sec
    while time.time() < end:
        n = find(ui(), s, exact)
        if n:
            return n
        time.sleep(0.7)
    raise Stop(f"화면에서 '{s}' 을(를) 찾지 못함")


def tap_text(s, sec=12, exact=False, wait=1.5):
    n = wait_for(s, sec, exact)
    tap(n["cx"], n["cy"], wait)
    return n


def tap_if(s, exact=False, wait=1.5):
    n = find(ui(), s, exact)
    if n:
        tap(n["cx"], n["cy"], wait)
    return bool(n)


def edits(nodes=None):
    return [n for n in (nodes or ui()) if n["cls"] == "EditText"]


def launch(pkg, fresh=False):
    if fresh:
        sh(f"am force-stop {pkg}")
        time.sleep(1)
    sh(f"monkey -p {pkg} -c android.intent.category.LAUNCHER 1")
    time.sleep(7 if fresh else 3)


# ---------- 한글 넣기: 폰 브라우저에서 복사 → 앱에 붙여넣기 ----------

CLIP = {"text": "", "n": 0, "ok": 0}


class _Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/ok/"):          # 폰이 복사를 마쳤다고 알려 옴
            CLIP["ok"] = int(self.path[4:] or 0)
        body = ("<meta name=viewport content='width=device-width'><body style='margin:0'>"
                "<button id=b style='width:100%;height:60vh;font-size:40px' onclick='navigator.clipboard.writeText("
                + json.dumps(CLIP["text"]).replace("'", "&#39;").replace("<", "\\u003c")
                + ").then(()=>{b.textContent=\"복사됨\";fetch(\"/ok/" + str(CLIP["n"]) + "\")},e=>{b.textContent=\"복사 실패\"})'>복사하기</button>")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def log_message(self, *a):
        pass


def start_clip_server():
    srv = http.server.HTTPServer(("127.0.0.1", PORT), _Page)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    adb("reverse", f"tcp:{PORT}", f"tcp:{PORT}", check=True)


def copy_to_phone(text):
    """text 를 폰 클립보드에 넣는다 (폰 브라우저가 앞에 뜬 채로 끝난다)."""
    CLIP["text"], CLIP["n"] = text, CLIP["n"] + 1
    sh(f"am start -a android.intent.action.VIEW -d http://localhost:{PORT}/{CLIP['n']} -e com.android.browser.application_id watchdeal")
    wait_for("localhost", 15)             # 브라우저 주소창. 웹 화면 안의 버튼은 요소 목록에 안 나와 자리로 누른다
    for _ in range(6):
        tap(540, 900, 1.5)
        if CLIP["ok"] == CLIP["n"]:
            break
    else:
        raise Stop("폰 브라우저에서 복사가 되지 않음")


def paste_into(pkg, text, focus):
    """text 를 폰 클립보드에 넣고, pkg 앱으로 돌아와 focus() 가 고른 칸에 붙인다."""
    copy_to_phone(text)
    launch(pkg)
    focus()
    key(279)                              # 붙여넣기
    key(4)                                # 키보드 내리기


# ---------- 사진 ----------

def push_photos(folder):
    files = sorted(glob.glob(os.path.join(folder, "*.jpg")))[:10]
    if not files:
        raise Stop(f"사진이 없음: {folder}")
    old = sh(f"ls {PHONE_DIR} 2>/dev/null").split()
    sh(f"rm -rf {PHONE_DIR}; mkdir -p {PHONE_DIR}")
    for f in old:                         # 지운 사진을 사진첩 목록에서도 뺀다
        sh(f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{PHONE_DIR}/{f}")
    now, stamp = datetime.datetime.now(), time.strftime("%m%d%H%M%S")
    tmp = tempfile.mkdtemp()
    try:
        made = []
        for i, f in enumerate(files):
            dst = os.path.join(tmp, f"{stamp}_{i + 1:02d}.jpg")
            shutil.copy(f, dst)
            when = (now - datetime.timedelta(seconds=i * 2)).strftime("%Y:%m:%d %H:%M:%S").encode()
            try:
                ex = piexif.load(dst)
            except Exception:
                ex = {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}}
            ex.pop("thumbnail", None)
            ex["1st"] = {}
            ex["0th"][piexif.ImageIFD.DateTime] = when
            ex["Exif"][piexif.ExifIFD.DateTimeOriginal] = when
            ex["Exif"][piexif.ExifIFD.DateTimeDigitized] = when
            for k in (piexif.ExifIFD.OffsetTime, piexif.ExifIFD.OffsetTimeOriginal, piexif.ExifIFD.OffsetTimeDigitized):
                ex["Exif"].pop(k, None)
            ex["GPS"] = {}                # 위치 정보는 지운다
            try:
                piexif.insert(piexif.dump(ex), dst)
            except Exception:
                piexif.insert(piexif.dump({"0th": {piexif.ImageIFD.DateTime: when},
                                           "Exif": {piexif.ExifIFD.DateTimeOriginal: when}}), dst)
            made.append(dst)
        for dst in reversed(made):        # 1번을 맨 나중에 넣는다 — 찍은 시각 대신 '넣은 시각' 으로 줄 세우는 앱(당근)도 1번이 맨 앞
            os.utime(dst, None)
            name = os.path.basename(dst)
            adb("push", dst, f"{PHONE_DIR}/{name}", check=True)
            sh(f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{PHONE_DIR}/{name}")
            time.sleep(1.3)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    time.sleep(3)
    return len(files)


def pick_photos(n, top):
    """사진 목록에서 앞에서부터 n장. 첫 칸은 카메라라 둘째 칸부터다. top = 첫 줄 동그라미 y."""
    for i in range(1, n + 1):
        tap(COLS[i % 3], top + (i // 3) * PITCH, 0.8)


# ---------- 당근 ----------

def daangn(post, n, submit):
    launch(DAANGN, fresh=True)
    tap_text("글쓰기", exact=True)
    tap_text("내 물건 팔기", exact=True, wait=3)
    nodes = ui()
    if find(nodes, "여러 물건의 판매 글"):
        c = find(nodes, "닫기", exact=True)
        tap(c["cx"], c["cy"], 2)
    cam = wait_for("사진 찍기", exact=True)
    pick_photos(n, cam["cy"] - 92)
    up = wait_for("장 올리기")
    if not up["desc"].startswith(f"{n}장") and not up["text"].startswith(f"{n}장"):
        raise Stop(f"당근: 사진이 {n}장 선택되지 않음 ({up['desc'] or up['text']})")
    tap(up["cx"], up["cy"], 5)
    wait_for("제목을 입력해주세요")
    paste_into(DAANGN, post["dg_title"], lambda: tap_text("제목을 입력해주세요"))
    cat = post.get("dg_category", "남성패션/잡화")
    tap_text(cat, exact=True)             # 제목을 넣으면 카테고리 후보가 나온다

    def focus_body():                     # 안내 문구는 카테고리마다 달라서 '자세한 설명' 아래 칸으로 찾는다
        nodes = ui()
        lab = find(nodes, "자세한 설명", exact=True)
        if not lab:
            raise Stop("당근: 설명 칸을 찾지 못함")
        box = [e for e in edits(nodes) if e["b"][1] > lab["b"][1]][0]
        tap(540, box["b"][1] + 80, 1.5)
    paste_into(DAANGN, post["dg_body"], focus_body)
    for _ in range(10):
        pr = find(ui(), "가격을 입력해주세요")
        if pr and 300 < pr["cy"] < 2200:
            tap(pr["cx"], pr["cy"], 1.5)
            break
        swipe(1800, 1300, 1500)
    else:
        raise Stop("당근: 가격 칸을 찾지 못함")
    sh(f"input text {post['price']}")
    time.sleep(1)
    key(4)
    swipe(1900, 600)
    also = find(ui(), "에도 올리기")       # 두 번째 동네에도 보이게
    if also and post.get("dg_both", True):
        tap(906, also["cy"], 2)
        tap_if("확인했어요", wait=2)
    swipe(700, 2300, 300)
    swipe(700, 2300, 300)
    nodes = ui()
    got = (edits(nodes) or [{"text": ""}])[0]["text"]
    if got != post["dg_title"]:
        raise Stop(f"당근: 제목이 다르게 들어감: {got!r}")
    if not submit:
        return "채움 — 폰에서 '작성 완료' 를 누르면 올라갑니다"
    tap_text("작성 완료", exact=True, wait=7)
    wait_for(post["dg_title"], 15)
    return "등록함"


# ---------- 번개장터 ----------

def bunjang(post, n, submit):
    sh(f"pm grant {BUNJANG} android.permission.READ_MEDIA_IMAGES")
    launch(BUNJANG, fresh=True)
    tap_if("보지 않기", wait=2)            # 첫 화면 광고 (다시·일주일간)
    wait_for("내것팔기")
    tap(538, 2370, 4)                     # 아래 가운데 '등록'
    for _ in range(3):                    # 임시 저장 글 묻는 창, 안내 광고를 치운다
        nodes = ui()
        new = find(nodes, "새로 등록", exact=True)
        x = find(nodes, "com_braze_inappmessage_modal_close_button", field=("rid",))
        if new:
            tap(new["cx"], new["cy"], 3)
        elif x:
            tap(x["cx"], x["cy"], 2)
        else:
            break
    ph = wait_for("사진/동영상")
    tap(ph["cx"], ph["cy"], 4)
    tap_if("보지 않기", wait=2)            # "AI가 사진을 보고" 안내
    pick_photos(n, 601)
    tap(955, 166, 6)                      # 오른쪽 위 'N 선택'
    m = re.search(r"중 (\d+)개", wait_for("갤러리 이동")["desc"])
    if not m or int(m.group(1)) != n:
        raise Stop(f"번개장터: 사진이 {n}장 들어가지 않음")
    paste_into(BUNJANG, post["bj_title"], lambda: tap(540, edits()[0]["cy"], 1.5))
    tap_text(post.get("bj_category", "남성시계 〉 프리미엄 시계(기계식)"), wait=3)
    tap_text(post.get("bj_condition", "사용감 적음"), exact=True, wait=1)
    tap_text("저장 후 이동", wait=3)
    wait_for("모델명을 선택해 주세요")
    if post.get("ref"):
        e = edits()[0]
        tap(e["cx"], e["cy"], 1)
        sh(f"input text {post['ref']}")
        time.sleep(4)
        key(4, 2)
        nodes = ui()
        if find(nodes, "검색결과"):
            first = sorted((v for v in nodes if v["cls"] == "View" and v["desc"] and v["b"][1] > 900), key=lambda v: v["b"][1])
            if first:
                tap(600, first[0]["cy"], 2)
    tap_text("완료", exact=True, wait=3)
    body = post["bj_body"] + (FEE_NOTE if post.get("bj_fee_note", True) else "")
    for _ in range(10):                   # 천천히 민다 — 빨리 밀면 화면이 미끄러져 칸을 지나친다
        hint = find(ui(), "상품 설명을 최대한 자세히")
        if hint and 300 < hint["cy"] < 2200:
            break
        swipe(1800, 1300, 1500)
    else:
        raise Stop("번개장터: 설명 칸을 찾지 못함")

    def focus_body():
        h = find(ui(), "상품 설명을 최대한 자세히") or edits()[0]
        tap(540, h["cy"], 2)
    paste_into(BUNJANG, body, focus_body)
    nodes = ui()
    cnt = find(nodes, "/2500")
    if not cnt or int(cnt["text"].split("/")[0]) < len(body) - 5:
        raise Stop(f"번개장터: 설명이 덜 들어감 ({cnt and cnt['text']})")
    price = edits(nodes)[-1]
    if price["text"]:
        raise Stop("번개장터: 가격 칸 위치가 예상과 다름")
    tap(580, price["cy"], 2)
    sh(f"input text {post['price']}")
    time.sleep(1)
    key(4, 2)
    for _ in range(10):
        d = find(ui(), "직거래 가능", exact=True)
        if d and 300 < d["cy"] < 2200:
            tap(d["cx"], d["cy"], 3)
            break
        swipe(1800, 1300, 1500)
    else:
        raise Stop("번개장터: 직거래 항목을 찾지 못함")
    swipe(900, 2100, 600)
    nodes = ui()
    shown = [e["text"].replace(",", "") for e in edits(nodes)]
    net = find(nodes, "예상 정산 금액")
    if str(post["price"]) not in shown:
        raise Stop(f"번개장터: 가격이 다르게 들어감 {shown}")
    note = f" ({net['text'].split('이에요')[0]})" if net else ""
    if not submit:
        return "채움 — 폰에서 '등록 완료' 를 누르면 올라갑니다" + note
    tap_text("등록 완료", exact=True, wait=8)
    wait_for(post["bj_title"], 15)
    return "등록함" + note


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    submit = "--submit" in sys.argv
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else ""
    keys = [a for a in args if a != only]
    posts = json.load(open(os.path.join(HERE, "data", "posts.json"), encoding="utf-8"))
    if "\tdevice" not in adb("devices"):
        sys.exit("폰이 연결돼 있지 않습니다 (USB 디버깅 허용 확인).")
    if not submit and len(keys) > 1:
        sys.exit("등록 버튼을 누르지 않는 방식은 시계를 하나씩만 할 수 있습니다 (앱마다 쓰던 글이 하나뿐). 여러 개는 --submit 과 함께.")
    take_phone()
    sh("input keyevent 224")              # 화면 켜기
    start_clip_server()
    try:
        for k in keys:
            post = posts[k]
            n = push_photos(post["folder"])
            for name, fn in (("당근", daangn), ("번개장터", bunjang)):
                if only and only != {"당근": "daangn", "번개장터": "bunjang"}[name]:
                    continue
                try:
                    print(f"{k} {name}: {fn(post, n, submit)}", flush=True)
                except Stop as e:
                    print(f"{k} {name}: 멈춤 — {e}", flush=True)
    finally:
        adb("reverse", "--remove", f"tcp:{PORT}")
        free_phone()
        if submit:
            sh("input keyevent 3")


if __name__ == "__main__":
    main()
