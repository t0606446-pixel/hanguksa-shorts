"""미니어처 풍 모션그래픽 장면 엔진.
베이지 스튜디오 배경 + 잘라낸 땅(디오라마 판) 위에서 사물·숫자·막대·연표·목록이 솟아오르고, 카메라가 천천히 다가감.
AI는 사물 사진(배경 지운 PNG)만 만들고, 움직임·글자·숫자는 전부 코드가 그림 → 숫자 틀릴 일 없고 싸다.

장면 종류(kind)와 필드:
  object   : {"object": 사물그림, "label": "청동거울", "callouts": ["지름 21cm", "기원전 4세기"]}
  counter  : {"value": 13000, "unit": "개", "label": "거울 하나에 그은 선", "object": (선택)}
  compare  : {"label": "얼마나 좁을까?", "items": [["선 간격", 0.3, "mm"], ["샤프심", 0.5, "mm"]], "punch": "샤프심보다 촘촘!"}
  timeline : {"label": "2,400년 전", "start": -400, "end": 2026, "marks": [[-400, "청동거울"], [1392, "조선"], [2026, "지금"]]}
  list     : {"label": "만드는 순서", "items": ["돌 거푸집", "선 새기기", "청동 붓기"]}
  versus   : {"label": "옛날 vs 지금", "left": ["고조선 장인", 사물그림], "right": ["현대 기술", 사물그림], "punch": "못 따라함"}
  quote    : {"text": "환웅이 풍백·우사·운사를 거느리고", "source": "삼국유사"}
"""
import math, random, re
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from render import font, W, H

INK = (58, 40, 26)
CREAM = (252, 246, 234)
BRONZE = (196, 140, 64)
TEAL = (62, 166, 156)
TERRA = (212, 106, 66)
GOLDC = (236, 178, 52)
GRASS = (132, 170, 86)
SOIL = (126, 86, 56)
PALETTE = [BRONZE, TEAL, TERRA, GOLDC]
CX, CY = W // 2, 1000
TITLE_Y = 250
CARD_Y = 1290  # 큰 카드 위치 (자막보다 위)


# ---------- 움직임 곡선 ----------
def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def back(x):
    x = max(0.0, min(1.0, x))
    c = 1.7
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c[:3])


def placeholder(desc="obj"):
    """사물 그림이 없을 때(테스트) 쓰는 임시 점토 모형: 묘사 단어로 모양 고름"""
    desc = (desc or "").lower()
    im = Image.new("RGBA", (400, 500), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if any(k in desc for k in ("mirror", "disc", "coin", "거울")):
        d.ellipse((40, 60, 360, 380), fill=shade(BRONZE, 0.8) + (255,))
        d.ellipse((60, 80, 340, 360), fill=BRONZE + (255,))
        for k in range(0, 360, 6):
            a = math.radians(k)
            d.line((200 + 70 * math.cos(a), 220 + 70 * math.sin(a), 200 + 130 * math.cos(a), 220 + 130 * math.sin(a)), fill=shade(BRONZE, 0.55) + (255,), width=2)
        d.rectangle((185, 370, 215, 480), fill=shade(SOIL, 0.8) + (255,))
    elif any(k in desc for k in ("figure", "person", "craftsman", "scientist", "king", "man", "woman")):
        col = TEAL if "scientist" in desc or "modern" in desc else (196, 170, 120)
        d.rounded_rectangle((120, 200, 280, 470), radius=60, fill=col + (255,))
        d.ellipse((140, 60, 260, 180), fill=(236, 200, 160, 255))
        d.ellipse((165, 110, 180, 125), fill=INK + (255,)); d.ellipse((220, 110, 235, 125), fill=INK + (255,))
    elif any(k in desc for k in ("boat", "ship", "canoe")):
        d.polygon([(20, 300), (380, 300), (320, 400), (80, 400)], fill=shade(SOIL, 1.1) + (255,))
        d.rectangle((195, 80, 205, 300), fill=shade(SOIL, 0.8) + (255,))
        d.polygon([(205, 90), (330, 260), (205, 260)], fill=CREAM + (255,))
    elif any(k in desc for k in ("mold", "stone", "slab", "dolmen")):
        d.rounded_rectangle((40, 300, 360, 420), radius=20, fill=(150, 146, 136, 255))
        d.rounded_rectangle((70, 180, 330, 300), radius=16, fill=(170, 166, 156, 255))
    elif any(k in desc for k in ("molten", "pour", "crucible", "fire")):
        d.polygon([(110, 160), (290, 160), (260, 420), (140, 420)], fill=shade(SOIL, 0.9) + (255,))
        d.ellipse((110, 130, 290, 190), fill=(255, 150, 40, 255))
        d.ellipse((150, 140, 250, 175), fill=(255, 220, 90, 255))
    else:
        d.ellipse((60, 120, 340, 480), fill=BRONZE + (255,))
        d.ellipse((110, 60, 290, 150), fill=shade(BRONZE, 0.8) + (255,))
        for k in range(6):
            d.arc((70, 150 + k * 50, 330, 260 + k * 50), 20, 160, fill=shade(BRONZE, 0.6) + (255,), width=6)
    return im


def arrow(d, p0, p1, u, col=INK, width=8):
    """p0→p1 점선 화살표가 u(0~1)만큼 그려짐"""
    if u <= 0:
        return
    x0, y0 = p0; x1, y1 = p1
    xe, ye = x0 + (x1 - x0) * u, y0 + (y1 - y0) * u
    L = math.hypot(xe - x0, ye - y0)
    n = int(L // 28)
    for k in range(n):
        a, b = k * 28 / max(1, L), (k * 28 + 16) / max(1, L)
        d.line((x0 + (xe - x0) * a, y0 + (ye - y0) * a, x0 + (xe - x0) * min(1, b), y0 + (ye - y0) * min(1, b)), fill=col, width=width)
    if u > 0.9:
        ang = math.atan2(y1 - y0, x1 - x0)
        for s in (2.5, -2.5):
            d.line((xe, ye, xe - 34 * math.cos(ang + s * 0.2), ye - 34 * math.sin(ang + s * 0.2)), fill=col, width=width)
        d.polygon([(xe, ye), (xe - 36 * math.cos(ang + 0.45), ye - 36 * math.sin(ang + 0.45)),
                   (xe - 36 * math.cos(ang - 0.45), ye - 36 * math.sin(ang - 0.45))], fill=col)


def card(im, cx, y, text, size, fg=INK, bg=CREAM, pad=26, scale=1.0, anchor="top"):
    scale = scale * (1 - OUTRO[0])
    import re as _re
    text = _re.sub(r"^\s*\d+[.)]\s+", "", str(text or ""))  # "1. 한 대" → "한 대"
    if scale <= 0.05 or not text:
        return 0
    f = font(max(10, int(size * scale)), "black")
    tw = f.getlength(text); asc, des = f.getmetrics()
    w, h = tw + pad * 2 * scale, asc + des + pad * scale
    if anchor == "bottom":
        y -= h
    if cx < -w / 4 or cx > W + w / 4 or y < 120 or y > H - 120:
        return 0  # 가리키는 대상이 화면 밖이면 그리지 않음
    cx = max(w / 2 + 20, min(W - w / 2 - 20, cx))
    if DARK and y + h > CAP_TOP:  # 아래 자막과 겹치지 않게 위로 올림
        y = CAP_TOP - h
    for _ in range(6):  # 다른 이름표와 겹치면 그 위로
        hit = next((r for r in _RECTS if cx - w / 2 < r[2] + 8 and cx + w / 2 > r[0] - 8 and y < r[3] + 8 and y + h > r[1] - 8), None)
        if not hit:
            break
        y = hit[1] - h - 10
    if y < 140:
        return 0
    _RECTS.append((cx - w / 2, y, cx + w / 2, y + h))
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    if DARK:  # 알약 모양: 기본은 흰 테두리 남색, 강조는 파랑
        strong = bg not in (CREAM,)
        fillc = (74, 124, 255, 255) if strong else (20, 28, 54, 235)
        d.rounded_rectangle((cx - w / 2, y, cx + w / 2, y + h), radius=int(h / 2), fill=fillc,
                            outline=(230, 236, 255, 255) if not strong else None, width=3)
        d.text((cx - tw / 2, y + pad * scale * 0.4), text, font=f, fill=(255, 255, 255, 255))
    else:
        d.rounded_rectangle((cx - w / 2 + 6, y + 8, cx + w / 2 + 6, y + h + 8), radius=int(24 * scale), fill=(90, 70, 50, 90))
        d.rounded_rectangle((cx - w / 2, y, cx + w / 2, y + h), radius=int(24 * scale), fill=bg + (255,),
                            outline=shade(INK, 1.4) + (255,), width=3)
        d.text((cx - tw / 2, y + pad * scale * 0.4), text, font=f, fill=fg)
    im.alpha_composite(lay)
    return h


CAP_TOP = 1290  # 자막 두 줄 위로 여유를 둔 선(이름표는 이 위까지만)
_RECTS = []  # 이번 화면에 이미 놓인 이름표 자리(서로 안 겹치게)
TITLE_DELAY = [0.0]
OUTRO = [0.0]  # 장면 끝 0.4초: 이름표·카드·돋보기·물건이 같이 쏙 사라짐(0→1)


def title(im, t, s, col=INK):
    t = t - TITLE_DELAY[0]  # 첫 장면은 큰 제목이 사라진 뒤에 나옴
    if not s or t <= 0 or DARK:  # 어두운 테마는 장면 이름 안 띄움(그림·자막이 주인공)
        return
    a = ease(t / 0.4)
    f = font(64, "black")
    while f.getlength(s) > W - 80 and f.size > 50:
        f = font(f.size - 4, "black")
    tw = f.getlength(s)
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    if DARK:  # 장면 이름은 작은 회색 글자로 (참고 영상처럼 주인공은 그림·자막)
        f = font(44, "bold"); tw = f.getlength(s)
        ImageDraw.Draw(lay).text(((W - tw) / 2, TITLE_Y + (1 - a) * 20), s, font=f, fill=(150, 165, 205, int(255 * a)))
    else:
        ImageDraw.Draw(lay).text(((W - tw) / 2, TITLE_Y + (1 - a) * 30), s, font=f, fill=col + (int(255 * a),))
    im.alpha_composite(lay)



# ---------- 3D 장면 ----------
import engine3d as E3

SS = 2  # 2배로 그려서 줄임(계단 현상 없앰)
try:
    import json as _json, pathlib as _pl
    STAGE = _json.loads((_pl.Path(__file__).parent / "config.json").read_text(encoding="utf-8")).get("stage", "lab")
except Exception:
    STAGE = "lab"  # "lab"=연구소 실험대, "slab"=잘라낸 땅
DARK = STAGE == "void"
if DARK:
    CARD_Y = 1170
AZ = [-40, -24, -52, -32, -46, -20, -36]
HALF = 3.6


def bignum(v):
    """큰 수는 한국식: 4,900,000,000 → 49억, 130,000 → 13만"""
    v = float(v)
    if not v.is_integer() and v < 1000:
        return f"{v:,.1f}"
    v = int(v)
    if v >= 100_000_000:
        e, m = v // 100_000_000, (v // 10_000) % 10_000
        return f"{e:,}억" + (f" {m:,}만" if m else "")
    if v >= 100_000:
        return f"{v // 10_000:,}만"
    return f"{v:,}"


def lerp(a, b, u):
    return a + (b - a) * u


def shot(sc, t, dur):
    d = _shot(sc, t, dur)
    if sc.get("kind") not in ("versus", "scale", "process", "row"):
        d["dist"] *= ZOOM  # 물건을 화면에 더 크게
    return d


ZOOM = 0.88


def _shot(sc, t, dur):
    """장면 종류별 카메라 구도. 물건이 주인공이라 확 다가가고, 돌고, 내려다보고, 올려다본다."""
    i = sc.get("_i", 0)
    k = sc.get("kind", "object")
    u = ease(t / max(0.1, dur))
    q = ease(t / 0.9)  # 처음 0.9초 안에 빠르게 들어오는 움직임
    side = -1 if i % 2 else 1
    base_az = AZ[i % len(AZ)]
    try:
        import props as _PR
        nk = norm_k(sc.get("object")) if sc.get("object") else 1.0
        hh = _PR.height_of(sc.get("object")) * HERO_S * nk if sc.get("object") else 3.0
        ww = _PR.width_of(sc.get("object")) * HERO_S * nk if sc.get("object") else 2.0
        size_ = max(hh, ww * 1.5)  # 넓적한 물건(그릇 등)도 화면 안에(세로 화면은 가로 폭이 좁음)
    except Exception:
        hh, size_ = 3.0, 3.0
    if k == "object" and sc.get("_same_prev"):  # 바로 앞 장면과 같은 물건이면 다른 구도(낮은 각도로 반대편에서 가까이)
        dmin = max(12.0, 3.4 * size_)
        az2 = max(-85, min(40, base_az + (55 if base_az < -20 else -55)))  # 빛이 드는 앞쪽 안에서 다른 각도(뒤로 돌면 어두워짐)
        return dict(target=(0, hh * 0.5, 0.4), dist=dmin + 3 * (1 - q), azim=az2 + side * 12 * u, elev=lerp(8, 16, u), fov=30)
    if k == "object":  # 멀리서 → 확 다가가 클로즈업, 살짝 돌기
        dmin = max(13.0, 3.7 * size_)
        return dict(target=(0, lerp(1.0, hh * 0.5, q), 0.4), dist=lerp(dmin + 14, dmin, q) - 1.0 * u, azim=base_az + side * 14 * u, elev=lerp(30, 16, q), fov=30)
    if k == "explode":  # 낮은 각도에서 크게 돌며 부품을 올려다봄
        dmin = max(15.0, 3.9 * size_)
        return dict(target=(0, hh * 0.55, 0.4), dist=lerp(dmin + 4, dmin, u), azim=base_az + side * 45 * u, elev=lerp(18, 8, u), fov=32)
    if k == "zoom":  # 디테일 쪽으로 쭉 밀고 들어감(물건 크기에 맞춰 윗부분이 잘리지 않게)
        zy = sc.get("zoom_at", [0.5, 0.4])[1]
        dmin = max(13.0, 3.9 * size_)
        return dict(target=(-0.8, lerp(hh * 0.5, hh * (1 - zy) * 0.7 + hh * 0.15, q), 0.4), dist=lerp(dmin + 12, dmin, u), azim=base_az + side * 8 * u, elev=lerp(28, 14, u), fov=30)
    if k == "counter":  # 위에서 내려다보다 정면으로
        dmin = max(15.0, 3.7 * size_)
        return dict(target=(0, hh * 0.5, 0.4), dist=lerp(dmin + 6, dmin, u), azim=base_az, elev=lerp(55, 20, q), fov=30)
    if k == "versus":  # 두 물건이 다 보이게: 정면에 가깝게, 살짝 밀고 들어감
        return dict(target=(0, 1.6, 0.4), dist=lerp(26, 23, u), azim=-8 + side * 6 * u, elev=14, fov=32)
    if k == "process":  # 단계 전체가 보이게, 살짝 밀며 돌기
        return dict(target=(0, 1.8, 0.3), dist=lerp(24, 21, u), azim=base_az + side * 10 * u, elev=18, fov=32)
    if k == "row":
        return dict(target=(0, 0.6, 0), dist=16, azim=-28, elev=32, fov=34)
    if k == "scale":  # 쌓이는 탑을 따라 고개를 듦
        return dict(target=(0.2, lerp(1.0, 3.2, u), 0.3), dist=lerp(22, 26, u), azim=base_az, elev=lerp(14, 22, u), fov=34)
    if k == "move":
        return dict(target=(0, 0.8, 0), dist=26, azim=base_az + side * 20 * u, elev=lerp(48, 32, u), fov=30)
    return dict(target=(0, 1.0, 0), dist=30.5 - 3.0 * u, azim=base_az + 9 * u, elev=27, fov=30)


FLOOR = True  # 바닥이 있는 스튜디오 배경(블렌더 느낌): 지평선 아래는 조명 받은 바닥, 위는 어두운 하늘
_SBG = {}


def studio_bg(cam):
    """카메라에 맞춘 스튜디오 배경: 바닥(빛 웅덩이) + 지평선 + 어두운 위쪽"""
    W_, H_ = cam.W, cam.H
    hz = cam.proj((cam.target[0] + 600 * cam.f[0], 0.0, cam.target[2] + 600 * cam.f[2]))[0][1]
    (cx, cy), _ = cam.proj((cam.target[0], 0.0, cam.target[2]))
    key = (W_, H_, int(hz / 24), int(cx / 48), int(cy / 48))
    if key in _SBG:
        return _SBG[key]
    if len(_SBG) > 200:
        _SBG.clear()
    y, x = np.mgrid[0:H_, 0:W_].astype(np.float32)
    hz = float(np.clip(hz, -H_, H_ * 2))
    sky_t = np.clip(y / max(1.0, hz), 0, 1)
    sky = np.stack([8 + 6 * sky_t, 11 + 8 * sky_t, 24 + 16 * sky_t], -1)
    # 바닥: 물건 아래쪽이 가장 밝고 멀어질수록 어두워짐 + 지평선 쪽은 어둡게
    dx = (x - cx) / (W_ * 0.75); dy = (y - cy) / (H_ * 0.32)
    pool = np.exp(-(dx * dx + dy * dy))
    far = np.clip((y - hz) / (H_ * 0.35), 0, 1) ** 0.6
    k = (0.35 + 0.65 * far) * (0.55 + 0.45 * pool)
    floor = np.stack([22 + 40 * k, 32 + 52 * k, 58 + 70 * k], -1)
    blend = np.clip((y - hz) / 6.0, 0, 1)[..., None]
    arr = sky * (1 - blend) + floor * blend
    im = Image.fromarray(np.clip(arr, 0, 255).astype("uint8"), "RGB")
    _SBG[key] = im
    return im


class Stage:
    """한 장면의 3D 무대: 카메라가 천천히 돌며 다가감"""

    def __init__(self, sc, t, dur, water=False, cam=None, size=None, bg=None):
        i = sc.get("_i", 0)
        kw = shot(sc, t, dur)
        if cam:
            kw.update(cam)
        self.W, self.H = size or (W, H)
        self.bg = bg
        self.cam = E3.Camera(self.W * SS, self.H * SS, **kw)
        self.cam1 = E3.Camera(self.W, self.H, **kw)
        self.scene = E3.Scene(self.cam)
        self.t = t
        if STAGE == "void":
            E3.THEME = "dark"
        elif STAGE == "lab":
            E3.lab(self.scene, HALF, HALF, seed=i, water=water,
                   side=[(62, 166, 156), (230, 150, 70), (90, 120, 190)][i % 3])
        else:
            E3.slab(self.scene, HALF, HALF, seed=i, water=water,
                    grass=[(132, 170, 86), (150, 168, 96), (178, 160, 112)][i % 3])

    def p(self, x, y, z):
        return self.cam1.proj((x, y, z))[0]

    def prop(self, spec, x, z, s=1.0, grow=1.0, y0=0.0, explode=0.0, norm=True):
        """모형을 세움. grow(0~1)로 솟아오르듯 커짐. 높이 돌려줌"""
        import props as PR
        if norm and spec is not None:
            s = s * norm_k(spec)
        grow = grow * (1 - 0.92 * OUTRO[0])
        if grow <= 0.02 or spec is None:
            return 0.0
        return PR.draw(self.scene, spec, x, z, s * grow, y0, self.t, explode)

    def draw(self):
        bg = self.bg or (studio_bg(self.cam) if DARK and FLOOR else E3.background(self.W * SS, self.H * SS))
        if bg.size != (self.W * SS, self.H * SS):
            bg = bg.resize((self.W * SS, self.H * SS))
        big = self.scene.render(bg)
        if big.size == (self.W * 2, self.H * 2):  # 2배로 그린 걸 2x2 평균으로 줄임(계단 없애기는 같고 훨씬 빠름)
            return big.reduce(2)
        return big.resize((self.W, self.H), Image.LANCZOS)


def on_screen(p, m=60):
    return m < p[0] < W - m and 200 < p[1] < H - 400


def leader(im, p0, p1):
    if OUTRO[0] > 0.3:
        return
    d = ImageDraw.Draw(im)
    d.line((p0, p1), fill=(200, 210, 240) if DARK else INK, width=4)
    d.ellipse((p0[0] - 9, p0[1] - 9, p0[0] + 9, p0[1] + 9), fill=TERRA)


HERO_S = 1.7


def s_object(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    rise = back(t / 0.55)
    h = st.prop(sc.get("object"), 0, 0.4, HERO_S, max(0.02, min(1.08, rise)))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    g = max(0.02, min(1.08, rise))
    found = []
    for k, c in enumerate(sc.get("callouts", [])[:3]):
        pp = part_point(sc.get("object"), c, 0, 0.4, HERO_S * g * norm_k(sc.get("object")))
        if pp:
            found.append((pp, c, back((t - 0.7 - k * 0.55) / 0.35)))
    place_callouts(im, st, found, 52)
    for k, c in enumerate(sc.get("callouts", [])[:3]):
        p = back((t - 0.7 - k * 0.55) / 0.35)
        if p <= 0 or any(c == f_[1] for f_ in found):
            continue
        side = -1 if k % 2 == 0 else 1
        a = st.p(side * 0.6, max(0.6, h * (0.85 - 0.28 * k)), 0.4)
        b = (a[0] + side * 200, a[1] - 50)
        if not on_screen(a) or not on_screen(b, 20):
            continue
        leader(im, a, b)
        card(im, b[0] + side * 40, b[1] - 40, c, 52, INK, scale=min(1, p))
    return im


def s_counter(sc, t, dur, objs):
    """숫자 장면: 주인공 모형 + 큰 숫자 카드. 그래프 없음"""
    st = Stage(sc, t, dur)
    u = ease((t - 0.3) / (dur * 0.6))
    st.prop(sc.get("object") or objs.get("_hero_spec"), 0, 0.4, HERO_S, max(0.02, min(1.08, back(t / 0.5))))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    v_ = sc["value"] * u if abs(float(sc["value"])) > 20 else sc["value"]  # 작은 수는 0부터 세지 않고 바로(0홉 같은 화면 방지)
    val = bignum(round(v_) if float(sc["value"]).is_integer() else v_) + sc.get("unit", "")
    pop = 1 + 0.15 * max(0, 1 - abs(t - (0.3 + dur * 0.6)) / 0.25)
    card(im, CX, CARD_Y, val, 112, TERRA, scale=ease((t - 0.2) / 0.3) * pop)
    return im


def s_process(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    steps = sc.get("steps", [])[:3]
    n = max(1, len(steps))
    seg = max(0.6, (dur - 0.4) / n)
    pos = [(-2.3 + 4.6 * k / max(1, n - 1) if n > 1 else 0, 0.9 if k % 2 else -0.4) for k in range(n)]
    labels = []
    for k, stp in enumerate(steps):
        name = stp[0] if isinstance(stp, list) else str(stp)
        spec = stp[1] if isinstance(stp, list) and len(stp) > 1 else name
        p = back((t - 0.25 - k * seg) / 0.45)
        x, z = pos[k]
        if k > 0:
            a = ease((t - 0.25 - k * seg + 0.35) / 0.35)
            st.scene.path((pos[k - 1][0] + 0.8, 0, pos[k - 1][1]), (x - 0.8, 0, z), a, TERRA, width=0.22)
        if p > 0:  # 단계 그림은 비슷한 크기로(먼지처럼 아주 작은 건 작게라도 보이게)
            try:
                bw_, bh_, bd_ = PR_bbox(spec); m_ = max(bh_, bw_ * 0.85, bd_ * 0.85)
                ks = (1.9 / m_) if m_ >= 0.6 else (0.9 / max(0.05, m_))
            except Exception:
                ks = 1.35
            st.prop(spec, x, z, ks, max(0.02, min(1.08, p)), norm=False)
            labels.append((x, z, p, name))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    import props as _PR
    for x, z, p, txt in labels:
        if not on_screen(st.p(x, 0.5, z), 40):
            continue
        sp_ = steps[[l[3] for l in labels].index(txt)]
        sp_ = sp_[1] if isinstance(sp_, list) and len(sp_) > 1 else {"prop": "person"}
        try:
            bw_, bh_, bd_ = PR_bbox(sp_); m_ = max(bh_, bw_ * 0.85, bd_ * 0.85)
            hh = bh_ * ((1.9 / m_) if m_ >= 0.6 else (0.9 / max(0.05, m_)))
        except Exception:
            hh = 2.0
        px, py = st.p(x, hh, z)
        card(im, px, py - 80, txt, 42, INK, scale=min(1, p))
    return im


def s_zoom(sc, t, dur, objs):
    """돋보기: 같은 모형을 카메라 하나 더로 가까이 찍어서 동그랗게 보여줌(진짜 3D 확대)"""
    st = Stage(sc, t, dur)
    spec = sc.get("object")
    h = st.prop(spec, -0.8, 0.4, HERO_S, max(0.02, min(1.08, back(t / 0.45))))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    p = back((t - 0.8) / 0.5)
    if p > 0 and h > 0:
        zy = sc.get("zoom_at", [0.5, 0.4])[1]
        fy = h * (1 - zy)
        R = int(210 * min(1, p) * (1 - OUTRO[0]))
        if R > 10:
            close = Stage(sc, t, dur, cam=dict(target=(-0.8, fy, 0.4), dist=max(5.0, 1.9 * h), azim=AZ[sc.get("_i", 0) % len(AZ)] + 15, elev=12, fov=26),
                          size=(2 * R, 2 * R))
            close.prop(spec, -0.8, 0.4, HERO_S, 1.0)
            disk = close.draw().convert("RGBA")
            m = Image.new("L", (2 * R, 2 * R), 0)
            ImageDraw.Draw(m).ellipse((0, 0, 2 * R - 1, 2 * R - 1), fill=255)
            sx, sy = st.p(-0.8, fy, 0.4)
            mx, my = CX + 250, 800
            d = ImageDraw.Draw(im)
            lc = (220, 230, 255) if DARK else INK
            d.line((sx, sy, mx, my), fill=lc, width=4)
            d.ellipse((sx - 40, sy - 40, sx + 40, sy + 40), outline=lc, width=5)
            im.paste(disk, (mx - R, my - R), m)
            d = ImageDraw.Draw(im)
            d.ellipse((mx - R, my - R, mx + R, my + R), outline=(74, 124, 255) if DARK else INK, width=10)
            d.line((mx + R * 0.7, my + R * 0.7, mx + R * 1.05, my + R * 1.05), fill=lc, width=22)
            card(im, mx, my + R + 30, sc.get("detail", ""), 46, CREAM, bg=TERRA, scale=min(1, p))
    return im


def s_move(sc, t, dur, objs):
    st = Stage(sc, t, dur, water=sc.get("terrain") == "sea")
    a0, a1 = (-2.8, 0, 1.6), (2.8, 0, -1.6)
    for (x, _, z) in (a0, a1):
        st.scene.pole_flag(x, z, 1.8, shade(SOIL, 0.8), TERRA)
    u = ease((t - 0.4) / max(0.5, dur * 0.7))
    st.scene.path(a0, a1, u, TERRA if sc.get("terrain") != "sea" else (230, 240, 245), width=0.14)
    x, z = a0[0] + (a1[0] - a0[0]) * u, a0[2] + (a1[2] - a0[2]) * u
    st.prop(sc.get("object") or {"prop": "boat"}, x, z, 0.9, 1.0, y0=0.05 + 0.06 * math.sin(t * 5))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    for (x, _, z), name in ((a0, sc.get("from", "")), (a1, sc.get("to", ""))):
        px, py = st.p(x, 1.8, z)
        if on_screen((px, py + 40), 40):
            card(im, px, py - 90, name, 46, INK)
    return im


def s_talk(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    x0 = -1.2
    h = st.prop(sc.get("object") or {"prop": "person"}, x0, 0.6, HERO_S, max(0.02, min(1.08, back(t / 0.45))))
    im = st.draw()
    hx, hy = st.p(x0 + 0.3, max(1.0, h * 0.85), 0.6)
    if t > 0.5:
        txt = sc.get("text", "")
        k = int(len(txt) * ease((t - 0.5) / max(0.3, dur * 0.5)))
        f = font(54, "black")
        lines, cur = [], ""
        for wd in txt.split(" "):
            cand = (cur + " " + wd).strip()
            if f.getlength(cand) > 560 and cur:
                lines.append(cur); cur = wd
            else:
                cur = cand
        lines.append(cur)
        bw = max(f.getlength(l) for l in lines) + 70
        bh = len(lines) * 76 + 50
        bx_, by = CX + 20, 540
        d = ImageDraw.Draw(im)
        d.polygon([(bx_ + 40, by + bh - 4), (bx_ + 110, by + bh - 4), (hx, hy)], fill=CREAM, outline=INK)
        d.rounded_rectangle((bx_ - 10, by, bx_ - 10 + bw, by + bh), radius=36, fill=CREAM, outline=INK, width=5)
        shown, left = [], k
        for l in lines:
            shown.append(l[:max(0, left)]); left -= len(l) + 1
        for i, l in enumerate(shown):
            d.text((bx_ + 25, by + 25 + i * 76), l, font=f, fill=INK)
        if k >= len(txt) and sc.get("source"):
            card(im, bx_ - 10 + bw / 2, by + bh + 20, "— " + sc["source"], 40, CREAM, bg=SOIL, scale=back((t - 0.5 - dur * 0.5) / 0.3))
    return im


def s_versus(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    pos = {"left": (-1.8, 0.4), "right": (1.8, 0.4)}
    shown = []
    for k, side in enumerate(("left", "right")):
        v = sc.get(side) or ["", None]
        name, spec = v[0], (v[1] if len(v) > 1 else None)
        p = back((t - 0.3 - k * 0.6) / 0.5)
        x, z = pos[side]
        if p > 0:
            h = st.prop(spec or {"prop": "person"}, x, z, 1.3, max(0.02, min(1.08, p)))
            shown.append((x, z, p, name, h))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    for x, z, p, name, h in shown:
        px, py = st.p(x, h, z)
        if on_screen((px, py + 40), 40):  # 물건이 화면 밖이면 이름표도 안 띄움
            card(im, px, py - 90, name, 46, INK, scale=min(1, p))
    if t > 1.0:
        vx, vy = st.p(0, 1.6, 0.4)
        card(im, vx, vy - 40, "VS", 70, CREAM, bg=TERRA, scale=back((t - 1.0) / 0.3))
    if sc.get("punch") and t > 1.8:
        card(im, CX, CARD_Y, sc["punch"], 72, CREAM, bg=TERRA, scale=back((t - 1.8) / 0.4))
    return im


def s_quote(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    st.prop({"prop": "scroll"}, 0, 0.4, 1.6, max(0.02, min(1.0, back(t / 0.5))))
    im = st.draw()
    d = ImageDraw.Draw(im)
    if t > 0.5:
        txt = sc.get("text", "")
        k = int(len(txt) * ease((t - 0.5) / max(0.3, dur * 0.55)))
        f = font(56, "black")
        lines, cur = [], ""
        for wd in txt[:k].split(" "):
            cand = (cur + " " + wd).strip()
            if f.getlength(cand) > 760 and cur:
                lines.append(cur); cur = wd
            else:
                cur = cand
        lines.append(cur)
        top = 560
        bw = 860
        d.rounded_rectangle((CX - bw / 2, top, CX + bw / 2, top + 60 + 80 * len(lines)), radius=30, fill=CREAM, outline=INK, width=5)
        for i, ln in enumerate(lines[:4]):
            d.text((CX - bw / 2 + 40, top + 30 + i * 80), ln, font=f, fill=INK)
        if k >= len(txt) and sc.get("source"):
            card(im, CX, top + 80 + 80 * len(lines), "— " + sc["source"], 44, CREAM, bg=SOIL, scale=back((t - 0.5 - dur * 0.55) / 0.3))
    return im


def s_explode(sc, t, dur, objs):
    """분해도: 물건이 서 있다가 부품이 위·옆으로 벌어지며 속이 보임 + 부품 이름표"""
    st = Stage(sc, t, dur)
    rise = back(t / 0.5)
    ex = ease((t - 0.8) / 0.8)
    h = st.prop(sc.get("object"), 0, 0.4, HERO_S * 0.8, max(0.02, min(1.08, rise)), explode=ex)
    im = st.draw()
    title(im, t, sc.get("label", ""))
    anchors = part_anchors(sc.get("object"), 0, 0.4, HERO_S * 0.8 * max(0.02, min(1.08, rise)) * norm_k(sc.get("object")), ex)
    gs = HERO_S * 0.8 * max(0.02, min(1.08, rise)) * norm_k(sc.get("object"))
    found = []
    for k, c in enumerate(sc.get("callouts", [])[:3]):
        pp = part_point(sc.get("object"), c, 0, 0.4, gs, ex)
        if pp:
            found.append((pp, c, back((t - 1.4 - k * 0.45) / 0.35)))
    place_callouts(im, st, found, 50)
    for k, c in enumerate(sc.get("callouts", [])[:3]):
        if any(c == f_[1] for f_ in found):
            continue
        if anchors:
            j = min(len(anchors) - 1, int(round(k * (len(anchors) - 1) / max(1, len(sc.get("callouts", [])[:3]) - 1))))
            ax, ay, az_ = anchors[j]
            a = st.p(ax, ay, az_)
            side = -1 if a[0] > W / 2 else 1
            side = -side
            b = (a[0] + side * 200, a[1] - 30)
            p = back((t - 1.4 - k * 0.45) / 0.35)
            if p > 0 and on_screen(a) and on_screen(b, 20):
                leader(im, a, b)
                card(im, b[0] + side * 40, b[1] - 40, c, 50, INK, scale=min(1, p))
            continue
        p = back((t - 1.4 - k * 0.45) / 0.35)
        if p <= 0:
            continue
        side = -1 if k % 2 == 0 else 1
        a = st.p(side * 0.7, max(0.5, h * (0.9 - 0.3 * k)), 0.4)
        b = (a[0] + side * 200, a[1] - 40)
        if not on_screen(a) or not on_screen(b, 20):
            continue
        leader(im, a, b)
        card(im, b[0] + side * 40, b[1] - 40, c, 50, INK, scale=min(1, p))
    return im


def part_point(spec, text, x, z, s, explode=0.0):
    """이름표 글자와 같은 이름(label)을 가진 부품의 가운데 위치. 못 찾으면 None"""
    import props as PR
    sp = PR.spec_of(spec)
    parts = sp.get("parts") if isinstance(sp, dict) else None
    if not parts or not text:
        return None
    norm = lambda v: re.sub(r"\s", "", str(v or ""))
    tx = norm(text)
    best = None
    for k, pt in enumerate(parts[:40]):
        lb = norm(pt.get("label") or pt.get("name"))
        if lb and (lb == tx or lb in tx or tx in lb):
            best = (k, pt)
            if lb == tx:
                break
    if not best:
        return None
    k, pt = best
    try:
        px, py, pz = [float(v) for v in (pt.get("pos") or [0, 0, 0])[:3]]
        sz = [abs(float(v)) for v in (pt.get("size") or [0.5, 0.5, 0.5])]
        shp = str(pt.get("shape", "box")).lower()
        ox, oy, oz = px, py, pz
        if explode:
            py = py * (1 + 0.35 * explode) + 0.15 * explode
            px = px * (1 + 1.2 * explode) + (0.35 if k % 2 else -0.35) * explode * (1 if abs(px) < 0.05 else 0)
        if shp in ("rod", "tube", "wire", "handle"):
            tx_, ty_, tz_ = [float(v) for v in (pt.get("to") or [ox, oy + 1, oz])[:3]]
            cx, cy, cz = px + (tx_ - ox) / 2, py + (ty_ - oy) / 2, pz + (tz_ - oz) / 2
        elif shp in ("ball", "sphere"):
            cx, cy, cz = px, py + sz[0] * float(pt.get("squash", 1.0)), pz
        elif shp in ("wheel", "disc"):
            cx, cy, cz = px, py + sz[0], pz
        else:
            h = sz[1] if len(sz) > 1 else 0.5
            cx, cy, cz = px, py + h / 2, pz
        cands = [(x + cx * s, cy * s, z + cz * s)]
        if shp not in ("rod", "tube", "wire", "handle"):  # 큰 부품은 겉면 가운데들도 후보(안쪽 말고 보이는 면을 가리키게)
            import props as PR
            bxs = PR.part_boxes([dict(pt, pos=[px, py, pz])])
            if bxs:
                lo_, hi_ = bxs[0][2], bxs[0][3]
                mid = (lo_ + hi_) / 2
                for ax in range(3):
                    for v in (lo_[ax], hi_[ax]):
                        q = mid.copy(); q[ax] = v
                        cands.append((x + q[0] * s, q[1] * s, z + q[2] * s))
        return cands
    except Exception:
        return None


def place_callouts(im, st, items, size=50):
    """이름표 여러 개를 선이 안 엇갈리게 배치: 물건 왼쪽 부품은 왼쪽에, 오른쪽은 오른쪽에, 위아래 순서 그대로.
    items: [(후보 3D 점들, 글자, 나타남 0~1)]"""
    pts = []
    for cands, text, prog in items:
        if prog <= 0 or not cands:
            continue
        # 카메라에 가장 가까운(보이는 면) 후보
        best = min(cands, key=lambda q: st.cam1.depth(q))
        a = st.p(*best)
        if on_screen(a):
            pts.append((a, text, prog))
    if not pts:
        return
    mid = sorted(a[0] for a, _, _ in pts)[len(pts) // 2] if len(pts) > 2 else W / 2
    f = font(size, "black")
    hgt = sum(f.getmetrics()) + 26
    for side in (-1, 1):
        grp = sorted([q for q in pts if (q[0][0] < mid) == (side < 0) or (len(pts) <= 2 and (q[0][0] < W / 2) == (side < 0))],
                     key=lambda q: q[0][1])
        grp = [q for i, q in enumerate(grp) if q not in grp[:i]]
        y_prev = -1e9
        for a, text, prog in grp:
            y = max(a[1] - 70, y_prev + hgt + 14)
            y = min(y, CAP_TOP - hgt - 10)
            y_prev = y
            tw = f.getlength(text) + 52
            cx = a[0] + side * (tw / 2 + 120)
            cx = max(tw / 2 + 20, min(W - tw / 2 - 20, cx))
            hh = card(im, cx, y, text, size, INK, scale=min(1, prog))
            if hh and _RECTS:
                r = _RECTS[-1]
                end = (r[2] if a[0] > r[2] else (r[0] if a[0] < r[0] else a[0]), (r[1] + r[3]) / 2)
                leader(im, a, end)

def part_anchors(spec, x, z, s, explode):
    """조립 모형의 부품 가운데 위치(분해 상태 반영), 위→아래 순서. 부품 이름표를 붙이는 데 씀"""
    import props as PR
    sp = PR.spec_of(spec)
    parts = sp.get("parts") if isinstance(sp, dict) else None
    if not parts:
        return []
    pts = []
    for k, pt in enumerate(parts[:40]):
        try:
            px, py, pz = [float(v) for v in (pt.get("pos") or [0, 0, 0])[:3]]
            sz = [abs(float(v)) for v in (pt.get("size") or [0.5, 0.5, 0.5])]
            h = sz[1] if pt.get("shape", "box") in ("box", "cyl", "cylinder", "cone") and len(sz) > 1 else (2 * sz[0] if sz else 0.5)
            if explode:
                py = py * (1 + 0.35 * explode) + 0.15 * explode
                px = px * (1 + 1.2 * explode) + (0.35 if k % 2 else -0.35) * explode * (1 if abs(px) < 0.05 else 0)
            pts.append((x + px * s, (py + h / 2) * s, z + pz * s))
        except Exception:
            continue
    pts.sort(key=lambda p: -p[1])
    # 높이가 거의 같은 부품은 하나로
    out = []
    for p in pts:
        if not out or abs(out[-1][1] - p[1]) > 0.25 * s:
            out.append(p)
    return out


def s_scale(sc, t, dur, objs):
    """크기 비교: 물건이 하나씩 쌓여 탑이 되고, 옆의 기준(사람·집)과 높이 비교 + 큰 숫자"""
    st = Stage(sc, t, dur)
    n = int(max(3, min(14, sc.get("stack", 10))))
    u = ease((t - 0.2) / (dur * 0.7))
    k_show = int(n * u + 0.999)
    import props as PR
    us = 4.2 / max(0.2, n * PR.height_of(sc.get("object")))  # 다 쌓으면 높이 약 4.2가 되게
    y = 0.0
    for k in range(k_show):
        hh = st.prop(sc.get("object"), 0.9, 0.3, us, 1.0, y0=y, norm=False)
        y += hh or 0.3
    ref = sc.get("ref") or {"prop": "person", "color": "navy", "hat": "hair"}
    rh = st.prop(ref, -1.8, 0.8, 1.2, max(0.02, min(1.0, back(t / 0.4))))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    if sc.get("ref_label"):
        px, py = st.p(-1.8, rh, 0.8)
        card(im, px, py - 80, sc["ref_label"], 40, INK)
    if "value" in sc:
        v_ = sc["value"] * u
        card(im, CX, CARD_Y, bignum(round(v_) if float(sc["value"]).is_integer() else v_) + sc.get("unit", ""), 104, TERRA, scale=ease((t - 0.2) / 0.3))
    return im


def norm_k(spec, lo=0.0, hi=3.4, want=2.4):
    """모형 크기 맞추기: 너무 작거나(먼지 몇 알) 너무 큰 모형을 화면에 알맞은 크기로"""
    try:
        bw, bh, bd = PR_bbox(spec)
        m = max(bh, bw * 0.85, bd * 0.85)
        return want / m if (m < lo or m > hi) and m > 0.05 else 1.0
    except Exception:
        return 1.0


def PR_bbox(spec):
    import props as PR
    return PR.bbox(spec)


def _row_layout(spec, n, gap):
    import props as PR
    bw, bh, bd = PR.bbox(spec)
    n = int(max(1, min(14, n)))
    gap = float(max(0.15, min(1.6, gap)))
    return bw, bd, n, gap, bd * (1 + (n - 1) * gap)


def s_row(sc, t, dur, objs):
    """같은 물건 여러 개 놓기(겹쳐 넣기·주차 칸에 몇 대). 말이 '몇 대가 들어간다'면 이 장면.
    {"kind":"row","object":모형,"count":10,"gap":0.3(1보다 작으면 겹쳐 들어감),"unit":"대","row_label":"철망 카트",
     "zone":"주차 한 칸","zone_m":[2.5,5.0](칸 실제 가로·세로 m),"item_m":1.0(물건 하나 실제 길이 m),
     "b":{"object":모형,"count":4,"gap":1.05,"label":"막힌 카트"}}
    zone이 있으면 실제 크기 비율의 칸을 그리고, 그 안에 여러 줄로 채운다(칸마다 하나씩)."""
    if isinstance(sc.get("groups"), list) and sc["groups"]:  # 나눠 놓기: [{"count":3,"label":"A"},{"count":3,"label":"B"},{"count":1.5,"label":"남음"}]
        base = sc.get("object") or objs.get("_hero_spec")
        rows = [dict(object=g.get("object") or base, count=float(g.get("count", 1)), gap=g.get("gap", sc.get("gap", 1.05)),
                     label=g.get("label", "")) for g in sc["groups"][:4] if isinstance(g, dict)]
    else:
        rows = [dict(object=sc.get("object") or objs.get("_hero_spec"), count=sc.get("count", 6), gap=sc.get("gap", 0.4),
                     label=sc.get("row_label", ""))]
    if isinstance(sc.get("b"), dict) and not sc.get("groups"):
        b = sc["b"]
        rows.append(dict(object=b.get("object") or rows[0]["object"], count=b.get("count", 3), gap=b.get("gap", 1.05),
                         label=b.get("label", "")))
    zone = sc.get("zone")
    items = []  # 행마다 [(x, z)], 배율
    spots = []  # 칸 [(x0, x1, z0, z1)]
    if zone:
        item_m = float(sc.get("item_m") or 1.0)
        if sc.get("zone_m"):
            zw_m, zl_m = [float(v) for v in sc["zone_m"][:2]]
        else:  # 칸 크기를 모르면 물건들을 감싸는 칸으로
            bw0, _, bd0 = PR_bbox(rows[0]["object"])
            n0, g0 = int(max(1, min(30, rows[0]["count"]))), float(max(0.12, min(1.6, rows[0]["gap"])))
            zl_m = item_m * (1 + (n0 - 1) * g0) + 0.3 * item_m
            zw_m = bw0 / max(0.05, bd0) * item_m * 1.6
        wpm = 7.0 / zl_m  # 칸 세로가 화면 속 7칸
        sep_m = zw_m + 1.2
        centers = [0.0] if len(rows) == 1 else ([sep_m / 2, -sep_m / 2] if len(rows) == 2 else [(len(rows) - 1) / 2 * sep_m - k * sep_m for k in range(len(rows))])
        for r, cxm in zip(rows, centers):
            bw, bh, bd = PR_bbox(r["object"])
            f = item_m / max(0.05, bd)  # 모형 단위 → m
            iw, il = bw * f, item_m
            n = int(max(1, min(30, math.ceil(float(r["count"]) - 1e-6))))
            gap = float(max(0.12, min(1.6, r["gap"])))
            step = il * gap
            cap = max(1, int((zl_m - 0.1 - il) / max(0.05, step)) + 1)  # 한 줄(앞→뒤)에 실제로 들어가는 수
            cols = max(1, min(int(zw_m / (iw * 1.08)) or 1, math.ceil(n / cap)))  # 한 줄을 다 채운 뒤 옆 줄로
            per = math.ceil(n / cols)
            if il + (per - 1) * step > zl_m - 0.1 and per > 1:  # 칸에 다 들어가게(겹침을 촘촘히)
                step = (zl_m - 0.1 - il) / (per - 1)
            pos = []
            for j in range(n):
                c, k = j % cols, j // cols
                xm = cxm - zw_m / 2 + (c + 0.5) * zw_m / cols
                zm = zl_m / 2 - il / 2 - 0.05 - k * step
                pos.append((xm * wpm, zm * wpm))
            items.append((pos, f * wpm))
            spots.append(((cxm - zw_m / 2) * wpm, (cxm + zw_m / 2) * wpm, -zl_m / 2 * wpm, zl_m / 2 * wpm))
    else:
        lays = [_row_layout(r["object"], math.ceil(float(r["count"]) - 1e-6), r["gap"]) for r in rows]
        Lmax = max(l[4] for l in lays)
        wsum = sum(l[0] for l in lays) * 1.5
        scale = min(HERO_S, 7.0 / max(0.5, Lmax), 4.2 / max(0.5, wsum))
        L0 = Lmax * scale
        if len(rows) == 1:
            xs = [0.0]
        elif len(rows) == 2:
            xs = [(lays[0][0] + lays[1][0]) / 2 * scale * 0.65, -(lays[0][0] + lays[1][0]) / 2 * scale * 0.65]
        else:  # 여러 무리: 왼쪽부터 순서대로
            w_ = max(l[0] for l in lays) * scale * 1.5
            xs = [(k - (len(rows) - 1) / 2) * w_ for k in range(len(rows))]
        for (bw, bd, n, gap, L1), x in zip(lays, xs):
            z_front = L0 / 2 - bd * scale / 2
            items.append(([(x, z_front - j * bd * gap * scale) for j in range(n)], scale))
    i = sc.get("_i", 0); side = -1 if i % 2 else 1
    u = ease(t / max(0.1, dur))
    cam = dict(target=(0, 0.6, 0), dist=16 - 1.2 * u, azim=-24 * side + 5 * side * u, elev=lerp(42, 36, u), fov=34)
    # 칸·물건 전체가 자막 위 화면 안에 들어오게 카메라 맞춤
    pts = []
    for (pos, k), r in zip(items, rows):
        bw, bh, bd = PR_bbox(r["object"])
        for x, z in pos:
            for dx in (-bw * k / 2, bw * k / 2):
                for dz in (-bd * k / 2, bd * k / 2):
                    pts += [(x + dx, 0.0, z + dz), (x + dx, bh * k, z + dz)]
    for x0, x1, z0, z1 in spots:
        pts += [(x0, 0, z0), (x1, 0, z0), (x0, 0, z1), (x1, 0, z1)]
    if pts:
        cx_ = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
        cam["target"] = (cx_, 0.6, (min(p[2] for p in pts) + max(p[2] for p in pts)) / 2)
    for _ in range(14):
        c_ = E3.Camera(W, H, **cam)
        ps = [c_.proj(p)[0] for p in pts] or [(W / 2, H / 2)]
        if all(60 < px < W - 60 and 240 < py < CAP_TOP - 50 for px, py in ps):
            break
        ys_ = [py for _, py in ps]; xs_ = [px for px, _ in ps]
        if max(ys_) - min(ys_) > CAP_TOP - 340 or max(xs_) - min(xs_) > W - 140:
            cam["dist"] *= 1.1
        else:
            cy = (max(ys_) + min(ys_)) / 2
            cam["target"] = (cam["target"][0], cam["target"][1] - (cy - (240 + CAP_TOP - 50) / 2) / H * cam["dist"] * 0.55, cam["target"][2])
    st = Stage(sc, t, dur, cam=cam)
    k_t = max(0.6, dur * 0.65)
    if spots:  # 주차 칸처럼: 양옆과 안쪽 흰 선, 앞은 열림
        sc_ = st.scene; sc_.layer = sc_.ground
        up = np.array([0, 1, 0.])
        for x0, x1, z0, z1 in spots:
            sc_.quad([(x0, 0.01, z0), (x1, 0.01, z0), (x1, 0.01, z1), (x0, 0.01, z1)], (26, 38, 74), up)
            for (ax_, az_), (bx_, bz_) in (((x0, z1), (x0, z0)), ((x0, z0), (x1, z0)), ((x1, z0), (x1, z1))):
                dx, dz = bx_ - ax_, bz_ - az_; ln = math.hypot(dx, dz); nx, nz = -dz / ln * 0.08, dx / ln * 0.08
                sc_.quad([(ax_ + nx, 0.02, az_ + nz), (bx_ + nx, 0.02, bz_ + nz), (bx_ - nx, 0.02, bz_ - nz), (ax_ - nx, 0.02, az_ - nz)], (235, 240, 255), up)
        sc_.layer = sc_.items
    shown = []
    for r, (pos, k) in zip(rows, items):
        n = len(pos)
        cnt = float(r["count"])
        frac = cnt - math.floor(cnt + 1e-6)
        k_show = int(n * ease((t - 0.25) / k_t) + 0.999)
        for j in range(k_show):
            x, z = pos[j]
            g = max(0.02, min(1.0, back((t - 0.25 - j * k_t / n) / 0.3 + 1)))
            if j == n - 1 and frac > 0.05:  # 반 잔·반 개처럼 남는 몫은 작게
                g *= 0.5 + 0.5 * frac
            st.prop(r["object"], x, z, k, g, norm=False)
        shown.append(cnt if k_show >= n else min(k_show, math.floor(cnt + 1e-6)))
    im = st.draw()
    unit = sc.get("unit", "")
    for ri, (r, k_show, (pos, k)) in enumerate(zip(rows, shown, items)):
        num = (f"{k_show:g}" if isinstance(k_show, float) else str(k_show))
        lab = (r["label"] + "  " if r["label"] else "") + f"{num}{unit}"
        if spots:
            x0, x1, z0, z1 = spots[ri]
            px, py = st.p((x0 + x1) / 2, 0.0, z1 + 0.3)
        else:
            px, py = st.p(pos[0][0], 0.0, pos[0][1] + 0.6)
        card(im, max(190, min(W - 190, px)), py + 20, lab, 48, INK, scale=ease((t - 0.2) / 0.3))
    if spots:
        x0, x1, z0, z1 = spots[0]
        px, py = st.p((x0 + x1) / 2, 0.0, z0)
        card(im, max(170, min(W - 170, px)), max(250, py - 80), zone, 40, INK, scale=ease((t - 0.1) / 0.3))
    return im


CAP_GUARD = 1330  # 자막(1470) 위까지만


def scene_sfx(sc, start, dur):
    """장면 효과음 [(초, 이름)]. 자잘한 움직임 소리(쿵·딸깍)를 남발하면 싸 보여서,
    장면이 바뀔 때 아주 작은 휙 소리 + 대본이 고른 그 물건 소리(장면당 하나)만 낸다."""
    k = sc.get("kind", "object")
    ev = []
    if sc.get("_i", 0) > 0:
        ev.append((0.0, "whoosh"))
    if sc.get("sfx"):
        ev.append((0.45, sc["sfx"]))
    elif k == "explode":
        ev.append((0.8, "clack"))
    elif k == "counter":
        ev.append((0.3 + dur * 0.6, "pop"))
    elif k == "row":  # 하나씩 놓일 때 작은 소리(앞 4개만)
        n = int(max(1, min(14, sc.get("count", 6))))
        k_t = max(0.6, dur * 0.65)
        ev += [(0.25 + j * k_t / n + 0.05, "clack") for j in range(min(n, 4))]
    return [(start + t, nm) for t, nm in ev if t < dur]


KINDS = {"row": s_row, "explode": s_explode, "scale": s_scale, "process": s_process, "zoom": s_zoom, "move": s_move, "talk": s_talk, "object": s_object,
         "counter": s_counter,
         "versus": s_versus, "quote": s_quote}


def frame(sc, t, dur, objs=None):
    """한 장면의 t초 화면 (RGB). objs: {"object"/"left"/"right"/"stepN": RGBA 그림}"""
    fn = KINDS.get(sc.get("kind"), s_object)
    TITLE_DELAY[0] = 2.7 if sc.get("_i", 0) == 0 else 0.0
    OUTRO[0] = ease((t - (dur - 0.45)) / 0.35) if sc.get("_last") is not True else 0.0
    _RECTS.clear()
    try:
        im = fn(sc, t, dur, objs or {})
    except Exception as e:  # 대본 값이 이상해도 영상이 멈추지 않게
        print("  그래픽 장면 오류, 기본 장면으로:", e)
        im = s_object({"label": sc.get("label", ""), "_i": sc.get("_i", 0)}, t, dur, objs or {})
    return im.convert("RGB")


def hero_shot(spec, w=1080, h=1414):
    """썸네일용: 물건 전체가 잘리지 않고 크게, 가운데에 오는 한 장(살짝 내려다보는 3/4 구도)"""
    k = HERO_S * norm_k(spec)
    r = _Rec_pts(spec, k)
    lo, hi = r.min(0), r.max(0)
    c = (lo + hi) / 2
    cam = dict(target=(float(c[0]), float(c[1]), float(c[2])), dist=float(np.linalg.norm(hi - lo)) * 2.0 + 1, azim=-32, elev=14, fov=30)
    for _ in range(12):  # 가장자리 여백 8% 안에 다 들어오게 + 가운데로
        cm = E3.Camera(w, h, **cam)
        ps = np.array([cm.proj(p)[0] for p in r])
        x0, y0 = ps.min(0); x1, y1 = ps.max(0)
        mx, my = w * 0.08, h * 0.08
        if x0 < mx or x1 > w - mx or y0 < my or y1 > h - my:
            cam["dist"] *= 1.08
        elif (x1 - x0) < w * 0.7 and (y1 - y0) < h * 0.7:
            cam["dist"] *= 0.93
        else:
            break
    st = Stage(dict(kind="object", object=spec), 2.0, 3.0, cam=cam, size=(w, h))
    st.prop(spec, 0, 0.4, HERO_S, 1.0)
    return st.draw().convert("RGB")


def _Rec_pts(spec, k):
    import props as PR
    rec = PR._Rec()
    PR.draw(rec, spec, 0, 0.4, k * 1.0)
    return np.array(rec.pts) if rec.pts else np.array([[0, 0, 0.4], [0, 2, 0.4]], float)
