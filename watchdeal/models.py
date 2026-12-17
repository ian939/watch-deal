"""제목·본문에서 브랜드와 모델군을 대충 가르는 1차 사전. 사용자가 감시 목록을 정하면 레퍼런스 단위로 좁힌다."""
import re

BRANDS = {
    "오메가": r"오메가|omega",
    "까르띠에": r"까르띠에|까르띠애|카르티에|cartier",
    "튜더": r"튜더|튜도르|tudor",
    "IWC": r"iwc|아이더블유씨",
    "파네라이": r"파네라이|panerai|\bpam\s?\d",
    "위블로": r"위블로|hublot",
    "제니스": r"제니스|zenith",
}
MODELS = {
    "오메가": [("NTTD (씨마스터 300 노타임투다이)", r"nttd|노\s?타임\s?투\s?다이|no\s?time\s?to\s?die|210\.9[02]\.42|007\s?에디션"),
              ("스피드마스터 문워치", r"문워치|moonwatch|3861|1861|311\.30|310\.30|310\.32|310\.20|310\.60|3570|3573"),
              ("스피드마스터 (기타)", r"스피드마스터|스마|speedmaster|리듀스드|레이싱"),
              ("아쿠아테라 월드타이머", r"월드\s?타이머|worldtimer"),
              ("아쿠아테라", r"아쿠아\s?테라|aqua\s?terra|220\.1|231\.1"),
              ("플래닛오션", r"플래닛\s?오션|planet|215\.|232\."),
              ("씨마스터 다이버300", r"다이버\s?300|300\s?m|씨마(스터)?\s?300|300\s?다이버|210\.\d\d|212\.30|2531|2220|2254|본드|미드씨마|2561"),
              ("씨마스터 (기타)", r"씨마스터|seamaster"),
              ("컨스텔레이션", r"컨스텔|constellation"),
              ("드빌", r"드빌|de\s?ville")],
    "까르띠에": [("산토스 갈베", r"갈베|galb"), ("산토스 뒤몽", r"뒤몽|듀몽|dumont"), ("산토스 100", r"산토스\s?100|100\s?(xl|주년|라지)"),
               ("산토스 드모아젤", r"드모아젤|demoiselle"), ("산토스", r"산토스|santos"),
               ("탱크 머스트", r"머스트|must"), ("탱크 솔로", r"솔로|solo"), ("탱크 프랑세즈", r"프랑세즈|프랑세스|francaise|française"),
               ("탱크 루이", r"루이|louis"), ("탱크 아메리칸", r"아메리칸|american"), ("탱크 앙글레즈", r"앙글레즈|anglaise"),
               ("탱크 (기타)", r"탱크|tank"), ("발롱블루", r"발롱|ballon"),
               ("팬더", r"팬더|팬테르|panth"), ("파샤", r"파샤|pasha"), ("칼리브", r"칼리브|calibre"),
               ("롱드/로통드", r"롱드|로통드|ronde|rotonde"), ("드라이브", r"드라이브|drive")],
    "튜더": [("블랙베이 58 GMT", r"(58|피프티에잇).{0,12}gmt|gmt.{0,12}58|7939g"),
            ("블랙베이 58", r"(?<!\d)58(?!\d)|bb58|피프티에잇|7903\d|7901\d"),
            ("블랙베이 54", r"(?<!\d)54(?!\d)|bb54|79000|37\s?mm|라군"),
            ("블랙베이 68", r"(?<!\d)68(?!\d)|43\s?mm"),
            ("블랙베이 프로", r"블랙\s?베이\s?프로|bb\s?pro|79470"),
            ("블랙베이 크로노", r"크로노|7936\d|79350"),
            ("블랙베이 GMT", r"gmt|7983\d|펩시"),
            ("블랙베이 세라믹", r"세라믹|ceramic|79210"),
            ("블랙베이 브론즈", r"브론즈|bronze|79250|7901[02]m"),
            ("블랙베이 31·32·36·39 (민베젤)", r"(?<!\d)(31|32|36|39)\s?(mm|미리)?(?!\d).{0,30}|79[56]\d0|7964\d|7966\d"),
            ("블랙베이 41 (신형 모노크롬·버건디)", r"모노크롬|monochrome|7941a|신형"),
            ("블랙베이 41 (그 외·구형 헤리티지)", r"블랙\s?베이|black\s?bay|bb\d\d|헤리티지|7922\d|7923\d|7973\d"),
            ("펠라고스", r"펠라고스|pelagos"), ("레인저", r"레인저|ranger"), ("로얄", r"로얄|royal"),
            ("1926/스타일", r"1926|스타일|글래머")],
    "IWC": [("포르투기저 7데이즈 (부엉이)", r"(?s)^(?!.*(빅\s?파일|big\s?pilot)).*(부엉이|세븐\s?데이|7\s?데이|7\s?days|iw\s?500[17]|(?<!\d)500[17]\d\d)"),   # 부엉이 = 7데이즈 (사용자 확인)
            ("포르투기저 크로노", r"(포르투기|포르투갈|portug).*(크로노|chrono)|iw\s?371[46]|(?<!\d)371[46]"),
            ("포르투기저 퍼페추얼", r"(포르투기|포르투갈|portug).*(퍼페|perpetual)|iw\s?503"),
            ("포르투기저 요트클럽", r"요트\s?클럽|yacht"),
            ("포르투기저 오토매틱 40", r"(포르투기|포르투갈|portug).{0,12}40(?!\d)|iw\s?3583"),
            ("포르투기저 7데이즈 (부엉이)", r"(포르투기|포르투갈|portug).*(7\s?데이|세븐|days|7일|오토매틱|automatic|자동)|iw\s?500[17]|(?<!\d)500[17]\d\d"),
            ("포르투기저 (기타)", r"포르투기|포르투갈|portug"),
            ("탑건", r"탑건|top\s?gun"),
            ("빅파일럿", r"빅\s?파일럿|big\s?pilot|iw\s?50[01]\d"),
            ("마크", r"마크\s?(xx|xviii|xvii|xvi|xv|xii|\d\d)|mark\s?(xx|xviii|xvii|xvi|xv|xii|\d\d)|iw\s?32(55|64|65|70|82)"),
            ("파일럿 크로노", r"(파일럿|pilot|스핏파이어|어린왕자).*(크로노|chrono)|iw\s?3777|iw\s?3878|iw\s?3717"),
            ("파일럿 (기타)", r"파일럿|pilot|스핏파이어|어린왕자"),
            ("포르토피노", r"포르토피노|portofino"), ("아쿠아타이머", r"아쿠아\s?타이머|aquatimer"),
            ("인제니어", r"인제니어|ingenieur"), ("다빈치", r"다빈치|da\s?vinci")],
    "파네라이": [("섭머저블", r"섭머저블|서브머저블|submersible"), ("루미노르 두에", r"두에|due"),
               ("루미노르", r"루미노르|luminor|마리나"), ("라디오미르", r"라디오미르|radiomir")],
    "위블로": [("스피릿 오브 빅뱅", r"스피릿|스오빅|spirit"), ("빅뱅 유니코", r"유니코|unico"), ("빅뱅 인테그랄", r"인테그랄|integra"),
             ("빅뱅 (기타)", r"빅뱅|big\s?bang|에어로뱅"),
             ("클래식 퓨전 크로노", r"(클래식\s?퓨전|classic\s?fusion|에어로\s?퓨전).*(크로노|chrono)|에어로\s?퓨전"),
             ("클래식 퓨전", r"클래식\s?퓨전|classic\s?fusion")],
    "제니스": [("크로노마스터 스포츠", r"크로노마스터\s?스포츠|chronomaster\s?sport"), ("크로노마스터", r"크로노마스터|chronomaster"),
             ("데피", r"데피|defy"), ("엘프리메로", r"엘\s?프리메로|el\s?primero"), ("파일럿", r"파일럿|pilot"), ("엘리트", r"엘리트|elite")],
}
IWC_REF = {"3714": "포르투기저 크로노", "3716": "포르투기저 크로노",
           "5001": "포르투기저 7데이즈 (부엉이)", "5007": "포르투기저 7데이즈 (부엉이)", "3583": "포르투기저 오토매틱 40",
           "5033": "포르투기저 퍼페추얼", "5034": "포르투기저 퍼페추얼", "3907": "포르투기저 요트클럽",
           "3777": "파일럿 크로노", "3878": "파일럿 크로노", "3717": "파일럿 크로노",
           "3241": "마크 12", "3253": "마크 15", "3255": "마크 16", "3265": "마크 17", "3270": "마크 18", "3282": "마크 20",
           "5009": "빅파일럿", "5010": "빅파일럿", "5002": "빅파일럿", "5004": "빅파일럿", "3293": "빅파일럿"}
MARK_NO = {"xii": 12, "xv": 15, "xvi": 16, "xvii": 17, "xviii": 18, "xx": 20}

# 시계 본품이 아닌 글
JUNK = re.compile(r"삽니다|구합니다|구매합니다|매입|스트랩만|시계줄|브레이슬릿만|박스만|보증서만|버클|용두|글라스|"
                  r"부품|공구|와인더|케이스만|쇼핑백|커스텀|레플|st급|미러급|오마주|모드|향수|안경|선글라스|지갑|반지|"
                  r"목걸이|네크리스|체인|팔찌|브레이슬릿\s?(18k|골드)|러브|가방|벨트|신발|볼펜|라이터|탁상|벽시계|카달로그|카탈로그", re.I)
SET_FULL = re.compile(r"풀\s?세트|풀\s?셋|풀\s?구성|풀박|풀팩", re.I)
NO_WARRANTY = re.compile(r"(보증서|개런티|게런티|워런티)\s?(는|은)?\s?(없|분실|x\b)|단품|시계만|본품만", re.I)
HAS_WARRANTY = re.compile(r"보증서|개런티|게런티|워런티|스탬핑|스템핑", re.I)
YEAR = re.compile(r"(?<!\d)(20[0-2]\d|[012]\d)\s?년\s?(\d{1,2}\s?월)?\s?(식|스탬핑|스템핑|구매|구입|보증|개런티|국내)?")


def _mark(text):
    m = re.search(r"(?:마크|mark)\s?(xviii|xvii|xvi|xv|xii|xx|\d\d)", text)
    if m:
        n = MARK_NO.get(m.group(1)) or int(m.group(1))
        if 11 <= n <= 20:
            return f"마크 {n}"
    for ref, n in (("3253", 15), ("3255", 16), ("3265", 17), ("3270", 18), ("3282", 20), ("3241", 12)):
        if re.search(r"iw\s?" + ref, text):
            return f"마크 {n}"
    return "마크 (번호 불명)"


def _pam(text):
    m = re.search(r"pam\s?[-_]?\s?0*(\d{3,4})(?!\d)", text)
    return f"PAM{int(m.group(1)):05d}" if m else None


def classify(title, body):
    t = (title or "").lower()
    head = t + "\n" + (body or "").lower()[:400]
    brand = next((b for b, rx in BRANDS.items() if re.search(rx, t)), None)
    if not brand:
        return None, None
    model = None
    for text in (t, head):
        for name, rx in MODELS[brand]:
            if re.search(rx, text):
                model = name
                break
        if model:
            break
    if brand == "튜더" and model and model.startswith("블랙베이") and not re.search(r"블랙\s?베이|블렉\s?베이|black\s?bay|bb\s?\d\d|bb\s?pro", t):
        # 제목에 블랙베이라는 말이 없으면 숫자·gmt 만으로 블랙베이로 보지 않는다 (레인저 36, 펠라고스 39 등)
        other = next((n for n, rx in MODELS[brand] if not n.startswith("블랙베이") and re.search(rx, t)), None)
        if other or not re.search(r"블랙\s?베이|black\s?bay", head):
            model = other
    if brand == "IWC":
        m = re.search(r"iw\s?-?\s?(\d{4})", head)      # 레퍼런스 앞 네 자리가 있으면 그것이 가장 정확하다
        if m and m.group(1) in IWC_REF:
            model = IWC_REF[m.group(1)]
        elif model == "마크":
            model = _mark(head)
    if brand == "파네라이":
        pam = _pam(head)
        model = f"{pam} ({model or '계열 불명'})" if pam else f"PAM 번호 없음 ({model or '계열 불명'})"
    return brand, model or "(모델 미분류)"


GOLD = r"(로즈|옐로우|옐로|핑크|화이트|킹|세드나|문샤인|에버로즈)\s?골드|(?<![a-z])(rg|yg|pg|wg)(?![a-z])|18\s?k|750"
NOT_METAL = r"(핸즈|인덱스|다이얼|다이알|컬러|색상|색|판|용두|도금|plated)"


def material(title, body):
    """스틸 / 콤비 / 금통 / 티타늄 / 세라믹 / 브론즈 / 카본 / 도금. 제목을 먼저 보고, 없으면 본문 앞부분의 분명한 말만 본다."""
    t = (title or "").lower()
    head = (body or "").lower()[:300]
    for text in (t, head):
        if re.search(r"도금|버메일|vermeil|gold\s?plated|골드\s?필드", text):
            return "도금"
        if re.search(r"콤비|투톤|two\s?tone|s\s?&\s?g|스틸\s?골드|골드\s?스틸|하프\s?골드|반금", text):
            return "콤비"
        if re.search(r"금통|통금|솔리드\s?골드|풀\s?골드|순금", text):
            return "금통"
    g = re.search("(" + GOLD + r")\s?" + "(?!" + NOT_METAL + ")", t)
    if g and not re.search("(" + GOLD + r")\s?" + NOT_METAL, t):
        if re.search(r"베젤|스틸|티타늄|세라믹", t):
            return "콤비"
        return "금통"
    for text in (t, head):
        for name, rx in (("브론즈", r"브론즈|bronze"), ("카본", r"카본|carbon"), ("세라믹", r"세라믹|ceramic"),
                         ("티타늄", r"티타늄|titanium|티탄")):
            if re.search(rx, text):
                return name
    return "스틸"


def size(title, body):
    """케이스 크기. mm 가 없으면 까르띠에식 스몰/미디움/라지/XL."""
    t = (title or "").lower()
    for text in (t, (body or "").lower()[:300]):
        m = re.search(r"(?<![\d.])(2[4-9]|3\d|4[0-8])(\.5)?\s?(mm|미리|밀리|m\b)", text)
        if m:
            return m.group(1) + (m.group(2) or "") + "mm"
        for name, rx in (("XL", r"xl|엑스\s?라지|엑스트라\s?라지"), ("라지", r"라지|large|(?<![a-z])lm(?![a-z])"),
                         ("미디움", r"미디움|미듐|미디엄|medium|(?<![a-z])mm(?![a-z\d])"),
                         ("스몰", r"스몰|small|(?<![a-z])sm(?![a-z])"), ("미니", r"미니|mini")):
            if re.search(rx, text):
                return name
    return ""


def excluded(brand, model, title, body, sz=""):
    """여성용·쿼츠면 그 이유를, 아니면 "" 를 돌려준다. (사용자는 남성용 기계식만 거래한다)"""
    t, b = (title or "").lower(), (body or "").lower()[:400]
    auto = re.search(r"오토매틱|오토메틱|automatic|자동\s?(무브|시계)?|기계식|셀프\s?와인딩|수동|매뉴얼\s?와인딩|핸드\s?와인딩|칼리버|cal\.", t + " " + b)
    if re.search(r"쿼츠|쿼터|쿼쯔|quartz|건전지|배터리\s?(교체|교환|방전|갈)|전지\s?교체|솔라비트|solarbeat", t + " " + b) \
            and not re.search(r"쿼츠\s?(아님|아닙|x)|(not|non)[\s-]?quartz", t + " " + b):
        return "쿼츠"
    if brand == "까르띠에" and not auto and sz not in ("XL", "라지") and re.search(r"팬더|머스트|솔로|드모아젤", model):
        return "쿼츠"                       # 팬더·탱크 머스트·탱크 솔로는 큰 사이즈 일부만 기계식
    m = re.match(r"([\d.]+)mm", sz)
    mm = float(m.group(1)) if m else None
    if mm and mm >= 38:
        return ""
    if re.search(r"여성|여자|레이디|lady|ladies|우먼|women", t) or re.search(r"여성\s?용|여성\s?시계|레이디|lady|ladies", b):
        return "여성용"
    if re.search(r"(?<![a-z])sm(?![a-z])|스몰(?!\s?세컨)|small(?!\s?second)|미니|(?<![a-z])mini(?![a-z])", t) or sz in ("스몰", "미니") and "스몰세컨" not in t.replace(" ", ""):
        return "여성용"
    if brand == "까르띠에" and (re.search(r"드모아젤|베누아|팬더", model) or "발롱" in model and re.search(r"(?<!\d)(28|33)(?!\d)", t)):
        return "여성용"
    if mm and "탱크" not in model and mm < (35 if brand == "까르띠에" else 36):   # 탱크는 원래 작다. 산토스 미디움(35.1mm)은 남성도 찬다
        return "여성용"
    return ""


def package(title, body):
    s = (title or "") + "\n" + (body or "")
    if NO_WARRANTY.search(s):
        return "보증서 없음"
    if SET_FULL.search(s):
        return "풀세트"
    if HAS_WARRANTY.search(s):
        return "보증서 있음"
    return "불명"


def year(title, body):
    m = YEAR.search((title or "") + "\n" + (body or ""))
    if not m or not m.group(3) and not m.group(2):
        return None
    y = int(m.group(1))
    if y < 100:
        y += 2000
    return y if 1990 <= y <= 2026 else None
