"""시계거래소 판매글 채워 넣기.  py post_cafe.py zenith iwc
글쓰기 화면을 열어 말머리·제목·양식·사진까지 채우고 **멈춘다. '등록'은 누르지 않는다** — 창에서 직접 보고 누른다.
글 내용은 data/posts.json (git 제외)."""
import glob
import json
import os
import sys

from playwright.sync_api import sync_playwright

import cafe_login

HERE = os.path.dirname(os.path.abspath(__file__))
WRITE = "https://cafe.naver.com/ca-fe/cafes/18629593/menus/832/articles/write?boardType=L"


def set_line(page, label, text):
    """양식의 한 줄을 통째로 골라 새 글로 바꾼다."""
    para = page.locator(".se-text-paragraph", has_text=label + " :").first
    para.scroll_into_view_if_needed()
    old = para.inner_text().replace("\u200b", "").rstrip("\n")
    para.click()
    page.wait_for_timeout(200)
    page.keyboard.press("End")
    for _ in range(len(old) - len(label)):            # 번호·이름은 남기고 그 뒤만 지운다 (줄 맨 앞까지 지우면 윗줄과 붙는다)
        page.keyboard.press("Backspace")
    page.wait_for_timeout(150)
    page.keyboard.insert_text(f" : {text}")
    page.wait_for_timeout(400)
    got = page.locator(".se-text-paragraph", has_text=label + " :").first.inner_text().replace("\u200b", "").strip()
    if got != f"{label} : {text}".strip():
        raise RuntimeError(f"줄이 다르게 들어감: {got!r}")


def fill(page, post, shot):
    page.goto(WRITE, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(2500)
    page.get_by_role("button", name="말머리 선택").first.click()
    page.wait_for_timeout(500)
    page.locator("button.option", has_text="팝니다").first.click()
    page.get_by_placeholder("제목을 입력해주세요").fill(post["title"])
    for label, text in post["lines"].items():
        set_line(page, label, text)
    set_line(page, "9. 하고 싶으신 말", "")
    page.keyboard.press("End")
    for extra in post["say"]:
        page.keyboard.press("Enter")
        if extra:
            page.keyboard.insert_text(extra)
    para = page.locator(".se-text-paragraph", has_text="10. 사진").first
    para.click()
    page.keyboard.press("End")
    files = sorted(glob.glob(os.path.join(post["folder"], "*.jpg")))
    with page.expect_file_chooser() as fc:
        page.locator("button.se-image-toolbar-button").click()
    fc.value.set_files(files)
    page.wait_for_timeout(3000)
    pick = page.get_by_text("개별사진", exact=True)          # 여러 장이면 배치 방식을 묻는다
    if pick.count():
        pick.first.click()
    for _ in range(90):                                       # 올라갈 때까지
        if page.locator(".se-image-resource").count() >= len(files):
            break
        page.wait_for_timeout(1000)
    page.wait_for_timeout(2000)
    page.screenshot(path=shot, full_page=True)
    return page.locator(".se-image-resource").count(), len(files)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    posts = json.load(open(os.path.join(HERE, "data", "posts.json"), encoding="utf-8"))
    with sync_playwright() as p:
        ctx = cafe_login.open_ctx(p, False)
        if not cafe_login.logged_in(ctx):
            sys.exit("네이버 로그인이 없습니다. py cafe_login.py")
        for key in sys.argv[1:]:
            page = ctx.new_page()
            try:
                n, total = fill(page, posts[key], os.path.join(HERE, "probe", f"post_{key}.png"))
                print(f"{key}: 채움, 사진 {n}/{total}", flush=True)
            except Exception as e:
                print(f"{key}: 실패 {str(e)[:300]}", flush=True)
        print("창에서 확인 후 직접 '등록'을 누르세요. 창을 닫으면 끝납니다.", flush=True)
        for _ in range(60 * 45):                              # 45분까지 열어 둔다
            live = [pg for pg in ctx.pages if not pg.is_closed() and "cafe.naver.com" in pg.url]
            if not live:
                break
            live[0].wait_for_timeout(1000)
        try:
            cafe_login.save(ctx)
            ctx.close()
        except Exception:
            pass
