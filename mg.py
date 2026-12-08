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
import math, random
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
TITLE_Y = 465
CARD_Y = 1290  # 큰 카드 위치 (자막 1500보다 위)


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
    if scale <= 0.05 or not text:
        return 0
    f = font(max(10, int(size * scale)), "black")
    tw = f.getlength(text); asc, des = f.getmetrics()
    w, h = tw + pad * 2 * scale, asc + des + pad * scale
    if anchor == "bottom":
        y -= h
    cx = max(w / 2 + 20, min(W - w / 2 - 20, cx))
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.rounded_rectangle((cx - w / 2 + 6, y + 8, cx + w / 2 + 6, y + h + 8), radius=int(24 * scale), fill=(90, 70, 50, 90))
    d.rounded_rectangle((cx - w / 2, y, cx + w / 2, y + h), radius=int(24 * scale), fill=bg + (255,),
                        outline=shade(INK, 1.4) + (255,), width=3)
    d.text((cx - tw / 2, y + pad * scale * 0.4), text, font=f, fill=fg)
    im.alpha_composite(lay)
    return h


def title(im, t, s, col=INK):
    if not s:
        return
    a = ease(t / 0.4)
    f = font(84, "black")
    while f.getlength(s) > W - 80 and f.size > 50:
        f = font(f.size - 4, "black")
    tw = f.getlength(s)
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).text(((W - tw) / 2, TITLE_Y + (1 - a) * 30), s, font=f, fill=col + (int(255 * a),))
    im.alpha_composite(lay)



# ---------- 3D 장면 ----------
import engine3d as E3

SS = 2  # 2배로 그려서 줄임(계단 현상 없앰)
AZ = [-40, -24, -52, -32, -46, -20, -36]
HALF = 3.6


class Stage:
    """한 장면의 3D 무대: 카메라가 천천히 돌며 다가감"""

    def __init__(self, sc, t, dur, water=False):
        i = sc.get("_i", 0)
        u = ease(t / max(0.1, dur))
        az = AZ[i % len(AZ)] + 9 * u
        dist = 30.5 - 3.0 * u
        kw = dict(target=(0, 1.0, 0), dist=dist, azim=az, elev=27, fov=30)
        self.cam = E3.Camera(W * SS, H * SS, **kw)
        self.cam1 = E3.Camera(W, H, **kw)
        self.scene = E3.Scene(self.cam)
        E3.slab(self.scene, HALF, HALF, seed=i, water=water,
                grass=[(132, 170, 86), (150, 168, 96), (178, 160, 112)][i % 3])

    def p(self, x, y, z):
        return self.cam1.proj((x, y, z))[0]

    def draw(self):
        big = self.scene.render(E3.background(W * SS, H * SS))
        return big.resize((W, H), Image.LANCZOS)


def leader(im, p0, p1):
    d = ImageDraw.Draw(im)
    d.line((p0, p1), fill=INK, width=4)
    d.ellipse((p0[0] - 9, p0[1] - 9, p0[0] + 9, p0[1] + 9), fill=TERRA)


def s_object(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    obj = objs.get("object") or placeholder(sc.get("object", ""))
    rise = back(t / 0.55)
    hgt = 4.6 * max(0.02, rise)
    st.scene.sprite(obj, 0, 0.6, hgt)
    im = st.draw()
    title(im, t, sc.get("label", ""))
    for k, c in enumerate(sc.get("callouts", [])[:3]):
        p = back((t - 0.7 - k * 0.55) / 0.35)
        if p <= 0:
            continue
        side = -1 if k % 2 == 0 else 1
        a = st.p(side * 0.9, 3.2 - k * 0.9, 0.6)
        b = (a[0] + side * 190, a[1] - 60)
        leader(im, a, b)
        card(im, b[0] + side * 40, b[1] - 40, c, 52, INK, scale=min(1, p))
    return im


def s_counter(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    u = ease((t - 0.3) / (dur * 0.6))
    if objs.get("object") is not None:
        st.scene.sprite(objs["object"], 0, 0.4, 4.0 * max(0.02, back(t / 0.5)))
    else:
        n = 9
        for k in range(n):
            x, z = -2.0 + 2.0 * (k % 3), -2.0 + 2.0 * (k // 3)
            h = 0.3 + 2.6 * ease((u * n - k) / 1.5)
            if k <= u * n + 1:
                st.scene.box(x, z, 1.0, 1.0, h, PALETTE[k % 4])
    im = st.draw()
    title(im, t, sc.get("label", ""))
    val = f"{int(sc['value'] * u):,}{sc.get('unit', '')}"
    pop = 1 + 0.15 * max(0, 1 - abs(t - (0.3 + dur * 0.6)) / 0.25)
    card(im, CX, CARD_Y, val, 112, TERRA, scale=ease((t - 0.2) / 0.3) * pop)
    return im


def s_compare(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    items = sc["items"][:3]
    mx = max(float(v) for _, v, _ in items) or 1
    n = len(items)
    dec = sc.get("decimals", 0 if all(float(v).is_integer() for _, v, _ in items) else 1)
    tops = []
    for k, (name, val, unit) in enumerate(items):
        val = float(val)
        x = -2.0 + 4.0 * (k / max(1, n - 1)) if n > 1 else 0
        u = back((t - 0.35 - k * 0.7) / 0.6)
        h = 3.6 * (val / mx) * max(0, u)
        st.scene.box(x, 0.3, 1.3, 1.3, h, PALETTE[k % 4])
        tops.append((x, h, u, name, val, unit, k))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    for x, h, u, name, val, unit, k in tops:
        if u > 0.05:
            px, py = st.p(x, h, 0.3)
            card(im, px, py - 190, f"{val * min(1, u):,.{dec}f}{unit}", 66, shade(PALETTE[k % 4], 0.8), scale=min(1, u))
            card(im, px, py - 100, name, 40, INK, scale=min(1, u))
    p0 = 0.35 + 0.7 * (n - 1) + 0.7
    if sc.get("punch") and t > p0:
        card(im, CX, CARD_Y, sc["punch"], 76, CREAM, bg=TERRA, scale=back((t - p0) / 0.4))
    return im


def s_timeline(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    s, e = sc["start"], sc["end"]
    a0, a1 = (-3.1, 0, 2.2), (3.1, 0, 0.6)
    u = ease((t - 0.3) / (dur * 0.6))
    st.scene.path(a0, a1, u, (226, 200, 152), width=0.5)
    marks = sorted(sc.get("marks", []))
    shown = []
    for k, (yr, name) in enumerate(marks):
        p = (yr - s) / (e - s) if e != s else 0
        if p > u + 1e-6:
            continue
        x, z = a0[0] + (a1[0] - a0[0]) * p, a0[2] + (a1[2] - a0[2]) * p
        pop = back((u - p) * dur / 0.5) if u < 1 else 1
        hgt = (1.2 + (k % 2) * 0.7) * max(0.05, pop)
        col = TERRA if k in (0, len(marks) - 1) else TEAL
        st.scene.pole_flag(x, z, hgt, shade(SOIL, 0.8), col)
        shown.append((x, z, hgt, pop, yr, name))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    for x, z, hgt, pop, yr, name in shown:
        px, py = st.p(x, hgt, z)
        yt = f"기원전 {-yr}년" if yr < 0 else f"{yr}년"
        card(im, px, py - 150, name, 50, INK, scale=min(1, pop))
        card(im, px, py - 72, yt, 34, shade(INK, 1.6), scale=min(1, pop))
    return im


def s_list(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    items = sc["items"][:4]
    n = len(items)
    tops = []
    for k, it in enumerate(items):
        p = back((t - 0.3 - k * (dur * 0.7 / max(1, n))) / 0.35)
        x = -2.4 + 4.8 * k / max(1, n - 1)
        z = 0.8 if k % 2 else -0.4
        if p > 0:
            st.scene.box(x, z, 1.0, 1.0, 0.8 * p, PALETTE[k % 4])
            tops.append((x, z, p, it, k))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    for x, z, p, it, k in tops:
        px, py = st.p(x, 0.8 * p, z)
        card(im, px, py - 160, f"{k + 1}", 54, CREAM, bg=PALETTE[k % 4], scale=min(1, p))
        card(im, px, py - 80, it, 42, INK, scale=min(1, p))
    return im


def s_process(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    steps = sc.get("steps", [])[:3]
    n = max(1, len(steps))
    seg = max(0.6, (dur - 0.4) / n)
    pos = [(-2.4 + 4.8 * k / max(1, n - 1) if n > 1 else 0, 0.9 if k % 2 else -0.3) for k in range(n)]
    labels = []
    for k, stp in enumerate(steps):
        name = stp[0] if isinstance(stp, list) else str(stp)
        desc = stp[1] if isinstance(stp, list) and len(stp) > 1 else name
        p = back((t - 0.25 - k * seg) / 0.45)
        x, z = pos[k]
        if k > 0:
            a = ease((t - 0.25 - k * seg + 0.35) / 0.35)
            st.scene.path((pos[k - 1][0] + 0.7, 0, pos[k - 1][1]), (x - 0.7, 0, z), a, TERRA, width=0.22)
        if p > 0:
            st.scene.sprite(objs.get(f"step{k}") or placeholder(desc), x, z, 2.6 * max(0.02, p))
            labels.append((x, z, p, f"{k + 1}. {name}"))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    for x, z, p, txt in labels:
        px, py = st.p(x, 0, z)
        card(im, px, py + 20, txt, 42, INK, scale=min(1, p))
    return im


def s_zoom(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    obj = objs.get("object") or placeholder(sc.get("object", ""))
    hgt = 4.4
    x0 = -1.0
    st.scene.sprite(obj, x0, 0.6, hgt * max(0.02, back(t / 0.45)))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    p = back((t - 0.8) / 0.5)
    if p > 0:
        bx, by = st.p(x0, 0, 0.6)
        tx, ty = st.p(x0, hgt, 0.6)
        hh = by - ty
        ww = obj.width * hh / obj.height
        zx, zy = sc.get("zoom_at", [0.5, 0.4])
        sx, sy = bx - ww / 2 + ww * zx, ty + hh * zy
        r_src = max(20, int(obj.height * 0.12))
        cx0, cy0 = obj.width * zx, obj.height * zy
        patch = obj.crop((int(cx0 - r_src), int(cy0 - r_src), int(cx0 + r_src), int(cy0 + r_src)))
        R = int(210 * min(1, p))
        if R > 10:
            patch = patch.resize((2 * R, 2 * R), Image.LANCZOS)
            disk = Image.new("RGBA", (2 * R, 2 * R), CREAM + (255,))
            disk.alpha_composite(patch)
            m = Image.new("L", (2 * R, 2 * R), 0)
            ImageDraw.Draw(m).ellipse((0, 0, 2 * R - 1, 2 * R - 1), fill=255)
            mx, my = CX + 250, 820
            d = ImageDraw.Draw(im)
            d.line((sx, sy, mx, my), fill=INK, width=4)
            d.ellipse((sx - 40, sy - 40, sx + 40, sy + 40), outline=INK, width=5)
            im.paste(disk, (mx - R, my - R), m)
            d = ImageDraw.Draw(im)
            d.ellipse((mx - R, my - R, mx + R, my + R), outline=INK, width=10)
            d.line((mx + R * 0.7, my + R * 0.7, mx + R * 1.05, my + R * 1.05), fill=INK, width=22)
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
    st.scene.sprite(objs.get("object") or placeholder(sc.get("object", "")), x, z, 2.4, y0=0.05 + 0.08 * math.sin(t * 5))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    for (x, _, z), name in ((a0, sc.get("from", "")), (a1, sc.get("to", ""))):
        px, py = st.p(x, 1.8, z)
        card(im, px, py - 90, name, 46, INK)
    return im


def s_talk(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    x0 = -1.2
    st.scene.sprite(objs.get("object") or placeholder(sc.get("object", "figure")), x0, 0.6, 4.2 * max(0.02, back(t / 0.45)))
    im = st.draw()
    hx, hy = st.p(x0 + 0.3, 3.9, 0.6)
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
        bx, by = CX + 20, 540
        d = ImageDraw.Draw(im)
        d.polygon([(bx + 40, by + bh - 4), (bx + 110, by + bh - 4), (hx, hy)], fill=CREAM, outline=INK)
        d.rounded_rectangle((bx - 10, by, bx - 10 + bw, by + bh), radius=36, fill=CREAM, outline=INK, width=5)
        shown, left = [], k
        for l in lines:
            shown.append(l[:max(0, left)]); left -= len(l) + 1
        for i, l in enumerate(shown):
            d.text((bx + 25, by + 25 + i * 76), l, font=f, fill=INK)
        if k >= len(txt) and sc.get("source"):
            card(im, bx - 10 + bw / 2, by + bh + 20, "— " + sc["source"], 40, CREAM, bg=SOIL, scale=back((t - 0.5 - dur * 0.5) / 0.3))
    return im


def s_versus(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    pos = {"left": (-1.8, 0.4), "right": (1.8, 0.4)}
    shown = []
    for k, side in enumerate(("left", "right")):
        name = (sc.get(side) or ["", None])[0]
        desc = (sc.get(side) or ["", ""])[1] if len(sc.get(side) or []) > 1 else ""
        p = back((t - 0.3 - k * 0.6) / 0.5)
        x, z = pos[side]
        if p > 0:
            st.scene.sprite(objs.get(side) or placeholder(desc or "figure"), x, z, 3.4 * max(0.02, p))
            shown.append((x, z, p, name))
    im = st.draw()
    title(im, t, sc.get("label", ""))
    for x, z, p, name in shown:
        px, py = st.p(x, 3.4 * min(1, p), z)
        card(im, px, py - 90, name, 46, INK, scale=min(1, p))
    if t > 1.0:
        vx, vy = st.p(0, 2.0, 0.4)
        card(im, vx, vy - 40, "VS", 70, CREAM, bg=TERRA, scale=back((t - 1.0) / 0.3))
    if sc.get("punch") and t > 1.8:
        card(im, CX, CARD_Y, sc["punch"], 72, CREAM, bg=TERRA, scale=back((t - 1.8) / 0.4))
    return im


def s_quote(sc, t, dur, objs):
    st = Stage(sc, t, dur)
    im = st.draw()
    d = ImageDraw.Draw(im)
    u = ease(t / 0.5)
    w = int(760 * u)
    top = 640
    d.rounded_rectangle((CX - w / 2, top, CX + w / 2, top + 420), radius=20, fill=(244, 228, 196), outline=shade(SOIL, 1.1), width=6)
    for sx in (CX - w / 2, CX + w / 2):
        d.rounded_rectangle((sx - 26, top - 20, sx + 26, top + 440), radius=24, fill=shade(SOIL, 0.9))
    if u >= 0.98:
        txt = sc.get("text", "")
        k = int(len(txt) * ease((t - 0.5) / max(0.3, dur * 0.55)))
        f = font(56, "black")
        lines, cur = [], ""
        for wd in txt[:k].split(" "):
            cand = (cur + " " + wd).strip()
            if f.getlength(cand) > 640 and cur:
                lines.append(cur); cur = wd
            else:
                cur = cand
        lines.append(cur)
        for i, ln in enumerate(lines[:4]):
            d.text((CX - 320, top + 50 + i * 82), ln, font=f, fill=INK)
        if k >= len(txt) and sc.get("source"):
            card(im, CX, top + 450, "— " + sc["source"], 44, CREAM, bg=SOIL, scale=back((t - 0.5 - dur * 0.55) / 0.3))
    return im


KINDS = {"process": s_process, "zoom": s_zoom, "move": s_move, "talk": s_talk, "object": s_object,
         "counter": s_counter, "compare": s_compare, "timeline": s_timeline, "list": s_list,
         "versus": s_versus, "quote": s_quote}


def frame(sc, t, dur, objs=None):
    """한 장면의 t초 화면 (RGB). objs: {"object"/"left"/"right"/"stepN": RGBA 그림}"""
    fn = KINDS.get(sc.get("kind"), s_object)
    try:
        im = fn(sc, t, dur, objs or {})
    except Exception as e:  # 대본 값이 이상해도 영상이 멈추지 않게
        print("  그래픽 장면 오류, 기본 장면으로:", e)
        im = s_object({"label": sc.get("label", ""), "_i": sc.get("_i", 0)}, t, dur, objs or {})
    return im.convert("RGB")
