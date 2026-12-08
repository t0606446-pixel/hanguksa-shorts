"""자막 표시용: TTS용 한글 숫자(천오백 년, 기원전 이천삼백삼십삼 년, 천구백여덟 살)를 아라비아 숫자로."""
import re

SINO = {"영": 0, "일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9}
UNIT = {"십": 10, "백": 100, "천": 1000}
BIG = {"만": 10_000, "억": 100_000_000}
NATIVE_TENS = {"열": 10, "스물": 20, "스무": 20, "서른": 30, "마흔": 40, "쉰": 50, "예순": 60, "일흔": 70, "여든": 80, "아흔": 90}
NATIVE_ONES = {"하나": 1, "한": 1, "둘": 2, "두": 2, "셋": 3, "세": 3, "넷": 4, "네": 4, "다섯": 5, "여섯": 6,
               "일곱": 7, "여덟": 8, "아홉": 9}
COUNTERS = ["년", "살", "세", "명", "개", "그루", "번", "배", "척", "리", "층", "월", "일", "편", "권", "만", "억",
            "미터", "킬로미터", "킬로", "톤", "가지", "곳", "채", "기", "점", "차", "회", "주", "시간", "분", "초", "퍼센트", "%"]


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
PAT = re.compile(r"(?<![가-힣])((?:기원전|서기)\s*)?([" + NUM_CHARS + r"]{1,12})\s?(" + "|".join(sorted(COUNTERS, key=len, reverse=True)) + r")")


JOIN_MAN = re.compile(r"(?<![가-힣])((?:[일이삼사오육칠팔구십백천]*)만)\s+([일이삼사오육칠팔구십백천]+)(?=\s?(?:" + "|".join(COUNTERS) + r"))")


def fmt(text):
    text = JOIN_MAN.sub(lambda m: m.group(1) + m.group(2), text)  # '만 삼천 개' → '만삼천 개'

    def rep(m):
        pre, word, cnt = m.group(1) or "", m.group(2), m.group(3)
        approx = ""
        n = parse_number(word)
        if n is None and word.endswith("여") and len(word) > 1:  # '삼백육십여 가지' → 360여 가지
            approx, word = "여", word[:-1]
            n = parse_number(word)
        if n is None:
            return m.group(0)
        has_sino = any(c in "일이삼사오육칠팔구십백천만억" for c in word) and parse_sino(word.rstrip("하나둘셋넷다섯여섯일곱여덟아홉")) is not None
        if n < 10 and not has_sino:
            return m.group(0)  # '한 명', '두 번' 같은 말은 그대로
        if len(word) == 1 and not (pre or cnt == "월"):
            return m.group(0)  # '이 세상', '일 년' 같은 한 글자는 오인 위험이 있어 그대로
        if cnt in ("만", "억"):
            return m.group(0)
        s = f"{n // 10000}만" if (n >= 10000 and n % 10000 == 0) else (f"{n}" if pre else f"{n:,}")
        if pre:
            s = f"{n}"
        return f"{pre}{s}{approx}{' ' if approx else ''}{cnt}"
    return PAT.sub(rep, text)


if __name__ == "__main__":
    for t in ["단군은 무려 천오백 년 동안", "천구백여덟 살까지 살았다고", "기원전 이천삼백삼십삼 년, 고조선",
              "기원전 백팔 년", "일연 스님이", "한 사람이 아니었을", "삼국유사에 따르면", "여러 명의 단군", "고구려 칠백 년",
              "열두 척의 배", "이사부가", "이 세상에", "오 일 만에", "사월 초파일", "오천 년 역사", "백제는 육백칠십팔 년 동안", "두 번", "스물세 살"]:
        print(t, "→", fmt(t))
