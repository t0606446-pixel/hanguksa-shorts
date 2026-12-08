"""대본 + 이미지 + 내레이션 → 1080x1920 쇼츠 mp4.
화면: 천천히 줌·패닝되는 장면 그림, 위쪽 큰 키워드, 가운데 굵은 자막(말하는 타이밍에 맞춰 2~3어절씩)."""
import json, math, os, pathlib, re, subprocess, wave
import numpy as np
from numfmt import fmt as numfmt, PAT as NUMPAT
from linebreak import group as linebreak_group
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
XFADE = 0.30
ROOT = pathlib.Path(__file__).parent
PLATFORM = "shorts"  # "reels"면 구독 대신 팔로우 버튼
TITLE_BAND = True  # 상단 검은 띠 고정 제목
try:
    BGM_STYLE = json.loads((pathlib.Path(__file__).parent / "config.json").read_text(encoding="utf-8")).get("bgm", "bright")
except Exception:
    BGM_STYLE = "bright"
HOST_MASCOT = False  # 고인돌이(마스코트) 사용 안 함


FONT_DIR = pathlib.Path(__file__).parent / "fonts"


def font(size, weight="black"):
    pre = {"black": "Pretendard-Black.otf", "extrabold": "Pretendard-ExtraBold.otf", "bold": "Pretendard-Bold.otf"}[weight]
    if (FONT_DIR / pre).exists():
        return ImageFont.truetype(str(FONT_DIR / pre), size)
    noto = "Black" if weight == "black" else "Bold"
    p = f"/usr/share/fonts/opentype/noto/NotoSansCJK-{noto}.ttc"
    if os.path.exists(p):
        return ImageFont.truetype(p, size, index=1)
    out = subprocess.run(["fc-match", "-f", "%{file}", f"Noto Sans CJK KR:{noto.lower()}"], capture_output=True, text=True).stdout
    return ImageFont.truetype(out, size, index=1)


# ── 타이밍 ─────────────────────────────────────────────
def full_text(script):
    text, offsets = "", []
    for sc in script["scenes"]:
        if text:
            text += " "
        offsets.append(len(text))
        text += sc["narration"]
    return text, offsets


def first_time(al, i):
    while i < len(al["chars"]) and al["chars"][i].strip() == "":
        i += 1
    return al["start"][min(i, len(al["start"]) - 1)]


def chunks(text, al, maxlen=9):
    """어절을 묶어 자막 덩어리 만들기. 반환: [(표시글자, 시작, 끝)]"""
    words, i = [], 0
    for w in text.split(" "):
        words.append((w, i, i + len(w)))
        i += len(w) + 1
    merged = []
    for w in words:  # '천오백' + '년' 처럼 숫자와 단위는 한 덩어리로 (자막에서 1,500년으로 보이게)
        if merged:
            p = merged[-1]
            both = p[0] + " " + w[0]
            if p[0] in ("기원전", "서기") or numfmt(both) != numfmt(p[0]) + " " + numfmt(w[0]):
                merged[-1] = (both, p[1], w[2]); continue
        merged.append(w)
    words = merged
    out = linebreak_group(words)  # 말 덩어리대로 자르기 (linebreak.py)
    res = []
    for k, c in enumerate(out):
        s = first_time(al, c[0][1])
        e = al["end"][min(c[-1][2] - 1, len(al["end"]) - 1)] + 0.12
        label = numfmt(" ".join(x[0] for x in c).rstrip(",."))
        wt = [first_time(al, x[1]) for x in c]
        res.append([label, s, e, wt])
    for k in range(len(res) - 1):  # 다음 자막 전까지 유지(빈틈 0.35초 이하면 메움)
        if res[k + 1][1] - res[k][2] < 0.35:
            res[k][2] = res[k + 1][1]
    return res


def sentence_caps(text, al, max_line=13):
    """모션그래픽용 자막: 문장 단위로 끊고, 숫자는 단위와 붙여서, 한 화면 두 줄씩.
    반환: [(줄 목록[[토큰...], ...], 시작, 끝)]"""
    from linebreak import split_sentence
    words, i = [], 0
    for w in text.split(" "):
        if w:
            words.append((w, i, i + len(w)))
        i += len(w) + 1
    merged = []
    NATIVE_NUM = ("한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열", "몇", "수십", "수백", "수천", "여러")
    for w in words:  # 숫자+단위 한 덩어리 ('사 기압' → '4기압', '다섯 개의'는 붙여서 같은 줄에)
        if merged:
            p = merged[-1]
            both = p[0] + " " + w[0]
            if numfmt(both) != numfmt(p[0]) + " " + numfmt(w[0]) or p[0] in NATIVE_NUM:
                merged[-1] = (both, p[1], w[2]); continue
        merged.append(w)
    sents, cur = [], []
    for w in merged:
        cur.append(w)
        if w[0].rstrip()[-1:] in (".", "?", "!"):
            sents.append(cur); cur = []
    if cur:
        sents.append(cur)
    out = []
    for s in sents:
        disp = [numfmt(w[0]).rstrip(".") for w in s]
        lens = [(d,) for d in disp]
        total = sum(len(d) for d in disp) + len(disp) - 1
        if total <= max_line:
            lines = [list(range(len(s)))]
        else:
            cuts = split_sentence(lens, target=min(max_line, max(6, total / max(2, round(total / max_line + 0.49)))), hard_max=max_line + 3, min_len=3)
            lines = [list(range(a, b)) for a, b in cuts]
        for k in range(0, len(lines), 2):
            grp = lines[k:k + 2]
            idx = [j for ln in grp for j in ln]
            st = first_time(al, s[idx[0]][1])
            en = al["end"][min(s[idx[-1]][2] - 1, len(al["end"]) - 1)] + 0.15
            out.append(([[disp[j] for j in ln] for ln in grp], st, en))
    for k in range(len(out) - 1):
        if out[k + 1][1] - out[k][2] < 0.45:
            out[k] = (out[k][0], out[k][1], out[k + 1][1])
    return out


def mg_caption2(lines, hl_words):
    """두 줄 자막: 흰 글씨, 강조어만 파랑, 줄 간격 고정, 가운데 정렬"""
    f = font(74, "black")
    flat = [t for ln in lines for t in ln]

    def is_hl(tok):
        core = tok.strip(",.?!~")
        if any(ch.isdigit() for ch in core):
            return True
        return any(w and len(w) >= 2 and w in core for w in hl_words)
    marks = [is_hl(t) for t in flat]
    digits = [k for k, t in enumerate(flat) if any(ch.isdigit() for ch in t)]
    cap_n = 1 if len(flat) <= 4 else 2  # 짧은 자막은 강조 1개만(전부 파래지지 않게)
    if sum(marks) > cap_n:  # 너무 많으면 숫자 우선, 그다음 긴 낱말 순
        order = digits + sorted([k for k in range(len(flat)) if marks[k] and k not in digits], key=lambda k: -len(flat[k]))
        keep = set(order[:cap_n])
        marks = [k in keep for k in range(len(flat))]
    if not any(marks) and flat:  # 강조가 하나도 없으면 가장 긴 낱말 하나
        j = max(range(len(flat)), key=lambda k: len(flat[k].strip(",.?!")))
        marks[j] = True
    LH = 96
    img = Image.new("RGBA", (W, LH * len(lines) + 30), (0, 0, 0, 0))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(img), ImageDraw.Draw(sh)
    k = 0
    for li, ln in enumerate(lines):
        txt = " ".join(ln)
        x = (W - f.getlength(txt)) / 2
        y = 10 + li * LH
        for ti, tok in enumerate(ln):
            col = (96, 146, 255, 255) if marks[k] else (255, 255, 255, 255)
            s_ = tok + (" " if ti < len(ln) - 1 else "")
            ds.text((x + 3, y + 5), s_, font=f, fill=(0, 0, 0, 200))
            d.text((x, y), s_, font=f, fill=col)
            x += f.getlength(s_)
            k += 1
    out = sh.filter(ImageFilter.GaussianBlur(6))
    out.alpha_composite(img)
    return out


def scene_timing(script, al, vdur):
    _, offsets = full_text(script)
    starts = [0.0] + [first_time(al, o) - 0.15 for o in offsets[1:]]
    total = max(vdur, al["end"][-1]) + 0.9
    ends = starts[1:] + [total]
    return starts, ends, total


class ClipReader:
    """AI 영상 클립을 1080x1920/30fps 프레임으로 차례대로 읽는다(필요한 만큼만)."""
    def __init__(self, path):
        vf = f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},fps={FPS}"
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(path), "-an", "-vf", vf,
                                   "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        self.k, self.last, self.done = -1, None, False

    def get(self, k):
        while self.k < k:
            buf = self.p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3:
                self.done = True
                return None  # 클립이 끝나면 그림 클로즈업 컷으로 넘어감
            self.last = Image.frombytes("RGB", (W, H), buf)
            self.k += 1
        return self.last


# ── 그래픽 조각 ────────────────────────────────────────
def text_sprite(txt, size, fill=(255, 255, 255, 255), stroke=10, shadow=14, maxw=W - 120):
    f = font(size)
    while True:
        bb = f.getbbox(txt, stroke_width=stroke)
        if bb[2] - bb[0] <= maxw or size < 40:
            break
        size -= 4; f = font(size)
    pad = shadow * 3 + stroke
    w, h = bb[2] - bb[0] + pad * 2, bb[3] - bb[1] + pad * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((pad - bb[0], pad - bb[1] + 6), txt, font=f, fill=(0, 0, 0, 170), stroke_width=stroke + 4, stroke_fill=(0, 0, 0, 170))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(shadow)))
    ImageDraw.Draw(img).text((pad - bb[0], pad - bb[1]), txt, font=f, fill=fill, stroke_width=stroke, stroke_fill=(15, 15, 15, 255))
    return img


def rich_sprite(parts, size, weight="extrabold", stroke=5, shadow=10, maxw=W - 140):
    """parts: [(글자, 색)] → 한 줄 스프라이트. 얇은 외곽선 + 부드러운 그림자."""
    txt = "".join(t for t, _ in parts)
    f = font(size, weight)
    while f.getlength(txt) > maxw and size > 40:
        size -= 3; f = font(size, weight)
    asc, desc = f.getmetrics()
    pad = shadow * 3 + stroke
    w, h = int(f.getlength(txt)) + pad * 2, asc + desc + pad * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((pad, pad + 5), txt, font=f, fill=(0, 0, 0, 200), stroke_width=stroke + 2, stroke_fill=(0, 0, 0, 200))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(shadow)))
    d = ImageDraw.Draw(img)
    x = pad
    for t, col in parts:
        d.text((x, pad), t, font=f, fill=col, stroke_width=stroke, stroke_fill=(20, 18, 16, 235))
        x += f.getlength(t)
    return img


WHITE, YELLOW = (255, 255, 255, 255), (255, 214, 0, 255)


RED = (255, 72, 72, 255)


def highlight(label, words, punch=()):
    """자막에서 키워드는 노랑, 어그로 단어(punch)는 빨강"""
    marks = []
    for wd, col in [(p, RED) for p in punch] + [(w, YELLOW) for w in words]:
        wd = wd.strip()
        if wd and wd in label:
            i = label.index(wd)
            if all(i >= e or i + len(wd) <= s for s, e, _ in marks):
                marks.append((i, i + len(wd), col))
    if not marks:
        return [(label, WHITE)]
    marks.sort()
    parts, k = [], 0
    for s, e, col in marks:
        if s > k:
            parts.append((label[k:s], WHITE))
        parts.append((label[s:e], col)); k = e
    if k < len(label):
        parts.append((label[k:], WHITE))
    return parts


def pill_sprite(txt):
    f = font(34, "bold")
    bb = f.getbbox(txt)
    w, h = bb[2] - bb[0] + 48, 62
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=31, fill=(0, 0, 0, 120))
    d.text((24 - bb[0], (h - (bb[3] - bb[1])) / 2 - bb[1]), txt, font=f, fill=(255, 255, 255, 235))
    return img


def hud_sprite(main, sub):
    f1, f2 = font(44, "bold"), font(28, "bold")
    b1, b2 = f1.getbbox(main), (f2.getbbox(sub) if sub else (0, 0, 0, 0))
    w = max(b1[2] - b1[0], b2[2] - b2[0]) + 80
    h = 120 if sub else 76
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2 if not sub else 26, fill=(15, 15, 20, 150))
    d.text(((w - (b1[2] - b1[0])) / 2 - b1[0], (h if not sub else 62) / 2 - (b1[3] - b1[1]) / 2 - b1[1] + (0 if not sub else 4)), main, font=f1, fill=(255, 214, 140, 255))
    if sub:
        d.text(((w - (b2[2] - b2[0])) / 2 - b2[0], 76 - b2[1]), sub, font=f2, fill=(255, 255, 255, 170))
    return img


NUM_TOKEN = re.compile(r"\d[\d,]*")


def countup_label(label, u):
    """'1,908살' 같은 큰 숫자를 0부터 올라가게 (u: 0~1)"""
    def rep(m):
        tok = m.group(0)
        v = int(tok.replace(",", ""))
        if v < 100:
            return tok
        nxt = m.string[m.end():m.end() + 2]
        if nxt.startswith(("년", "세기", "월", "일", "대")) or m.string[max(0, m.start() - 4):m.start()].strip().endswith(("기원전", "서기")):
            return tok  # 연도·날짜는 숫자가 굴러가면 '376년 전'처럼 틀린 해로 보여서 고정
        cur = int(v * (1 - (1 - u) ** 3))
        return f"{cur:,}" if "," in tok else str(cur)
    return NUM_TOKEN.sub(rep, label)


def karaoke_parts(label, cur, words, punch):
    """지금 말하는 단어는 노랑, 어그로 단어는 빨강, 키워드는 노랑, 나머지 흰색"""
    toks = label.split(" ")
    base = highlight(label, words, punch)
    colmap = []  # 글자별 기본 색
    for t, col in base:
        colmap += [col] * len(t)
    parts, k = [], 0
    for i, tok in enumerate(toks):
        cols = colmap[k:k + len(tok)]
        k += len(tok) + 1
        if i == cur:
            cols = [c if c == RED else (255, 226, 60, 255) for c in cols]
        else:
            cols = [c if c in (RED, YELLOW) else (255, 255, 255, 235) for c in cols]
        # 같은 색끼리 묶기
        seg, segc = "", None
        for ch, c in zip(tok, cols):
            if c != segc and seg:
                parts.append((seg, segc)); seg = ""
            seg += ch; segc = c
        if seg:
            parts.append((seg, segc))
        if i < len(toks) - 1:
            parts.append((" ", WHITE))
    return parts


BLUE = (96, 146, 255, 255)


def _stage():
    try:
        return json.loads((ROOT / "config.json").read_text(encoding="utf-8")).get("stage", "lab")
    except Exception:
        return "lab"


def mg_caption(l1, l2, words, punch):
    """흰 글씨 두 줄, 핵심 단어·강조어만 파랑. 그림자만 살짝(어두운 배경용)"""
    parts = []
    for ln in (l1, l2):
        if not ln:
            continue
        hp = highlight(ln, words, punch)
        cols = [(t, BLUE if c in (RED, YELLOW) else (255, 255, 255, 255)) for t, c in hp]
        parts.append(rich_sprite(cols, 76, "black", stroke=0, shadow=12, maxw=W - 120))
    h = sum(p.height for p in parts) - 22 * (len(parts) - 1)
    img = Image.new("RGBA", (W, max(1, h)), (0, 0, 0, 0))
    y = 0
    for p in parts:
        img.alpha_composite(p, ((W - p.width) // 2, y)); y += p.height - 22
    return img


def wrap_title(lines):
    """상단 제목을 말 덩어리대로 2줄(길면 3줄)로 다시 줄바꿈. 한 줄 최대 약 10자."""
    from linebreak import split_sentence
    words = [(w,) for w in " ".join(lines).split()]
    total = sum(len(w[0]) for w in words) + len(words) - 1
    if total <= 10:
        return [" ".join(w[0] for w in words)]
    target = total / 2 if total <= 20 else total / 3
    cuts = split_sentence(words, target=max(4, target), hard_max=11, min_len=3)
    return [" ".join(w[0] for w in words[a:b]) for a, b in cuts]


def title_sprite(lines, hud=None):
    """상단 고정 제목(흰/노랑 번갈아) + 그 아래 시간·장소 한 줄"""
    lines = wrap_title(lines)
    cols = [WHITE, YELLOW]
    if len(lines) == 2:
        cols = [WHITE, YELLOW]
    elif len(lines) >= 3:
        cols = [WHITE, YELLOW, YELLOW]
    parts = [rich_sprite([(t, cols[min(k, len(cols) - 1)])], 92, "black", stroke=6, shadow=12, maxw=W - 90) for k, t in enumerate(lines)]
    if hud:
        parts.append(rich_sprite([(hud, (255, 255, 255, 240))], 52, "extrabold", stroke=4, shadow=10))
    gap = [-70] * (len(lines) - 1) + ([-46] if hud else [])
    h = sum(p.height for p in parts) + sum(gap)
    img = Image.new("RGBA", (W, h), (0, 0, 0, 0))
    y = 0
    for k, p in enumerate(parts):
        img.alpha_composite(p, ((W - p.width) // 2, y))
        y += p.height + (gap[k] if k < len(gap) else 0)
    return img


BAND_H = 430  # 상단 검은 띠 높이


def band_sprite(lines, tag, accent, light=False, dark=False):
    """요즘 쇼츠 대세: 위쪽 검은 띠 + 2줄 제목(흰 줄 / 색 줄)이 영상 내내 고정"""
    from linebreak import split_sentence
    words = [(w,) for w in " ".join(lines).split()]
    total = sum(len(w[0]) for w in words) + len(words) - 1
    if len(lines) == 2 and all(len(x) <= 15 for x in lines):
        lines = list(lines)  # 대본이 준 두 줄을 그대로 (흰 줄 / 색 줄)
    elif total > 13 and len(words) > 1:
        cuts = split_sentence(words, target=max(4, total / 2), hard_max=14, min_len=3)
        lines = [" ".join(w[0] for w in words[a:b]) for a, b in cuts][:2]
        if len(cuts) > 2:
            lines = [lines[0], " ".join(w[0] for w in words[cuts[1][0]:])]
    else:
        lines = [" ".join(w[0] for w in words)]
    img = Image.new("RGBA", (W, BAND_H), (0, 0, 0, 0 if light else 255))
    d = ImageDraw.Draw(img)
    ft = font(38, "bold")
    if light:  # 검은 띠 없이 배경 위에 바로 (3D 모션그래픽용)
        ink, terra = ((255, 255, 255, 255), (96, 146, 255, 255)) if dark else ((58, 40, 26, 255), (212, 106, 66, 255))
        tw = ft.getlength(tag)
        d.rounded_rectangle((40, 34, 40 + tw + 44, 34 + 58), radius=29, fill=terra)
        d.text((62, 40), tag, font=ft, fill=(252, 246, 234, 255))
        accent = terra
    else:
        d.text((48, 40), "● " + tag, font=ft, fill=(200, 200, 200, 255))
    cols = ([(255, 255, 255, 255) if dark else (58, 40, 26, 255), accent] if light else [WHITE, accent]) if len(lines) == 2 else [accent]
    sps = [rich_sprite([(t, cols[k])], 96, "black", stroke=0, shadow=0, maxw=W - 70) for k, t in enumerate(lines)]
    h = sum(s.height for s in sps) + 14 * (len(sps) - 1)
    y = 105 + (BAND_H - 105 - 25 - h) // 2
    for s in sps:
        img.alpha_composite(s, ((W - s.width) // 2, y))
        y += s.height + 14
    return img


def _pill(txt, bg, fg, scale=1.0, icon=None):
    f = font(int(60 * scale), "black")
    tw = int(f.getlength(txt))
    h = int(116 * scale)
    iw = int(h * 0.55) if icon else 0
    w = tw + int(92 * scale) + (iw + int(14 * scale) if icon else 0)
    pad = 24
    sp = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", sp.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((pad, pad + 6, pad + w, pad + 6 + h), radius=h // 2, fill=(0, 0, 0, 130))
    sp.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    d = ImageDraw.Draw(sp)
    d.rounded_rectangle((pad, pad, pad + w, pad + h), radius=h // 2, fill=bg)
    x = pad + int(46 * scale)
    if icon in ("thumb", "heart"):  # 하트 (2026년 유튜브·릴스 공통 좋아요 아이콘)
        cx, cy, s = x + iw / 2, pad + h / 2, iw / 2
        d.ellipse((cx - s, cy - s * 0.75, cx + s * 0.05, cy + s * 0.25), fill=fg)
        d.ellipse((cx - s * 0.05, cy - s * 0.75, cx + s, cy + s * 0.25), fill=fg)
        d.polygon([(cx - s * 0.97, cy - s * 0.1), (cx + s * 0.97, cy - s * 0.1), (cx, cy + s * 0.95)], fill=fg)
        x += iw + int(14 * scale)
    elif icon == "bell":
        cx, cy, s = x + iw / 2, pad + h / 2, iw / 2
        d.pieslice((cx - s * 0.8, cy - s, cx + s * 0.8, cy + s * 0.9), 180, 360, fill=fg)
        d.rectangle((cx - s * 0.8, cy - s * 0.05, cx + s * 0.8, cy + s * 0.55), fill=fg)
        d.rectangle((cx - s, cy + s * 0.5, cx + s, cy + s * 0.7), fill=fg)
        d.ellipse((cx - s * 0.22, cy + s * 0.7, cx + s * 0.22, cy + s * 1.05), fill=fg)
        x += iw + int(14 * scale)
    asc, desc = f.getmetrics()
    d.text((x, pad + (h - asc - desc) / 2 - 2), txt, font=f, fill=fg)
    return sp


def _ease_back(u):
    u = min(1.0, max(0.0, u)); c = 1.70158
    return 1 + (c + 1) * (u - 1) ** 3 + c * (u - 1) ** 2


def cta_frame(img, lt, L, y=1470):
    """좋아요·구독 버튼 애니메이션: 튀어나옴 → 손가락이 좋아요 꾹 → 구독 꾹(구독중+종) → 사라짐"""
    like_on, sub_on = lt >= 0.85, lt >= 1.55
    press_like = 0.9 if 0.72 <= lt < 0.85 else (1.08 if 0.85 <= lt < 1.0 else 1.0)
    press_sub = 0.9 if 1.42 <= lt < 1.55 else (1.08 if 1.55 <= lt < 1.7 else 1.0)
    like = _pill("좋아요", (255, 48, 88, 255) if like_on else (255, 255, 255, 250),
                 (255, 255, 255, 255) if like_on else (20, 20, 20, 255), press_like, "heart")
    if PLATFORM == "reels":
        sub = _pill("팔로잉" if sub_on else "팔로우", (60, 60, 64, 245) if sub_on else (0, 149, 246, 255),
                    (255, 255, 255, 255), press_sub, None)
    else:
        sub = _pill("구독중" if sub_on else "구독", (60, 60, 64, 245) if sub_on else (230, 33, 23, 255),
                    (255, 255, 255, 255), press_sub, "bell" if sub_on else None)
    if sub_on and lt < 2.2:  # 종 흔들기
        sub = sub.rotate(6 * math.sin((lt - 1.55) * 30) * (1 - (lt - 1.55) / 0.65), resample=Image.BICUBIC)
    pop = _ease_back(lt / 0.3)
    alpha = min(1.0, lt / 0.12, max(0.0, (L - lt) / 0.25))
    gap = -10
    group = Image.new("RGBA", (like.width + sub.width + gap, max(like.height, sub.height)), (0, 0, 0, 0))
    group.alpha_composite(like, (0, (group.height - like.height) // 2))
    group.alpha_composite(sub, (like.width + gap, (group.height - sub.height) // 2))
    if pop != 1:
        group = group.resize((max(1, int(group.width * pop)), max(1, int(group.height * pop))), Image.BICUBIC)
    gx, gy = (W - group.width) // 2, y - group.height // 2
    like_c = (gx + int(like.width * pop / 2), y)
    sub_c = (gx + int((like.width + gap + sub.width / 2) * pop), y)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.alpha_composite(group, (gx, gy))
    d = ImageDraw.Draw(layer)

    def lerp(a, b, u):
        u = min(1, max(0, u)); u = u * u * (3 - 2 * u)
        return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
    start = (W * 0.82, y + 260)
    if 0.3 <= lt < 2.1:
        if lt < 0.75:
            p = lerp(start, (like_c[0] + 20, like_c[1] + 25), (lt - 0.3) / 0.45)
        elif lt < 1.1:
            p = (like_c[0] + 20, like_c[1] + 25)
        elif lt < 1.45:
            p = lerp((like_c[0] + 20, like_c[1] + 25), (sub_c[0] + 10, sub_c[1] + 25), (lt - 1.1) / 0.35)
        else:
            p = lerp((sub_c[0] + 10, sub_c[1] + 25), (W * 0.9, y + 300), (lt - 1.8) / 0.3) if lt > 1.8 else (sub_c[0] + 10, sub_c[1] + 25)
        for tap in (0.85, 1.55):
            u = (lt - tap) / 0.35
            if 0 <= u < 1:
                rr = 30 + 70 * u
                d.ellipse((p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr), outline=(255, 255, 255, int(200 * (1 - u))), width=6)
        r0 = 30 if (0.72 <= lt < 0.85 or 1.42 <= lt < 1.55) else 34
        d.ellipse((p[0] - r0 - 5, p[1] - r0 - 5, p[0] + r0 + 5, p[1] + r0 + 5), fill=(0, 0, 0, 90))
        d.ellipse((p[0] - r0, p[1] - r0, p[0] + r0, p[1] + r0), fill=(255, 255, 255, 235))
    if alpha < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    img.alpha_composite(layer)


def prep_image(path):
    im = Image.open(path).convert("RGB")
    s = max(W / im.width, H / im.height) * 1.16
    return im.resize((math.ceil(im.width * s), math.ceil(im.height * s)), Image.LANCZOS)


def kenburns(im, t, kind):
    """t: 0..1. 원본(1.16배 확대본)에서 W×H 비율 창을 잘라온다."""
    iw, ih = im.size
    base_w, base_h = iw / 1.16, ih / 1.16
    if kind == 0:   z, dx, dy = 1.0 + 0.10 * t, 0.0, -0.02 * t          # 천천히 다가감
    elif kind == 1: z, dx, dy = 1.10 - 0.10 * t, 0.0, 0.0                # 천천히 물러남
    elif kind == 2: z, dx, dy = 1.06, 0.0, 0.05 - 0.10 * t               # 아래→위
    else:           z, dx, dy = 1.06, -0.05 + 0.10 * t, 0.0              # 좌→우
    cw, ch = base_w / z, base_h / z
    cx = iw / 2 + dx * base_w
    cy = ih / 2 + dy * base_h
    cx = min(max(cx, cw / 2), iw - cw / 2)
    cy = min(max(cy, ch / 2), ih - ch / 2)
    box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
    return im.transform((W, H), Image.EXTENT, box, Image.BICUBIC)


def kenburns_close(im, t, kind):
    """같은 그림의 가운데를 1.35배 당겨서 다른 컷처럼"""
    iw, ih = im.size
    base_w, base_h = iw / 1.16, ih / 1.16
    z = 1.35 + 0.06 * t
    dx = (-0.03 + 0.06 * t) if kind % 2 else (0.03 - 0.06 * t)
    cw, ch = base_w / z, base_h / z
    cx = min(max(iw / 2 + dx * base_w, cw / 2), iw - cw / 2)
    cy = min(max(ih * 0.56, ch / 2), ih - ch / 2)  # 인물이 있는 아래쪽 중심
    return im.transform((W, H), Image.EXTENT, (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2), Image.BICUBIC)


# ── 오디오 ─────────────────────────────────────────────
SR = 44100


def read_wav(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def pluck(freq, dur, amp=0.25):
    t = np.arange(int(dur * SR)) / SR
    s = np.zeros_like(t)
    for k, a in [(1, 1.0), (2, 0.5), (3, 0.28), (4, 0.15), (5, 0.08)]:
        s += a * np.sin(2 * np.pi * freq * k * 1.002 ** k * t) * np.exp(-t * (2.2 + k * 1.4))
    s *= np.minimum(1, t / 0.004)
    # 가야금처럼 살짝 끌어올리는 농현
    return amp * s


def bgm(total, seed):
    rng = np.random.default_rng(seed)
    n = int(total * SR)
    out = np.zeros(n, dtype=np.float64)
    t = np.arange(n) / SR
    # 낮은 지속음 + 천천히 숨쉬는 바람
    out += 0.06 * np.sin(2 * np.pi * 55 * t) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.07 * t))
    out += 0.04 * np.sin(2 * np.pi * 82.4 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.05 * t + 1))
    noise = rng.normal(0, 1, n)
    k = 400
    wind = np.convolve(noise, np.ones(k) / k, mode="same")
    out += 0.5 * wind * (0.5 + 0.5 * np.sin(2 * np.pi * 0.09 * t))
    # 5음 음계 뜯는 소리 (A C D E G)
    scale = [220.0, 261.6, 293.7, 329.6, 392.0, 440.0, 523.3]
    beat = 60 / 68
    pos, idx = 0.4, 3
    while pos < total - 1.5:
        idx = int(np.clip(idx + rng.choice([-2, -1, -1, 0, 1, 1, 2]), 0, len(scale) - 1))
        note = pluck(scale[idx], 2.4, 0.16 if rng.random() > .3 else 0.1)
        a = int(pos * SR); b = min(n, a + len(note))
        out[a:b] += note[:b - a]
        pos += beat * rng.choice([1, 1, 2, 0.5, 1.5])
    return out


def whoosh(dur=0.6, seed=0):
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    x = rng.normal(0, 1, n)
    env = np.sin(np.linspace(0, np.pi, n)) ** 2
    k = np.linspace(60, 6, n).astype(int)
    sm = np.convolve(x, np.ones(30) / 30, mode="same")
    return 0.12 * sm * env


def _add(out, sig, t):
    a = int(max(0, t) * SR); b = min(len(out), a + len(sig))
    if b > a:
        out[a:b] += sig[:b - a]


def sfx_pop():
    tt = np.arange(int(0.12 * SR)) / SR
    return 0.22 * np.sin(2 * np.pi * (900 + 2500 * tt) * tt) * np.exp(-tt * 40)


def sfx_ding():
    tt = np.arange(int(0.5 * SR)) / SR
    return 0.16 * (np.sin(2 * np.pi * 1568 * tt) + 0.5 * np.sin(2 * np.pi * 2349 * tt)) * np.exp(-tt * 8)


def sfx_riser(d=1.2, seed=1):
    rng = np.random.default_rng(seed)
    n = int(d * SR); tt = np.arange(n) / SR
    noise = np.convolve(rng.normal(0, 1, n), np.ones(8) / 8, mode="same")
    return 0.10 * noise * (tt / d) ** 2 + 0.06 * np.sin(2 * np.pi * (200 + 600 * (tt / d) ** 2) * tt) * (tt / d)


def sfx_impact():
    tt = np.arange(int(1.0 * SR)) / SR
    return 0.6 * np.sin(2 * np.pi * (55 - 20 * tt) * tt) * np.exp(-tt * 4)


def drum_pulse(d, bpm=100):
    out = np.zeros(int(d * SR)); beat = 60 / bpm
    tt = np.arange(int(0.25 * SR)) / SR
    kick = 0.32 * np.sin(2 * np.pi * (90 - 50 * tt) * tt) * np.exp(-tt * 18)
    k = 0.0
    while k < d - 0.25:
        _add(out, kick * (0.6 + 0.4 * k / max(d, 0.1)), k); k += beat
    return out


def loudnorm(wav, target=-14.0):
    """쇼츠 표준 음량(-14 LUFS)으로 맞춤. 다른 쇼츠보다 소리가 작으면 바로 넘겨짐"""
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af",
                              f"loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        j = json.loads(out[out.rindex("{"):out.rindex("}") + 1])
        dst = wav.with_name(wav.stem + ".norm.wav")
        af = (f"loudnorm=I={target}:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
              f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-af", af, "-ar", str(SR), str(dst)], check=True)
        wav.unlink()
        return dst
    except Exception as e:
        print("  음량 맞추기 생략:", e)
        return wav


# ── 새 배경음악: 밝은 설명 영상 스타일 (마림바 + 피치카토 베이스 + 가벼운 비트) ──
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def hz(name, octave):
    return 440.0 * 2 ** ((NOTE[name] + 12 * (octave + 1) - 69) / 12)


def marimba(f, dur, amp=0.2):
    t = np.arange(int(dur * SR)) / SR
    s = np.sin(2 * np.pi * f * t) * np.exp(-t * 7) + 0.35 * np.sin(2 * np.pi * f * 4.0 * t) * np.exp(-t * 22)
    s += 0.12 * np.sin(2 * np.pi * f * 9.2 * t) * np.exp(-t * 40)
    return amp * s * np.minimum(1, t / 0.002)


def pizz_bass(f, dur, amp=0.32):
    t = np.arange(int(dur * SR)) / SR
    s = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t)
    return amp * s * np.exp(-t * 5) * np.minimum(1, t / 0.004)


def kick(amp=0.5):
    t = np.arange(int(0.25 * SR)) / SR
    return amp * np.sin(2 * np.pi * (55 + 90 * np.exp(-t * 30)) * t) * np.exp(-t * 14)


def shaker(rng, amp=0.05):
    n = int(0.07 * SR)
    x = rng.normal(0, 1, n)
    x = x - np.convolve(x, np.ones(6) / 6, mode="same")  # 고음만
    return amp * x * np.exp(-np.arange(n) / SR * 60)


def snap(rng, amp=0.12):
    n = int(0.12 * SR)
    x = rng.normal(0, 1, n) * np.exp(-np.arange(n) / SR * 35)
    return amp * (x - np.convolve(x, np.ones(3) / 3, mode="same"))


PROGS = [  # (근음, 화음 종류) 4마디 반복
    [("C", "M"), ("G", "M"), ("A", "m"), ("F", "M")],
    [("F", "M"), ("G", "M"), ("E", "m"), ("A", "m")],
    [("D", "m"), ("G", "M"), ("C", "M"), ("A", "m")],
    [("A", "m"), ("F", "M"), ("C", "M"), ("G", "M")],
]


def chord(root, kind):
    r = NOTE[root]
    third = 3 if kind == "m" else 4
    names = list(NOTE)
    return [names[(r + i) % 12] for i in (0, third, 7)]


def bgm_bright(total, seed, bpm=None):
    rng = np.random.default_rng(seed)
    n = int(total * SR) + SR
    out = np.zeros(n)
    bpm = bpm or [104, 108, 112, 100][seed % 4]
    beat = 60 / bpm
    prog = PROGS[seed % len(PROGS)]
    melody_pat = [[0, 2, 1, 2, 0, 1, 2, 1], [0, 1, 2, 1, 2, 1, 0, 1], [2, 1, 0, 1, 2, 2, 1, 0]][seed % 3]
    t, bar = 0.0, 0
    while t < total:
        root, kind = prog[bar % 4]
        notes = chord(root, kind)
        _add(out, pizz_bass(hz(root, 2), beat * 1.8), t)
        _add(out, pizz_bass(hz(root, 2), beat * 0.9, 0.22), t + beat * 2.5)
        for k in range(8):  # 8분음표 마림바 아르페지오
            nm = notes[melody_pat[k]]
            octv = 5 if melody_pat[k] < 2 or k % 4 == 3 else 4
            accent = 0.2 if k % 2 == 0 else 0.13
            _add(out, marimba(hz(nm, octv), beat * 0.9, accent), t + k * beat / 2)
        if bar % 4 == 3:  # 4마디마다 높은 벨 장식
            _add(out, marimba(hz(notes[0], 6), beat * 2, 0.1), t + beat * 3)
        for b in range(4):
            if bar >= 1:  # 첫 마디는 비트 없이 시작
                if b in (0, 2):
                    _add(out, kick(0.42), t + b * beat)
                if b in (1, 3):
                    _add(out, snap(rng, 0.10), t + b * beat)
            for h in range(2):
                _add(out, shaker(rng, 0.05 if h else 0.035), t + b * beat + h * beat / 2)
        t += 4 * beat
        bar += 1
    out = out[:int(total * SR)]
    out /= (np.abs(out).max() + 1e-9)
    return 0.35 * out


def bgm_file(total, seed):
    """저장소 맨 위에 bgm으로 시작하는 mp3/wav를 넣어 두면 그중 하나를 씀(유튜브 오디오 보관함 무료 곡 등)"""
    files = sorted(p for p in ROOT.glob("bgm*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg"))
    if not files:
        return None
    x = read_wav(files[seed % len(files)])
    n = int(total * SR)
    if len(x) < n:
        x = np.tile(x, n // max(1, len(x)) + 1)
    x = x[:n].astype(np.float64)
    x /= (np.abs(x).max() + 1e-9)
    return 0.35 * x


def carve_mid(x, db=-6.0):
    """배경음악에서 목소리가 사는 대역(350Hz~3.5kHz)을 살짝 깎아 목소리가 묻히지 않게"""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.ones_like(f)
    band = (f > 350) & (f < 3500)
    g[band] = 10 ** (db / 20)
    edge = 150  # 경계 부드럽게
    lo = (f > 350 - edge) & (f <= 350); g[lo] = np.linspace(1, 10 ** (db / 20), lo.sum())
    hi = (f >= 3500) & (f < 3500 + edge * 4); g[hi] = np.linspace(10 ** (db / 20), 1, hi.sum())
    return np.fft.irfft(X * g, n=len(x))


def envelope(x, attack=0.03, release=0.35):
    """말소리 크기 따라가기 (빨리 올라가고 천천히 내려감)"""
    a = np.exp(-1 / (attack * SR)); r = np.exp(-1 / (release * SR))
    rect = np.abs(x)
    # 10ms 블록으로 계산(속도)
    blk = int(0.01 * SR)
    m = rect[: len(rect) // blk * blk].reshape(-1, blk).mean(axis=1)
    env = np.zeros_like(m); prev = 0.0
    ka, kr = a ** blk, r ** blk
    for i, v in enumerate(m):
        k = ka if v > prev else kr
        prev = k * prev + (1 - k) * v
        env[i] = prev
    env = np.repeat(env, blk)
    return np.pad(env, (0, len(x) - len(env)), mode="edge")


def blend_sfx(obj, env, v_rms):
    """효과음을 목소리에 녹이기: 목소리 대역 살짝 비우고, 짧은 잔향, 말할 땐 작게·쉴 땐 또렷하게"""
    if not np.abs(obj).max():
        return obj
    x = carve_mid(obj, -5.0)
    ir_n = int(0.22 * SR)  # 아주 짧은 방 울림(같은 공간에서 난 소리처럼)
    ir = np.random.default_rng(1).normal(0, 1, ir_n) * np.exp(-np.arange(ir_n) / (0.05 * SR))
    ir /= np.abs(ir).sum()
    wet = np.convolve(x, ir)[: len(x)] * 6
    x = 0.85 * x + 0.15 * wet
    x = x * (v_rms / 0.1) * 0.6  # 목소리 크기에 비례한 고정 배율(소리 종류별 크기는 sfx.GAIN)
    g = 0.42 + 0.58 * (1 - env)  # 말하는 중엔 약 -7.5dB 더
    x = x * g
    lim = v_rms * 1.6  # 순간 크기가 목소리 봉우리보다 커지지 않게(부드러운 리미터)
    return lim * np.tanh(x / (lim + 1e-9))


def rms(x):
    return float(np.sqrt(np.mean(x ** 2)) + 1e-9)


def mix_audio(voice, total, boundaries, seed, bgm_db, events=None):
    n = int(total * SR)
    v = np.zeros(n); v[:min(n, len(voice))] = voice[:n]
    style = globals().get("BGM_STYLE", "bright")
    m = None
    if style == "none":
        m = np.zeros(n)
    elif style != "old":
        m = bgm_file(total, seed)
    if m is None:
        if style == "old":
            m = bgm(total, seed)
        else:
            # 말 빠르기에 맞춘 템포: 빠르게 말하면 비트도 조금 빠르게
            speech = np.abs(v) > 0.02
            talk_sec = max(1.0, speech.sum() / SR)
            m = bgm_bright(total, seed, bpm=int(np.clip(98 + talk_sec / total * 18, 100, 116)))
    m = m[:n] if len(m) >= n else np.pad(m, (0, n - len(m)))
    if np.abs(m).max() > 0:
        m = carve_mid(m)
    ev = events or {}
    fx = np.zeros(n)
    for t0 in ev.get("pops", []):
        _add(fx, sfx_pop(), t0)
    for t0 in ev.get("dings", []):
        _add(fx, sfx_ding(), t0)
    import sfx as _sfx
    obj = np.zeros(n)
    for t0, nm in ev.get("sfx", []):
        s_ = _sfx.get(nm)
        if s_ is not None:
            _add(obj, s_, t0)
    if ev.get("mid") is not None and ev.get("reveal") is not None and ev["reveal"] > ev["mid"]:
        _add(fx, drum_pulse(ev["reveal"] - ev["mid"]), ev["mid"])
        _add(fx, sfx_riser(min(1.2, ev["reveal"] - ev["mid"])), ev["reveal"] - min(1.2, ev["reveal"] - ev["mid"]))
        _add(fx, sfx_impact(), ev["reveal"])
    # 목소리 기준으로 음악 크기 맞추기: 말할 때는 목소리보다 18dB 작게, 쉴 때는 11dB 작게
    talk = v[np.abs(v) > 0.02]
    v_rms = rms(talk) if len(talk) else 0.1
    if np.abs(m).max() > 0:
        m = m / rms(m) * v_rms
    env = envelope(v)
    env = np.clip(env / (np.percentile(env[env > 0], 90) + 1e-9 if (env > 0).any() else 1), 0, 1)
    g_talk, g_gap = 10 ** (-18 / 20), 10 ** (-11 / 20)
    g = g_gap + (g_talk - g_gap) * env
    out = v * 1.0 + m * g + fx * (0.75 + 0.25 * (1 - env)) + blend_sfx(obj, env, v_rms)
    for i, b in enumerate(boundaries):
        w = whoosh(seed=seed + i)
        a = int(max(0, b - 0.3) * SR); e = min(n, a + len(w))
        out[a:e] += w[:e - a]
    tt = np.arange(int(0.7 * SR)) / SR  # 시작 '둥'
    boom = (0.06 if ev.get("sfx") else 0.55) * np.sin(2 * np.pi * (70 - 30 * tt) * tt) * np.exp(-tt * 7)
    out[:len(boom)] += boom[:n]
    fade = int(0.6 * SR)
    out[-fade:] *= np.linspace(1, 0, fade)
    peak = np.abs(out).max()
    if peak > 0.95:
        out *= 0.95 / peak
    return out.astype(np.float32)


def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


# ── 렌더 ──────────────────────────────────────────────
def render_reels(script, images, voice_wav, al, out_path, series_name, bgm_db, clips=None):
    """인스타 릴스용: 버튼만 '팔로우'로 바꾼 같은 영상"""
    global PLATFORM
    PLATFORM = "reels"
    try:
        return render(script, images, voice_wav, al, out_path, series_name, bgm_db, clips=clips)
    finally:
        PLATFORM = "shorts"


def render(script, images, voice_wav, al, out_path, series_name="한국사 한 컷", bgm_db=-24, only_frames=None, clips=None):
    text, offsets = full_text(script)
    voice = read_wav(voice_wav)
    vdur = len(voice) / SR
    starts, ends, total = scene_timing(script, al, vdur)
    clips = clips or [None] * len(images)
    readers = {}
    caps = chunks(text, al)

    MG = script.get("format") == "mg"  # 모션그래픽 방식: images 자리에 장면별 사물 그림 dict
    CAP_Y = 1470 if MG else 1330  # 모션그래픽은 아래쪽 가운데 두 줄 자막
    mg_caps = []
    if False:  # (예전 방식: 조각 두 개씩)
        k = 0
        while k < len(caps):
            l1, s0, e0, _ = caps[k]
            if k + 1 < len(caps) and caps[k + 1][1] - e0 < 0.6 and not l1.rstrip().endswith(("요", "다", "?", "!", ".", "죠", "까")):
                l2, _, e1, _ = caps[k + 1]
                mg_caps.append(((l1, l2), s0, e1)); k += 2
            else:
                mg_caps.append(((l1, ""), s0, e0)); k += 1
        for j in range(len(mg_caps) - 1):  # 다음 자막 나올 때까지 유지(깜빡임 방지)
            (ls, s0, e0) = mg_caps[j]
            mg_caps[j] = (ls, s0, max(e0, min(mg_caps[j + 1][1], e0 + 0.5)))
    ims = [None] * len(images) if MG else [prep_image(p) for p in images]
    kinds = [(script["ep"] + i) % 4 for i in range(len(ims))]
    words = [w for sc in script["scenes"] for w in str(sc.get("keyword") or "").replace("=", " ").split() if len(w) >= 2]
    punch = [numfmt(p) for p in script.get("punch_words", []) if p]
    cap_cache = {}
    cap_punch = {c[0]: any(p in c[0] for p in punch) for c in caps}
    if MG:  # 문장 단위 두 줄 자막
        hlw = list(punch) + words
        for sc_ in script["scenes"]:
            for kk in ("label", "detail"):
                hlw += [x for x in str(sc_.get(kk) or "").replace(":", " ").split() if len(x) >= 2 and x not in ("다음", "편", "vs", "보면")]
        sent = sentence_caps(text, al)

    def cap_sprite(label, cur):
        key = (label, cur)
        if key not in cap_cache:
            cap_cache[key] = rich_sprite(karaoke_parts(label, cur, words, punch), 72)
        return cap_cache[key]
    mascot = None
    mp = ROOT / "assets" / "mascot.png"
    if not mp.exists():
        mp = ROOT / "mascot.png"  # 깃허브 웹에서 폴더 업로드가 안 될 때: 맨 위에 올려도 됨
    if mp.exists() and HOST_MASCOT:
        mascot = Image.open(mp).convert("RGBA").resize((300, 300), Image.LANCZOS)
    host_m = mascot.resize((240, 240), Image.LANCZOS) if mascot is not None else None
    talk_spans = []  # 실제로 말하는 구간(내레이션 글자 시간)
    for a0, a1 in zip(al["start"], al["end"]):
        if talk_spans and a0 - talk_spans[-1][1] < 0.25:
            talk_spans[-1][1] = a1
        else:
            talk_spans.append([a0, a1])
    reacts = {3: "?!", 4: "헐…"}  # 중간 훅·반전 장면 시작에 마스코트 리액션
    title_lines = script.get("top_title") or [script["yt_title"][:14]]
    title0 = title_sprite([numfmt(x) for x in title_lines], numfmt(script["scenes"][0].get("hud") or script["era"]))
    accents = [(255, 222, 0, 255), (90, 255, 110, 255), (255, 90, 170, 255)]
    ep_no = int(script.get("ep", 0))
    band = band_sprite([numfmt(x) for x in title_lines], f"{series_name}  EP.{ep_no}", accents[ep_no % 2], light=MG, dark=MG and _stage() == "void") if TITLE_BAND else None
    src_sp = None
    if script.get("source"):
        src_sp = rich_sprite([(script["source"], (230, 230, 230, 200))], 36, "bold", stroke=3, shadow=6)
    next_sp = None
    if script.get("next_title"):
        f1, f2 = font(44, "bold"), font(64, "black")
        t1, t2 = f"EP.{ep_no + 1} 다음 편", numfmt(script["next_title"])
        bw = int(max(f1.getlength(t1), f2.getlength(t2))) + 110
        next_sp = Image.new("RGBA", (bw, 190), (0, 0, 0, 0))
        dn = ImageDraw.Draw(next_sp)
        dn.rounded_rectangle((0, 0, bw - 1, 189), radius=36, fill=(15, 15, 18, 230), outline=accents[ep_no % 2], width=5)
        dn.text((55, 22), t1, font=f1, fill=accents[ep_no % 2])
        dn.text((55, 84), t2, font=f2, fill=(255, 255, 255, 255))
    small_huds = [rich_sprite([(numfmt(sc.get("hud") or script["era"]), (255, 255, 255, 240))], 58, "extrabold", stroke=5, shadow=10)
                  for sc in script["scenes"]]

    cta_span, cta_img = None, None
    if script.get("cta_text") and script["cta_text"] in text:
        k0 = text.index(script["cta_text"])
        k1 = k0 + len(script["cta_text"]) - 1
        cta_span = (first_time(al, k0), max(first_time(al, k0) + 2.6, al["end"][min(k1, len(al["end"]) - 1)] + 0.4))

    def scene_frame(i, t):
        lt = max(0.0, t - starts[i] + XFADE / 2)
        if MG:
            import mg
            dsc = ends[i] - starts[i] + XFADE
            scn = script["scenes"]
            same = i > 0 and scn[i].get("kind", "object") == "object" and json.dumps(scn[i].get("object"), sort_keys=True) == json.dumps(scn[i - 1].get("object"), sort_keys=True)
            return mg.frame(dict(scn[i], _i=i, _last=(i == len(scn) - 1), _same_prev=same), lt, dsc, images[i] or {})
        if clips[i]:
            if i not in readers:
                readers[i] = ClipReader(clips[i])
            rd = readers[i]
            fr = None if rd.done else rd.get(int(lt * FPS))
            if fr is not None:
                dsc = ends[i] - starts[i] + XFADE
                if dsc > 4.0 and lt > dsc * 0.5:  # 장면 후반은 1.25배 당긴 컷 (2~3초마다 화면이 바뀌는 템포)
                    z = 1.25; cw, ch = W / z, H / z
                    cx, cy = W / 2, H * 0.6
                    fr = fr.crop((int(cx - cw / 2), int(cy - ch / 2), int(cx + cw / 2), int(cy + ch / 2))).resize((W, H), Image.BICUBIC)
                return fr
            # 영상이 끝난 뒤 남은 시간: 같은 장면 그림을 가까이 당긴 컷
            clip_len = (rd.k + 1) / FPS
            d0 = max(0.5, ends[i] - starts[i] + XFADE - clip_len)
            return kenburns_close(ims[i], min(1, (lt - clip_len) / d0), kinds[i])
        d0 = ends[i] - starts[i] + XFADE
        if d0 > 4.8:  # 긴 정지 장면은 두 컷으로: 전체 → 가까이
            half = d0 / 2
            if lt < half:
                return kenburns(ims[i], lt / half, kinds[i])
            return kenburns_close(ims[i], (lt - half) / half, (kinds[i] + 1) % 4)
        return kenburns(ims[i], min(1, lt / d0), kinds[i])

    def frame(t):
        i = max(k for k in range(len(starts)) if starts[k] <= t + 1e-6)
        img = scene_frame(i, t)
        if i + 1 < len(starts) and t > ends[i] - XFADE / 2:
            a = (t - (ends[i] - XFADE / 2)) / XFADE
            img = Image.blend(img, scene_frame(i + 1, t), min(1, a))
        elif i > 0 and t < starts[i] + XFADE / 2:
            a = 0.5 + (t - starts[i]) / XFADE
            img = Image.blend(scene_frame(i - 1, t), img, min(1, max(0, a)))
        if t < 0.35:  # 첫 0.35초: 살짝 크게 시작해서 쫙 들어오는 펀치 줌
            z = 1 + 0.10 * (1 - t / 0.35) ** 2
            cw, ch = W / z, H / z
            img = img.crop((int((W - cw) / 2), int((H - ch) / 2), int((W + cw) / 2), int((H + ch) / 2))).resize((W, H), Image.BICUBIC)
        img = img.convert("RGBA")
        # 아래쪽 살짝 어둡게 (자막 가독성)
        img.alpha_composite(GRAD)
        if band is not None and MG:  # 모션그래픽: 제목은 처음 2.5초만 보이고 사라짐
            a_ = min(1.0, max(0.0, (2.6 - t) / 0.4))
            if a_ > 0:
                b_ = band if a_ >= 1 else band.copy()
                if a_ < 1:
                    b_.putalpha(b_.getchannel("A").point(lambda v: int(v * a_)))
                img.alpha_composite(b_, (0, int(-40 * (1 - a_))))
            fade = 0.0
        elif band is not None:  # 상단 띠 고정 제목 + 띠 바로 아래 작은 시간·장소
            img.alpha_composite(band, (0, 0))
            hs = small_huds[i]
            hs2 = hs.resize((int(hs.width * 0.8), int(hs.height * 0.8)), Image.LANCZOS)
            if not MG:
                img.alpha_composite(hs2, (36, BAND_H + 10))
            fade = 0.0
        else:
            fade = min(1.0, max(0.0, (ends[0] - t) / 0.4))
        # (띠가 없을 때) 첫 장면: 큰 제목(훅) → 끝나갈 때 사라짐 / 이후: 작은 시간·장소만
        if band is None and (i == 0 or fade > 0):
            tsp = title0
            if fade < 1:
                tsp = tsp.copy(); tsp.putalpha(tsp.getchannel("A").point(lambda v: int(v * fade)))
            img.alpha_composite(tsp, (0, 130))
        if band is None and i > 0 and fade < 1:
            hs = small_huds[i]
            img.alpha_composite(hs, ((W - hs.width) // 2, 150))
        if src_sp is not None and i >= 2 and i <= 4:  # 사실 근거 장면에 출처 표기
            if MG:
                img.alpha_composite(src_sp, ((W - src_sp.width) // 2, CAP_Y - 150))
            else:
                img.alpha_composite(src_sp, (W - src_sp.width - 40, H - 230))
        if next_sp is not None and i == len(starts) - 1:  # 마지막 장면: 다음 편 카드가 아래에서 쏙
            lt = t - starts[i]
            if lt > 0.3:
                p = _ease_back(min(1.0, (lt - 0.3) / 0.45))
                y = int((H - 300 if MG else H - 380) + (1 - p) * 300)
                img.alpha_composite(next_sp, ((W - next_sp.width) // 2, min(H - next_sp.height, y)))
        # 구독·좋아요 버튼 애니메이션 (멘트 나오는 동안)
        if cta_span and cta_span[0] <= t < cta_span[1]:
            cta_frame(img, t - cta_span[0], cta_span[1] - cta_span[0], y=1640 if MG else 1470)
        # 마스코트 리액션 (중간 훅·반전)
        if mascot is not None and HOST_MASCOT:  # 진행자 고인돌이: 왼쪽 아래 상시 등장, 말할 때 통통 튐
            reacting = any(si < len(starts) and starts[si] + 0.1 <= t < starts[si] + 1.4 for si in reacts)
            if not reacting:
                talk = any(a0 <= t < a1 for a0, a1 in talk_spans)
                hop = abs(math.sin(t * 9.0)) * 14 if talk else 0
                img.alpha_composite(host_m, (24, int(1180 - host_m.height - hop)))
        if mascot is not None:
            for si, txt in reacts.items():
                if si < len(starts) and starts[si] + 0.1 <= t < starts[si] + 1.4:
                    lt = t - starts[si] - 0.1
                    pop = _ease_back(lt / 0.3)
                    a = min(1.0, (1.3 - lt) / 0.2)
                    m_ = mascot.resize((max(1, int(300 * pop)), max(1, int(300 * pop))), Image.BICUBIC)
                    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                    bx, by = 30, 1200 - 300
                    layer.alpha_composite(m_, (bx + (300 - m_.width) // 2, by + (300 - m_.height)))
                    f = font(84, "black")
                    tw = int(f.getlength(txt)); asc, desc = f.getmetrics()
                    bw, bh = tw + 64, asc + desc + 30
                    d = ImageDraw.Draw(layer)
                    x0, y0 = bx + 220, by - 30
                    s_ = pop
                    d.rounded_rectangle((x0, y0, x0 + bw * s_, y0 + bh * s_), radius=int(36 * s_), fill=(255, 255, 255, 245), outline=(30, 30, 30, 255), width=5)
                    d.polygon([(x0 + 26, y0 + bh * s_ - 3), (x0 + 66, y0 + bh * s_ - 3), (x0 + 6, y0 + bh * s_ + 40)], fill=(255, 255, 255, 245))
                    if s_ > 0.6:
                        d.text((x0 + 32 * s_, y0 + 12 * s_), txt, font=font(max(10, int(84 * s_)), "black"), fill=(20, 20, 20, 255))
                    if a < 1:
                        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * max(0, a))))
                    img.alpha_composite(layer)
        if MG:  # 두 줄 문장 자막: 흰 글씨 + 핵심 단어만 파랑 (참고 릴스 스타일)
            for lines_, s0, e0 in sent:
                if s0 <= t < e0:
                    key = tuple(tuple(x) for x in lines_)
                    if key not in cap_cache:
                        cap_cache[key] = mg_caption2(lines_, hlw)
                    sp = cap_cache[key]
                    lt = t - s0
                    if lt < 0.12:
                        a_ = lt / 0.12
                        sp = sp.copy(); sp.putalpha(sp.getchannel("A").point(lambda v: int(v * a_)))
                    img.alpha_composite(sp, ((W - sp.width) // 2, CAP_Y - sp.height // 2 + int(10 * max(0, 1 - lt / 0.12))))
                    break
            return img.convert("RGB")
        # 자막 (노래방식: 지금 말하는 단어 강조 + 큰 숫자 카운트업)
        for label, s0, e0, wt in caps:
            if s0 <= t < e0:
                lt = t - s0
                toks = label.split(" ")
                if len(toks) == len(wt):
                    cur = max([k for k, x in enumerate(wt) if x <= t + 0.05] or [0])
                else:
                    cur = min(len(toks) - 1, int((t - s0) / max(0.01, e0 - s0) * len(toks)))
                shown = countup_label(label, lt / 0.5) if lt < 0.5 and NUM_TOKEN.search(label) else label
                sp = cap_sprite(shown, cur) if shown == label else rich_sprite(karaoke_parts(shown, cur, words, punch), 72)
                dx = 0
                if cap_punch[label] and lt < 0.22:  # 어그로 단어: 크게 튀어나오며 살짝 흔들림
                    sc = 1.0 + 0.22 * (1 - lt / 0.22) ** 2
                    dx = int(8 * math.sin(lt * 90) * (1 - lt / 0.22))
                    sp = sp.resize((int(sp.width * sc), int(sp.height * sc)), Image.BICUBIC)
                elif lt < 0.10:
                    sc = 0.94 + 0.06 * (lt / 0.10)
                    sp = sp.resize((int(sp.width * sc), int(sp.height * sc)), Image.BICUBIC)
                img.alpha_composite(sp, ((W - sp.width) // 2 + dx, CAP_Y - sp.height // 2))
                break
        return img.convert("RGB")

    if only_frames is not None:
        return [frame(t) for t in only_frames]

    out_path = pathlib.Path(out_path)
    mixwav = out_path.with_suffix(".mix.wav")
    events = {"pops": [c[1] for c in caps if cap_punch[c[0]]],
              "dings": [cta_span[0] + 0.85, cta_span[0] + 1.55] if cta_span else [],
              "mid": starts[3] if len(starts) > 4 else None, "reveal": starts[4] if len(starts) > 4 else None}
    if MG:  # 사물 효과음
        import mg as _mg
        events["sfx"] = [e for i, sc in enumerate(script["scenes"])
                         for e in _mg.scene_sfx(dict(sc, _i=i), starts[i], ends[i] - starts[i] + XFADE)]
    write_wav(mixwav, mix_audio(voice, total, starts[1:], script["ep"], bgm_db, events))
    mixwav = loudnorm(mixwav)
    tmp = out_path.with_name(out_path.stem + ".partial.mp4")
    nf = int(total * FPS)
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", str(mixwav), "-c:v", "libx264", "-preset", "veryfast",
                           "-crf", "19", "-maxrate", "7M", "-bufsize", "14M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
                           "-movflags", "+faststart", str(tmp)], stdin=subprocess.PIPE)
    workers = min(8, os.cpu_count() or 1)
    if MG and workers > 1:  # 모션그래픽은 프레임끼리 독립이라 CPU 여러 개로 동시에 그림(같은 그림, 시간만 단축)
        import multiprocessing as _mp
        global _FRAME_FN
        _FRAME_FN = frame
        with _mp.get_context("fork").Pool(workers) as pool:
            for buf in pool.imap(_frame_bytes, range(nf), chunksize=4):
                ff.stdin.write(buf)
    else:
        for f in range(nf):
            ff.stdin.write(frame(f / FPS).tobytes())
    ff.stdin.close()
    for r in readers.values():
        r.p.kill()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg 실패")
    tmp.rename(out_path)
    mixwav.unlink()
    return total


_FRAME_FN = None


def _frame_bytes(f):
    return _FRAME_FN(f / FPS).tobytes()


def _grad():
    g = np.zeros((H, W, 4), dtype=np.uint8)
    ys = np.arange(H)
    a = np.clip((ys - H * 0.58) / (H * 0.42), 0, 1) ** 1.4 * 110
    top = np.clip((H * 0.24 - ys) / (H * 0.24), 0, 1) ** 1.2 * 95
    g[..., 3] = (np.maximum(a, top))[:, None].astype(np.uint8)
    return Image.fromarray(g, "RGBA")


GRAD = _grad()
