# watch-deal — 중고 시계 매물 수집기 (1단계)

문서·계획: `OneDrive\Desktop\클로두\27. 시계거래자동화\plan.md`

```
py run.py daangn            # 당근: 검색어별 매물 (본문·거래완료·등록일·지역 포함)
py run.py bunjang           # 번개장터: 브랜드별 최근 한 달 등록분 (예약·판매완료 포함) + 상세 본문
py run.py details --limit N # 번개장터 상세 본문만 이어서 채우기 (건당 약 3초)
py run.py all [--brand 튜더]
py -m watchdeal.cafe data/cafe   # Aside 로 받아 온 시계거래소 JSON 을 DB 에 넣기
py report.py --out 경로.md       # 최근 30일 현황표(모델×소재) + 거래완료 가격 수준 + 같은 이름의 .csv
py price_table.py --out 경로.md  # 레퍼런스별 시세표 (연식·구성 조정) + 경로_매물.csv (매물별 예상 호가 대비 %)
py deals.py --out 경로.md        # 저평가 후보 + 연락 초안 (연락은 하지 않음)
```

- 분류: `watchdeal/models.py` (모델·소재·크기), `watchdeal/refs.py` (레퍼런스 번호·연식·구성)
- 시세 모델(`price_table.py`): 브랜드별로 log(호가) = 묶음 수준 + 연식 + 구성 + 거래완료 + 채널. 구성·거래완료·채널 효과는
  전 브랜드 공통 추정, 연식만 브랜드별. 비교 묶음은 같은 레퍼런스(3건↑) → 같은 크기 → 모델·소재 전체 순.
- `deals.py` 의 가정값(되팔 때 네고 5%, 오버홀 40만, 판매자 네고 여지 7%, 최소 순차익 50만)은 파일 위쪽 상수.

- 저장: `data/watch.db` (SQLite). `listings` 한 줄 = 매물 하나, 가격·상태가 바뀌면 `price_history` 에 쌓인다.
- 검색어: `watchdeal/queries.py`, 모델 분류 사전: `watchdeal/models.py`

## 알아둘 것
- 두 곳 모두 **직접 요청(curl)은 거절**된다. 실제 브라우저(Playwright, 창 띄움)로 공개 검색 화면을 열어 읽는다. 로그인하지 않는다.
- 당근: 검색어 하나에 약 280건까지만, 정확도순으로 나온다(날짜순 아님). 그래서 인기 검색어는 최근 30일분이 다 잡히지 않는다 → 검색어를 모델 단위로 잘게 쪼갤수록 많이 잡힌다. 거래완료 매물은 검색어에 따라 섞여 나오기도 하고 안 나오기도 한다.
- 번개장터: 목록에는 본문·등록일이 없다. 150만원 이상만 상세 화면을 열어 채운다.
- 시계거래소(네이버카페): Aside(로그인된 브라우저)로 목록·본문을 읽어 JSON 으로 받고 `py -m watchdeal.cafe data/cafe` 로 넣는다. 게시판 menuid 832 한 곳, 검색 주소는 `.../menus/832?page=1&size=50&ta=SUBJECT&p=1M&q=브랜드`. Aside 는 `C:/dev` 에 못 써서 자기 세션 artifacts 폴더에 저장한다 → 복사해 온다. 판매완료 글은 가격을 지운 경우가 많다.

## 후보 화면 (HTML)

`py deals.py` 를 돌리면 md 와 함께 `docs/index.html`(보기용 화면)과 `data/deals.json`(알림용)이 나온다.
- 화면은 파일 하나로 끝난다 (자료가 안에 들어 있음, 서버 불필요). 틀은 `watchdeal/page.html`.
- `docs/` 는 GitHub Pages 가 그대로 내보내는 폴더다. 저장소에 올리고 Settings → Pages → Branch `main` / 폴더 `/docs` 를 고르면
  `https://<계정>.github.io/<저장소>/` 로 열린다. 그 주소를 `.env` 의 `PAGE_URL` 에 적으면 알림에 링크가 붙는다.
- **Pages 주소는 저장소가 비공개여도 누구나 열 수 있다** (무료 계정). 검색에는 안 잡히게 해 두었지만(noindex) 주소를 아는 사람은 본다.
- 관심·제외 표시는 그 기기 브라우저에만 저장된다. `.../#<매물id>` 로 들어가면 그 카드로 바로 간다.

## 텔레그램 알림 (`notify.py`)

나에게만 보낸다. 판매자에게는 아무것도 보내지 않는다.
1. 텔레그램에서 `@BotFather` → `/newbot` → 이름·아이디 입력 → 받은 토큰을 `.env` 의 `TELEGRAM_BOT_TOKEN=` 뒤에 붙인다.
2. 만든 봇을 열어 아무 말이나 보낸다.
3. `py notify.py setup` — 채팅방 번호를 찾아 `.env` 에 적고 확인 문자를 보낸다.
4. `py notify.py deals` — 새 후보(신뢰도 높음·중간)만 묶어 한 통. `--dry` 는 보내지 않고 내용만 출력.
   보낸 매물은 `notified` 표에 적어 두고, 가격이 바뀌었을 때만 다시 알린다.

## 예상 재판매가 보정 (`calib.py`) · 여성용·쿼츠 제외

- 호가는 실제로 팔리는 값보다 높다. `py calib.py` 가 `data/trades.csv`(실거래 기록)와 `data/anchors.csv`(직접 정한 기준가)로
  모델별 "호가 대비 실제 판매 비율"을 구해 `data/calib.json` 에 적고, `deals.py` 가 그것으로 재판매가를 잡는다. 세 파일 모두 `data/` 안(비공개).
- 기준가를 준 모델은 그 값을 그대로 쓰고 연식·구성만 조정한다. 거래가 없는 모델은 브랜드 평균 → 전체 평균 비율.
- 오버홀 비용은 10년 넘고 언급이 없을 때만 뺀다 (6~9년은 확인 표시만).
- 후보 구분: 바로 / 네고(7% 안쪽) / 관찰(15% 안쪽, 아직 비쌈). 알림은 바로·네고만 보낸다.
- 여성용·쿼츠는 `watchdeal/models.py` 의 `excluded()` 가 걸러 시세표·후보 어디에도 넣지 않는다 (`WD_KEEP_ALL=1` 이면 넣음).

## 중고나라 (`watchdeal/joongna.py`)

`py run.py joongna [--brand 튜더]` — web.joongna.com 검색을 브랜드 이름으로 최신순 50건씩 넘기며 최근 35일·150만원 이상만 저장하고,
이어서 상세 화면에서 본문과 직거래 좌표를 채운다. 자료는 화면 원문 안 `self.__next_f.push(...)` 조각에 실려 온다 (별도 API 호출 없음).
시계거래소 카페 양식 그대로 올린 글이 많아 다른 채널과 겹치는 글은 (브랜드·제목 앞부분·가격)으로 하나만 남긴다.

## 키워드 감시 (30분마다)

`keywords.txt`(git 제외)에 한 줄에 하나씩 키워드를 적어 두면 `py watch.py` 가
당근·번개장터·중고나라에서 그 키워드의 최신 글 한 쪽씩만 읽고 → 후보를 다시 계산하고(`deals.py`) →
키워드에 걸리면서 깎아서라도 순차익 50만원이 되는 글(신뢰도 높음·중간)만 텔레그램으로 보낸다.

```
py watch.py --dry          # 보내지 않고 내용만 data/watch.log 에
py watch.py --no-collect   # 수집 없이 계산·알림만
py watch.py --push         # 알림을 보냈으면 docs/index.html 도 올린다
py watch.py --grade 높음,중간,낮음
```

- 작업 스케줄러 `watch-deal-keywords` 가 30분마다 `pyw watch.py` 를 부른다 (창 없음, 배터리에서도 실행). 끄기: `schtasks /Change /TN watch-deal-keywords /DISABLE`
- 한 바퀴 약 3분. 같은 글은 가격이 바뀔 때만 다시 알린다 (`notified` 표).
- 중고나라는 `HeadlessChrome` 이름을 403 으로 막는다 → 창 없는 브라우저의 이름에서 Headless 를 뺀다.
- `keywords.txt` 에 브랜드만 적으면(지금 설정) 그 브랜드의 새 글을 전부 읽고 분류되는 모든 모델을 필터에 건다. 당근은 `queries.py` 의 모델 검색어 묶음으로 나눠 찾는다. 한 바퀴 약 8분.
- 시계거래소(카페)는 `cafe_watch.py` 가 따로 본다: 작업 스케줄러 `watch-deal-cafe` 가 08·13·18·22시에 수집 전용 크롬 프로필(`py cafe_login.py` 로 네이버 로그인을 한 번 해 둠, `data/naver_profile`·`data/naver_cookies.json`)로 브랜드별 검색 첫 쪽을 열어 마지막 글번호 뒤의 새 글만 읽는다(읽기 전용, 글마다 2~4초). 목록은 검색 화면이 받는 `search/articles` 자료, 본문은 `cafe-articleapi/v2.1` (로그인 필요). 네이버 로그인 쿠키는 창을 닫으면 지워지는 종류라 파일로 따로 적어 둔다. 로그인이 풀리면 텔레그램으로 알린다.
- GitHub Actions 에서 돌릴 수 있는지 시험함(`cloud_probe.py`, 2026-12-18): 당근·번개장터는 열리고 **중고나라는 403** (브라우저 이름을 바꿔도 같음 → 주소 차단). 카페는 로그인 때문에 PC 에서만 된다.

## 판매글 한 번에 올리기 (`post_all.py`)

```
py post_all.py <시계>             # 네 곳 모두 채우고 마지막 등록 버튼 앞에서 멈춤 (시계 하나씩)
py post_all.py <시계> [<시계>…] --submit   # 등록까지 누름
```

- 시계거래소·중고나라는 PC 의 전용 크롬 창(`post_web.py`), 당근·번개장터는 USB 로 연결한 폰(`post_phone.py`)에서 채운다.
- 글 내용은 `data/posts.json` (git 제외) 에 시계마다 적는다:
  `folder`(사진 폴더, 파일 이름순 = 사진 순서, 1번이 대표), `price`,
  `title`·`lines`·`say`(시계거래소 양식), `jn_title`·`jn_body`(중고나라), `dg_title`·`dg_body`(당근),
  `bj_title`·`bj_body`(번개장터), `ref`(모델번호 — 번개장터 모델 검색용, 없으면 건너뜀).
- 번개장터 본문 끝에는 "번개페이(안전결제)로 결제하실 경우 수수료는 구매자분 부담입니다." 가 자동으로 붙는다 (`bj_fee_note: false` 로 끔).
  당근은 두 번째 동네에도 같이 올린다 (`dg_both: false` 로 끔). 글 하나가 두 동네에 보이는 방식이라 글 수는 늘지 않는다.
- 준비: 폰은 USB 디버깅 허용 + 당근·번개장터 로그인. PC 는 `py cafe_login.py`(네이버), `py joongna_login.py`(중고나라) 로 로그인.
  로그인이 풀려 있으면 중고나라는 창에서 로그인할 때까지 10분 기다렸다 이어간다.
- 폰 쪽은 갤럭시 Z 플립3(1080x2640) 화면에 맞춘 자리 누르기가 섞여 있다. 앱 화면이 바뀌면 `post_phone.py` 를 고쳐야 하고, 예상과 다르면 누르지 않고 멈춘다.
  한글은 adb 로 못 쳐서 PC 가 잠깐 띄운 화면을 폰 브라우저로 열어 복사 → 앱에 붙여넣기 한다. 사진은 1번이 사진첩 맨 앞에 오도록 시각을 고쳐 `Pictures/watch_post` 에 넣는다 (매번 비우고 새로).
- `--submit` 의 PC 쪽(시계거래소·중고나라 등록 버튼 누르기)은 아직 실제 등록으로 시험하지 못했다. 안 눌리면 창을 열어 두니 직접 누른다.

## 매일 올려 주기 (`bump.py`, 오전 9시)

- 작업 스케줄러 `watch-deal-bump` 가 매일 09:00 에 `pyw bump.py` 를 돌린다 (PC 켜짐 + 폰 USB 연결 + 폰 화면 잠금 풀림이어야 함).
- 번개장터: 내 상품 관리 → '랜덤 UP'. 당근: 판매중 글마다 '끌어올리기', 아직 날짜가 안 된 글은 건너뛰고 다음 날 다시 본다.
- 광고·홍보처럼 돈 드는 것은 누르지 않는다. 폰 미연결·잠김·예상 못 한 화면이면 텔레그램으로 알린다. 기록은 `data/bump.log`.
- `py bump.py --dry` 는 누르기 직전까지만 간다.
