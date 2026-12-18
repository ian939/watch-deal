"""판매글을 네 곳(시계거래소·중고나라·당근·번개장터)에 한 번에.  py post_all.py zenith [iwc ...] [--submit]

PC 크롬 창에서 시계거래소·중고나라를, USB 로 연결한 폰에서 당근·번개장터를 채운다.
--submit 이 없으면 네 곳 모두 마지막 등록 버튼 앞에서 멈춘다 (이때는 시계를 하나만 줄 수 있다 — 폰 앱은 쓰던 글이 하나뿐이라).
--submit 이면 등록까지 누른다. 글 내용은 data/posts.json 에 시계마다 미리 적어 둔다."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    keys = [a for a in args if not a.startswith("--")]
    if not keys:
        sys.exit(__doc__)
    if "--submit" not in args and len(keys) > 1:
        sys.exit("등록 버튼을 누르지 않는 방식은 시계를 하나씩만 할 수 있습니다. 여러 개는 --submit 과 함께.")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    web = subprocess.Popen([sys.executable, os.path.join(HERE, "post_web.py"), *args], cwd=HERE, env=env)
    phone = subprocess.run([sys.executable, os.path.join(HERE, "post_phone.py"), *args], cwd=HERE, env=env)
    if phone.returncode:
        print("폰 쪽(당근·번개장터)은 하지 못했습니다.", flush=True)
    web.wait()


if __name__ == "__main__":
    main()
