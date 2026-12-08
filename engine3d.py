"""작은 3D 엔진 (외부 프로그램 없이 PIL+numpy). 원근 카메라가 실제로 돌고 다가가며,
면마다 빛 계산(램버트) + 바닥 그림자 + 화가 알고리즘(먼 것부터)으로 그림.
좌표: x 오른쪽, y 위, z 앞(카메라 쪽). 땅 판 윗면 y=0.
"""
import math, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

LIGHT = np.array([-0.45, 0.8, 0.55]); LIGHT = LIGHT / np.linalg.norm(LIGHT)


class Camera:
    def __init__(self, W, H, target=(0, 1.2, 0), dist=17.0, azim=-38, elev=30, fov=34):
        self.W, self.H = W, H
        self.target = np.array(target, float)
        a, e = math.radians(azim), math.radians(elev)
        self.pos = self.target + dist * np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
        f = self.target - self.pos; f /= np.linalg.norm(f)
        r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r)
        u = np.cross(r, f)
        self.f, self.r, self.u = f, r, u
        self.focal = (H / 2) / math.tan(math.radians(fov) / 2)

    def proj(self, p):
        v = np.asarray(p, float) - self.pos
        z = v @ self.f
        if z < 0.1:
            z = 0.1
        return (self.W / 2 + (v @ self.r) * self.focal / z, self.H / 2 - (v @ self.u) * self.focal / z), z

    def depth(self, p):
        return float((np.asarray(p, float) - self.pos) @ self.f)


def lit(col, n, amb=0.58):
    k = amb + (1 - amb) * max(0.0, float(np.dot(n, LIGHT)))
    return tuple(max(0, min(255, int(c * k))) for c in col[:3])


class Scene:
    """그릴 것 모음. add_* 로 넣고 render()로 그림"""

    def __init__(self, cam):
        self.cam = cam
        self.items = []  # (depth, kind, data)
        self.ground = []  # 땅 판(그림자보다 먼저 그림)
        self.shadows = []
        self.layer = self.items

    # ---- 도형 ----
    def quad(self, pts, col, n=None, outline=None):
        pts = [np.array(p, float) for p in pts]
        if n is None:
            n = np.cross(pts[1] - pts[0], pts[2] - pts[0]); n = n / (np.linalg.norm(n) + 1e-9)
        c = sum(pts) / len(pts)
        if np.dot(n, self.cam.pos - c) <= 0:  # 뒷면은 안 그림
            return
        self.layer.append((self.cam.depth(c), "poly", ([self.cam.proj(p)[0] for p in pts], lit(col, n), outline)))

    def box(self, x, z, w, d, h, col, y0=0.0, shadow=True, top_col=None):
        if h <= 0.001:
            return
        x0, x1, z0, z1, y1 = x - w / 2, x + w / 2, z - d / 2, z + d / 2, y0 + h
        P = lambda a, b, c: (a, b, c)
        self.quad([P(x0, y1, z1), P(x1, y1, z1), P(x1, y1, z0), P(x0, y1, z0)], top_col or col, np.array([0, 1, 0.]))
        self.quad([P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)], col, np.array([0, 0, 1.]))
        self.quad([P(x1, y0, z1), P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1)], col, np.array([1, 0, 0.]))
        self.quad([P(x0, y0, z0), P(x0, y0, z1), P(x0, y1, z1), P(x0, y1, z0)], col, np.array([-1, 0, 0.]))
        self.quad([P(x1, y0, z0), P(x0, y0, z0), P(x0, y1, z0), P(x1, y1, z0)], col, np.array([0, 0, -1.]))
        if shadow and y0 <= 0.01:
            self.shadows.append(("rect", x + 0.25 * h * 0.35, z + 0.12 * h * 0.3, w * 1.05, d * 1.05, min(1, h / 3)))

    def pole_flag(self, x, z, h, col, flag_col, flag_scale=1.0):
        self.box(x, z, 0.12, 0.12, h, col, shadow=False)
        s = flag_scale
        pts = [(x + 0.06, h, z), (x + 0.06 + 0.9 * s, h - 0.25 * s, z), (x + 0.06, h - 0.5 * s, z)]
        c = sum(np.array(p) for p in pts) / 3
        self.items.append((self.cam.depth(c) - 0.01, "poly", ([self.cam.proj(p)[0] for p in pts], lit(flag_col, np.array([0, 0, 1.])), None)))
        self.shadows.append(("blob", x + 0.3, z + 0.2, 0.5, 0.3, 0.5))

    def sprite(self, img, x, z, height, y0=0.0, alpha=1.0):
        """AI 사물 그림을 3D 위치에 세움(카메라를 향함, 원근에 맞게 크기 변함)"""
        if img is None or height <= 0.02:
            return
        (bx, by), zb = self.cam.proj((x, y0, z))
        (tx, ty), _ = self.cam.proj((x, y0 + height, z))
        hh = max(2, int(by - ty))
        ww = max(2, int(img.width * hh / img.height))
        self.items.append((self.cam.depth((x, y0 + height * 0.3, z)), "sprite", (img, bx, by, ww, hh, alpha)))
        w_world = height * img.width / img.height
        self.shadows.append(("blob", x + 0.25, z + 0.15, w_world * 0.9, w_world * 0.45, 0.8 * alpha))

    def path(self, p0, p1, u, col, width=0.35, y=0.02):
        """땅 위 길(띠). u만큼 그려짐"""
        if u <= 0:
            return
        p0, p1 = np.array(p0, float), np.array(p1, float)
        pe = p0 + (p1 - p0) * u
        dvec = pe - p0; L = np.linalg.norm(dvec) + 1e-9
        nvec = np.array([-dvec[2], 0, dvec[0]]) / L * width / 2
        pts = [p0 + nvec + [0, y, 0], pe + nvec + [0, y, 0], pe - nvec + [0, y, 0], p0 - nvec + [0, y, 0]]
        self.items.append((self.cam.depth(p0) + 50, "poly", ([self.cam.proj(p)[0] for p in pts], lit(col, np.array([0, 1, 0.])), None)))

    # ---- 그리기 ----
    def render(self, bg, ss=1):
        im = bg.copy()
        dg = ImageDraw.Draw(im)
        for _, kind, data in sorted(self.ground, key=lambda it: -it[0]):
            pts, col, outline = data
            dg.polygon(pts, fill=col, outline=outline)
        # 그림자: 바닥(y=0)에 투영한 흐린 얼룩
        if self.shadows:
            sh = Image.new("L", im.size, 0)
            ds = ImageDraw.Draw(sh)
            for kind, x, z, w, d, a in self.shadows:
                pts = [self.cam.proj((x + dx * w / 2, 0.01, z + dz * d / 2))[0] for dx, dz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                if kind == "blob":
                    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                    ds.ellipse((min(xs), min(ys), max(xs), max(ys)), fill=int(150 * a))
                else:
                    ds.polygon(pts, fill=int(130 * a))
            sh = sh.filter(ImageFilter.GaussianBlur(18))
            dark = Image.new("RGB", im.size, (60, 45, 30))
            im = Image.composite(dark, im, sh.point(lambda v: int(v * 0.55)))
        im = im.convert("RGBA")
        d = ImageDraw.Draw(im)
        for _, kind, data in sorted(self.items, key=lambda it: -it[0]):
            if kind == "poly":
                pts, col, outline = data
                d.polygon(pts, fill=col, outline=outline)
            elif kind == "sprite":
                img, bx, by, ww, hh, alpha = data
                o = img.resize((ww, hh), Image.BILINEAR)
                if alpha < 1:
                    o.putalpha(o.getchannel("A").point(lambda v: int(v * alpha)))
                im.alpha_composite(o, (int(bx - ww / 2), int(by - hh)))
                d = ImageDraw.Draw(im)
        return im


def slab(scene, half_w=3.6, half_d=3.6, thick=1.3, grass=(132, 170, 86), soil=(126, 86, 56), seed=0, water=False):
    """잘라낸 땅 판: 윗면 잔디(또는 물) + 흙 층 옆면 + 잔디 점"""
    x0, x1, z0, z1 = -half_w, half_w, -half_d, half_d
    top = (86, 160, 196) if water else grass
    sc = scene
    sc.layer = sc.ground
    sc.quad([(x0, 0, z1), (x1, 0, z1), (x1, 0, z0), (x0, 0, z0)], top, np.array([0, 1, 0.]))
    # 옆면을 층으로 나눠 줄무늬
    layers = 4
    for k in range(layers):
        ya, yb = -thick * k / layers, -thick * (k + 1) / layers
        c = tuple(int(v * (1.0 if k % 2 == 0 else 0.9)) for v in soil)
        sc.quad([(x0, yb, z1), (x1, yb, z1), (x1, ya, z1), (x0, ya, z1)], c, np.array([0, 0, 1.]))
        sc.quad([(x1, yb, z1), (x1, yb, z0), (x1, ya, z0), (x1, ya, z1)], c, np.array([1, 0, 0.]))
        sc.quad([(x0, yb, z0), (x0, yb, z1), (x0, ya, z1), (x0, ya, z0)], c, np.array([-1, 0, 0.]))
        sc.quad([(x1, yb, z0), (x0, yb, z0), (x0, ya, z0), (x1, ya, z0)], c, np.array([0, 0, -1.]))
    # 잔디 덩어리(작은 상자들) — 입체감
    rnd = random.Random(11 + seed)
    if not water:
        for _ in range(70):
            x, z = rnd.uniform(x0 + 0.3, x1 - 0.3), rnd.uniform(z0 + 0.3, z1 - 0.3)
            s = rnd.uniform(0.12, 0.28)
            c = tuple(int(v * rnd.choice([0.86, 0.93, 1.07])) for v in grass)
            sc.quad([(x - s, 0.015, z + s), (x + s, 0.015, z + s), (x + s, 0.015, z - s), (x - s, 0.015, z - s)], c, np.array([0, 1, 0.]))
        sc.layer = sc.items
        # 작은 돌·풀 덤불
        for _ in range(10):
            x, z = rnd.choice([rnd.uniform(x0 + 0.4, x0 + 1.4), rnd.uniform(x1 - 1.4, x1 - 0.4)]), rnd.uniform(z0 + 0.4, z1 - 0.4)
            s = rnd.uniform(0.15, 0.3)
            sc.box(x, z, s, s, s * 0.8, rnd.choice([(150, 146, 136), tuple(int(v * 0.8) for v in grass)]), shadow=False)
    sc.layer = sc.items
    return sc


_BG = {}


def background(W, H):
    if (W, H) not in _BG:
        im = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(im)
        top, bot = (247, 240, 227), (219, 203, 180)
        for y in range(H):
            k = y / H
            d.line((0, y, W, y), fill=tuple(int(top[i] * (1 - k) + bot[i] * k) for i in range(3)))
        _BG[(W, H)] = im
    return _BG[(W, H)]
