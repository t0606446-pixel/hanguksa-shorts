"""자막 표시용: TTS용 한글 숫자(천오백 년, 기원전 이천삼백삼십삼 년, 천구백여덟 살)를 아라비아 숫자로."""
import re

SINO = {"영": 0, "일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9}
UNIT = {"십": 10, "백": 100, "천": 1000}
BIG = {"만": 10_000, "억": 100_000_000}
NATIVE_TENS = {"열": 10, "스물": 20, "스무": 20, "서른": 30, "마흔": 40, "쉰": 50, "예순": 60, "일흔": 70, "여든": 80, "아흔": 90}
NATIVE_ONES = {"하나": 1, "한": 1, "둘": 2, "두": 2, "셋": 3, "세": 3, "넷": 4, "네": 4, "다섯": 5, "여섯": 6,
               "일곱": 7, "여덟": 8, "아홉": 9}
COUNTERS = ["년", "살", "세기", "세", "명", "개", "그루", "번", "배", "척", "리", "층", "월", "일", "편", "권", "만", "억",
            "센티미터", "센티", "밀리미터", "밀리", "킬로그램", "그램", "미터", "킬로미터", "마리", "기압", "바퀴", "칼로리", "와트", "볼트", "킬로", "톤", "가지", "곳",
            "채", "기", "점", "차", "회", "주", "시간", "분", "초", "퍼센트", "%", "칸", "원", "장", "줄", "쌍", "도", "대", "자", "보"]
# 한 글자 숫자('이', '삼', '백')라도 뒤에 이 단위가 오면 숫자로 바꿔도 안전한 것들
SAFE1 = {"기압", "칼로리", "와트", "볼트", "년", "세기", "층", "센티미터", "센티", "밀리미터", "밀리", "킬로그램", "그램", "미터", "킬로미터", "킬로", "톤",
         "퍼센트", "%", "초", "척", "리", "개", "명", "살", "권", "원", "칸"}
NATIVE_WORDS = sorted(list(NATIVE_ONES) + list(NATIVE_TENS), key=len, reverse=True)


def parse_sino(s):
    total, section, num = 0, 0, None
    i = 0
    while i < len(s):
        ch = s[i]
        if ch in SINO:
            if num is not None:
                return None
            num = SINO[ch]
        elif ch in UNIT:
            section += (num if num is not None else 1) * UNIT[ch]
            num = None
        elif ch in BIG:
            section += num or 0
            total += (section or 1) * BIG[ch]
            section, num = 0, None
        else:
            return None
        i += 1
    return total + section + (num or 0)


def parse_number(word):
    """'천구백여덟' → 1908, '천오백' → 1500, '스물셋' → 23. 숫자가 아니면 None."""
    native = 0
    rest = word
    for k, v in sorted(NATIVE_ONES.items(), key=lambda kv: -len(kv[0])):
        if rest.endswith(k) and len(k) >= 1:
            # '한','두','세','네'는 뒤에 단위가 바로 와야 하므로 단독 판단은 호출부에서
            native, rest = v, rest[: -len(k)]
            break
    for k, v in sorted(NATIVE_TENS.items(), key=lambda kv: -len(kv[0])):
        if rest.endswith(k):
            native += v
            rest = rest[: -len(k)]
            break
    if rest == "":
        return native if native else None
    sino = parse_sino(rest)
    if sino is None:
        return None
    return sino + native


NUM_CHARS = "영일이삼사오육칠팔구십백천만억열스무물서른마흔쉰예순일흔여든아흔하나한둘두셋세넷네다섯여섯곱덟홉"
PAT = re.compile(r"(?<![가-힣])((?:기원전|서기)\s*|제)?([" + NUM_CHARS + r"]{1,12})\s?(" + "|".join(sorted(COUNTERS, key=len, reverse=True)) + r")")
JOIN_MAN = re.compile(r"(?<![가-힣])((?:[일이삼사오육칠팔구십백천]*)[만억])\s+([일이삼사오육칠팔구십백천만]+)(?=\s?(?:" + "|".join(COUNTERS) + r"))")
MONTHS = {"일월": 1, "이월": 2, "삼월": 3, "사월": 4, "오월": 5, "유월": 6, "육월": 6, "칠월": 7, "팔월": 8, "구월": 9,
          "시월": 10, "십월": 10, "십일월": 11, "십이월": 12}
MONTH = re.compile(r"(?<![가-힣])(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")(?=\s|$|[,.!?]|에|부터|까지|의|초|말|달)")
DAY_AFTER = re.compile(r"\s?(만에|동안|간|째|뒤|후|전|내내|밤|이나|씩)")


def is_native(word):
    """'일곱', '스물셋', '서른' 처럼 순우리말 숫자만으로 된 말인지"""
    rest = word
    while rest:
        for k in NATIVE_WORDS:
            if rest.startswith(k):
                rest = rest[len(k):]
                break
        else:
            return False
    return True


def korean_big(n):
    """10만 이상은 '30만', '113만', '1억 2,000만' 처럼 한국식 큰 단위로"""
    eok, man, rest = n // 100_000_000, (n // 10_000) % 10_000, n % 10_000
    parts = []
    if eok:
        parts.append(f"{eok:,}억")
    if man:
        parts.append(f"{man:,}만")
    if rest:
        parts.append(f"{rest:,}")
    return " ".join(parts)


DEC = None


def _dec(m):
    a = parse_sino(m.group(1)) if m.group(1) != "영" else 0
    if a is None:
        return m.group(0)
    frac = "".join(str(SINO[c]) for c in m.group(2))
    return f"{a}.{frac}{m.group(3)}"


def fmt(text):
    global DEC
    if DEC is None:  # '영점 삼 밀리미터' → '0.3밀리미터'
        DEC = re.compile(r"(?<![가-힣])([영일이삼사오육칠팔구십백천]+)\s?점\s?([영일이삼사오육칠팔구]{1,3})\s?("
                         + "|".join(sorted(COUNTERS, key=len, reverse=True)) + r")")
    text = DEC.sub(_dec, text)
    text = JOIN_MAN.sub(lambda m: m.group(1) + m.group(2), text)  # '만 삼천 개' → '만삼천 개'

    text = MONTH.sub(lambda m: f"{MONTHS[m.group(1)]}월", text)  # '시월' → '10월' ('구월산'은 그대로)

    def rep(m):
        pre, word, cnt = m.group(1) or "", m.group(2), m.group(3)
        if pre == "제" and len(word) == 1 and not m.group(0)[2:3].isspace():
            return m.group(0)  # '제사장', '제일' 같은 낱말은 그대로
        approx = ""
        n = parse_number(word)
        if n is None and word.endswith("여") and len(word) > 1:  # '삼백육십여 가지' → 360여 가지
            approx, word = "여", word[:-1]
            n = parse_number(word)
        if n is None:
            return m.group(0)
        native = is_native(word)
        if native and (n <= 10 or cnt in ("번", "배", "가지", "시간", "자", "보", "대", "도", "장", "줄")):
            return m.group(0)  # '두 번', '열 배', '다섯 가지', '열 시간'은 말 그대로가 자연스러움
        if cnt in ("만", "억"):
            return m.group(0)
        after = m.string[m.end():m.end() + 6]
        if after.startswith("째") or after.startswith(" 째"):
            return m.group(0)  # '여덟 번째', '열두 번째' 같은 서수
        if len(word) == 1 and not native and not pre and not m.group(0)[1:2].isspace():
            return m.group(0)  # 띄어 쓰지 않은 한 글자('오리', '구리', '사기', '만세')는 숫자가 아니라 낱말
        if cnt == "리" and after.startswith(" 길"):
            return m.group(0)  # '천 리 길' 관용 표현
        if len(word) == 1 and not native and not pre:
            before = m.string[max(0, m.start() - 3):m.start()]
            ok = cnt in SAFE1
            if cnt == "일":
                ok = bool(re.search(r"\d월\s?$", before)) or bool(DAY_AFTER.match(after))
            if cnt in ("층", "대", "도", "장", "줄"):
                ok = cnt == "층"
            if word in "이사" and cnt in ("리", "개", "명", "원", "칸", "권", "살", "척"):
                ok = False  # '이 리', '사 명' 같은 건 '이(this)·사(四/死)' 오인 방지
            if not ok:
                return m.group(0)
        if pre.strip() in ("기원전", "서기") or cnt in ("세기",) or (cnt == "년" and n < 10000 and pre):
            s = f"{n}"
        elif n >= 100_000:
            s = korean_big(n)
        elif n >= 10_000 and n % 10_000 == 0:
            s = f"{n // 10_000}만"
        else:
            s = f"{n:,}"
        sp = " " if (approx or s.endswith(("만", "억"))) else ""
        return f"{pre}{s}{approx}{sp}{cnt}"
    return PAT.sub(rep, text)


if __name__ == "__main__":
    for t in ["단군은 무려 천오백 년 동안", "천구백여덟 살까지 살았다고", "기원전 이천삼백삼십삼 년, 고조선",
              "기원전 백팔 년", "일연 스님이", "한 사람이 아니었을", "삼국유사에 따르면", "여러 명의 단군", "고구려 칠백 년",
              "열두 척의 배", "이사부가", "이 세상에", "오 일 만에", "사월 초파일", "오천 년 역사", "백제는 육백칠십팔 년 동안", "두 번", "스물세 살"]:
        print(t, "→", fmt(t))
