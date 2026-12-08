"""한국어 자막을 '말 덩어리'대로 자르기.
문장 → (쉼표·연결어미에서) 끊기 좋은 곳을 점수로 매기고, 한 줄 7~14자를 목표로 최적 분할(DP)."""
import re

GOOD_END = ("고", "며", "서", "지만", "는데", "은데", "인데", "니까", "으니", "면", "도록", "려고", "다가", "듯이",
            "은", "는", "이", "가", "을", "를", "에", "에서", "에게", "께", "로", "으로", "와", "과", "도", "만",
            "부터", "까지", "처럼", "보다", "에는", "에도", "으로는", "로는")
DETERMINERS = {"세", "두", "한", "네", "여러", "이", "그", "저", "몇", "모든", "각", "어느", "무려", "약", "단", "딱", "바로",
               "아주", "정말", "진짜", "가장", "더", "덜", "꽤", "너무", "매우", "다른", "같은", "새", "옛", "첫"}
DEPENDENT = ("데", "아니라", "아닌", "아니다", "아닙니다", "아니었습니다", "아니에요", "아니었을", "수", "것", "거", "거예요", "겁니다", "건", "게", "때", "적", "줄", "뿐", "만큼", "정도", "때문", "때문에",
             "때문입니다", "있습니다", "없습니다", "있어요", "없어요", "있죠", "없죠", "있었습니다", "했습니다", "됩니다",
             "해드릴게요", "드릴게요", "봅니다", "보세요", "싶은", "않았습니다", "않습니다", "않아요", "같습니다", "같아요")


def _clean(w):
    return w.strip(",.?!\"'“”‘’…")


ADJ = ("많은", "작은", "적은", "높은", "낮은", "좋은", "깊은", "넓은", "짧은", "긴", "큰", "같은", "놀라운", "새로운",
       "어려운", "무거운", "가벼운", "오래된", "유명한", "이상한", "특별한", "진짜인", "엄청난", "거대한", "작디작은")
VERB_STEM_END = set("하되있없리기돋오가보주지치르우추먹받쓰살알모남만섬던운된짓내나키시히")


def is_adnominal(w):
    """'다스리는', '많은', '돋는', '오래된' 같은 꾸밈말(뒤 명사와 붙어야 함)"""
    w = _clean(w)
    if w in ADJ or w.endswith(("던", "된", "운", "할", "될", "을까")):
        return True
    if len(w) >= 2 and w.endswith("은") and w[-2] in set("잡받먹찾읽넓많높좋깊짧작적같낮얻닫믿씻웃앉않묻심겪"):
        return True  # '자리 잡은', '겪은'
    return len(w) >= 2 and w.endswith("는") and w[-2] in VERB_STEM_END


def break_cost(prev_word, next_word):
    """prev_word 뒤에서 끊을 때의 비용 (낮을수록 자연스러움)"""
    p, n = prev_word, _clean(next_word) if next_word else ""
    if p.endswith((".", "?", "!")):
        return -6
    if p.endswith(","):
        return -7
    pc = _clean(p)
    cost = 2.0
    if pc in DETERMINERS or pc.endswith("의") or is_adnominal(pc):
        cost = 9  # '세 / 신하', '고조선의 / 왕', '많은 / 학자들'
    elif n and is_adnominal(n) and len(n) <= 3:
        cost = 7  # '소름 / 돋는 건' 처럼 주어와 짧은 꾸밈말 사이
    elif n.startswith(("아니", "아닌", "아닙")):
        cost = 12  # '~이 / 아니라' 는 절대 분리 금지
    elif n and (n in DEPENDENT or any(n.startswith(d) and len(n) <= len(d) + 2 for d in ("수", "것", "거", "때", "뿐", "만큼"))):
        cost = 11  # '살 / 수 있습니다', '다스린 / 시간일 수'
    elif pc.endswith(("와", "과")) and len(pc) <= 3:
        cost = 4  # '곰과 / 호랑이' 같은 짧은 나열은 붙여서
    elif pc.endswith(GOOD_END):
        cost = 0
    return cost


def split_sentence(words, target=10, hard_max=16, min_len=5):
    """words: [(text, ...)] 한 문장. 최적 분할 인덱스 목록을 돌려줌"""
    n = len(words)
    L = [len(_clean(w[0])) for w in words]
    INF = float("inf")
    best = [INF] * (n + 1); back = [0] * (n + 1); best[0] = 0
    for j in range(1, n + 1):
        for i in range(j - 1, -1, -1):
            seg = sum(L[i:j]) + (j - i - 1)
            if seg > hard_max and j - i > 1:
                break
            c = (seg - target) ** 2 / 6
            if seg < min_len:
                c += 12 if j == n or i == 0 else 6  # 한 단어짜리 자투리 줄 방지
            if j < n:
                c += break_cost(words[j - 1][0], words[j][0])
            if best[i] + c < best[j]:
                best[j], back[j] = best[i] + c, i
    cuts, j = [], n
    while j > 0:
        cuts.append((back[j], j)); j = back[j]
    return cuts[::-1]


def group(words):
    """전체 단어 목록 → 자막 덩어리 목록(단어 묶음)"""
    out, sent = [], []
    for w in words:
        sent.append(w)
        if w[0].endswith((".", "?", "!")):
            out += [sent[a:b] for a, b in split_sentence(sent)]; sent = []
    if sent:
        out += [sent[a:b] for a, b in split_sentence(sent)]
    return out


if __name__ == "__main__":
    tests = ["다음 편에서는 비, 바람, 구름을 다스리는 세 신하 이야기를 해드릴게요.",
             "그러니까 1,500년은, 여러 명의 단군이 대를 이어 다스린 시간일 수 있습니다.",
             "곰을 섬기는 부족은, 환웅 부족과 손을 잡았고, 호랑이 부족은 연합에서 밀려났습니다.",
             "사람이 그렇게 오래 살 수는 없겠죠. 그래서 많은 학자들은 단군왕검을 한 사람의 이름이 아니라, 직함으로 봅니다.",
             "교과서엔 딱 한 줄 나오는데요, 진짜 이유는 따로 있어요.",
             "근데 진짜 소름 돋는 건 지금부터예요."]
    for t in tests:
        ws = [(w,) for w in t.split(" ")]
        print(" / ".join(" ".join(x[0] for x in g) for g in group(ws)))
