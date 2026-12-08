"""코드로 만드는 단순한 로우폴리 3D 모형 모음 (AI 그림 대신, 비용 0원).
각 함수는 (scene, x, z, s=크기배율, y0=바닥높이, **옵션)을 받아 장면에 면을 추가하고, 모형 높이(월드 단위)를 돌려준다.
대본에서는 {"prop": "person", "color": "white", "hat": "crown", "hold": "mirror"} 처럼 고른다.
"""
import math
import numpy as np

COL = {
    "white": (236, 230, 214), "red": (196, 70, 58), "blue": (70, 110, 170), "green": (92, 150, 90),
    "yellow": (232, 186, 70), "brown": (140, 96, 60), "black": (60, 56, 54), "purple": (130, 90, 150),
    "gold": (226, 178, 60), "bronze": (190, 136, 64), "gray": (150, 146, 138), "orange": (222, 126, 60),
    "hemp": (200, 176, 130), "navy": (52, 66, 110), "pink": (220, 140, 150),
}
SKIN = (236, 200, 160)


def c(name, default="white"):
    if isinstance(name, (list, tuple)):
        return tuple(name)
    return COL.get(str(name or default).lower(), COL.get(default, (200, 200, 200)))


# ---------- 기본 도형 ----------
def prism(sc, x, z, r, h, col, y0=0.0, n=8, r_top=None, top_col=None, rot=0.0):
    """세운 다각기둥(원통 근사). r_top을 주면 위가 좁아지는 기둥(치마·화분 모양)"""
    if h <= 0:
        return
    rt = r if r_top is None else r_top
    ang = [rot + 2 * math.pi * k / n for k in range(n)]
    bot = [(x + r * math.cos(a), y0, z + r * math.sin(a)) for a in ang]
    top = [(x + rt * math.cos(a), y0 + h, z + rt * math.sin(a)) for a in ang]
    for k in range(n):
        k2 = (k + 1) % n
        am = rot + 2 * math.pi * (k + 0.5) / n
        slope = (r - rt) / max(1e-6, h)
        nrm = np.array([math.cos(am), slope, math.sin(am)]); nrm /= np.linalg.norm(nrm)
        sc.quad([bot[k], bot[k2], top[k2], top[k]], col, nrm)
    if rt > 0.001:
        sc.quad(top, top_col or col, np.array([0, 1, 0.]))


def cone(sc, x, z, r, h, col, y0=0.0, n=8):
    ang = [2 * math.pi * k / n for k in range(n)]
    apex = (x, y0 + h, z)
    for k in range(n):
        a, b = ang[k], ang[(k + 1) % n]
        p1 = (x + r * math.cos(a), y0, z + r * math.sin(a))
        p2 = (x + r * math.cos(b), y0, z + r * math.sin(b))
        am = (a + b) / 2
        nrm = np.array([math.cos(am), r / max(1e-6, h), math.sin(am)]); nrm /= np.linalg.norm(nrm)
        sc.quad([p2, p1, apex], col, nrm)


def ball(sc, x, y, z, r, col, lat=5, lon=8, sy=1.0):
    """로우폴리 공 (sy로 위아래 늘림)"""
    for i in range(lat):
        t0, t1 = math.pi * i / lat - math.pi / 2, math.pi * (i + 1) / lat - math.pi / 2
        for j in range(lon):
            p0, p1 = 2 * math.pi * j / lon, 2 * math.pi * (j + 1) / lon
            pts = []
            for (t, p) in ((t0, p0), (t0, p1), (t1, p1), (t1, p0)):
                pts.append((x + r * math.cos(t) * math.cos(p), y + r * sy * math.sin(t), z + r * math.cos(t) * math.sin(p)))
            n = np.array([math.cos((t0 + t1) / 2) * math.cos((p0 + p1) / 2), math.sin((t0 + t1) / 2), math.cos((t0 + t1) / 2) * math.sin((p0 + p1) / 2)])
            sc.quad(pts[::-1], col, n)


def disc_v(sc, x, y, z, r, thick, col, n=16, face_col=None):
    """세운 원판 (z쪽을 바라봄): 거울·동전·방패"""
    ang = [2 * math.pi * k / n for k in range(n)]
    front = [(x + r * math.cos(a), y + r * math.sin(a), z + thick / 2) for a in ang]
    back = [(x + r * math.cos(a), y + r * math.sin(a), z - thick / 2) for a in ang]
    sc.quad(front[::-1][::-1], face_col or col, np.array([0, 0, 1.]))
    sc.quad(back[::-1], col, np.array([0, 0, -1.]))
    for k in range(n):
        k2 = (k + 1) % n
        nrm = np.array([math.cos((ang[k] + ang[k2]) / 2), math.sin((ang[k] + ang[k2]) / 2), 0])
        sc.quad([front[k], front[k2], back[k2], back[k]], col, nrm)


def tube(sc, p0, p1, r, col, n=6, caps=True):
    """두 점을 잇는 원통(어느 방향이든): 손잡이·철사·다리·누운 원통"""
    a, b = np.array(p0, float), np.array(p1, float)
    ax = b - a; L = np.linalg.norm(ax)
    if L < 1e-6 or r <= 0:
        return
    ax /= L
    u = np.cross(ax, [0, 1, 0] if abs(ax[1]) < 0.9 else [1, 0, 0]); u /= np.linalg.norm(u)
    v = np.cross(ax, u)
    ang = [2 * math.pi * k / n for k in range(n)]
    ring = [math.cos(t) * u + math.sin(t) * v for t in ang]
    for k in range(n):
        k2 = (k + 1) % n
        nrm = ring[k] + ring[k2]; nrm /= np.linalg.norm(nrm)
        sc.quad([a + r * ring[k], a + r * ring[k2], b + r * ring[k2], b + r * ring[k]], col, nrm)
    if caps and n >= 8:
        sc.quad([b + r * q for q in ring], col, ax)
        sc.quad([a + r * q for q in ring][::-1], col, -ax)


def lathe(sc, x, y0, z, profile, col, n=40, bands=None, smooth=True):
    """돌려 깎은 모양(병·컵·캔·꽃병·전구): profile = [[반지름, 높이], ...] 아래→위. 매끈한 곡선 몸통.
    bands = [{"y0":, "y1":, "color":}] 라벨 띠(몸통에 딱 붙여 살짝 도드라지게)"""
    prof = sorted([(max(0.0, float(r)), float(h)) for r, h in profile], key=lambda p: p[1])
    if len(prof) < 2:
        return 0.0
    if len(prof) >= 3 and smooth:  # 점 사이를 부드러운 곡선으로 채움(어깨·목이 계단처럼 안 보이게)
        P = [prof[0]] + prof + [prof[-1]]
        out = []
        for i in range(1, len(P) - 2):
            p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
            for k in range(4):
                t = k / 4
                t2, t3 = t * t, t * t * t
                r = 0.5 * (2 * p1[0] + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                h = p1[1] + (p2[1] - p1[1]) * t  # 높이는 곧게(곡선이 거꾸로 꺾이지 않게)
                out.append((max(0.0, min(r, max(p1[0], p2[0]) * 1.04)), h))
        out.append(prof[-1])
        prof = out
    bands = bands or []
    cuts = sorted({h for _, h in prof} | {float(b.get("y0", 0)) for b in bands} | {float(b.get("y1", 0)) for b in bands})
    cuts = [h for h in cuts if prof[0][1] <= h <= prof[-1][1]]

    def r_at(h):
        for (r0, h0), (r1, h1) in zip(prof, prof[1:]):
            if h0 <= h <= h1:
                return r0 + (r1 - r0) * ((h - h0) / (h1 - h0) if h1 > h0 else 0)
        return prof[-1][0]
    ang = [2 * math.pi * k / n for k in range(n)]
    for h0, h1 in zip(cuts, cuts[1:]):
        if h1 - h0 < 1e-5:
            continue
        mid = (h0 + h1) / 2
        c = col; grow = 1.0
        for b in bands:
            if float(b.get("y0", 0)) <= mid <= float(b.get("y1", 0)):
                c = b.get("_rgb", col); grow = 1.012
        ra, rb = r_at(h0) * grow, r_at(h1) * grow
        slope = (ra - rb) / max(1e-6, h1 - h0)
        for k in range(n):
            a, b_ = ang[k], ang[(k + 1) % n]
            am = (a + b_) / 2
            nrm = np.array([math.cos(am), slope, math.sin(am)]); nrm /= np.linalg.norm(nrm)
            sc.quad([(x + ra * math.cos(a), y0 + h0, z + ra * math.sin(a)), (x + ra * math.cos(b_), y0 + h0, z + ra * math.sin(b_)),
                     (x + rb * math.cos(b_), y0 + h1, z + rb * math.sin(b_)), (x + rb * math.cos(a), y0 + h1, z + rb * math.sin(a))], c, nrm)
    rt = prof[-1][0]
    if rt > 0.001:
        sc.quad([(x + rt * math.cos(a), y0 + prof[-1][1], z + rt * math.sin(a)) for a in ang], col, np.array([0, 1, 0.]))
    return prof[-1][1]


def wirebox(sc, x, y, z, w, h, d, col, gap=0.18, r=0.025, bottom=True):
    """철망 바구니(뚜껑 없는 상자를 철사로): 장바구니·카트·선반·새장"""
    x0, x1, z0, z1, y1 = x - w / 2, x + w / 2, z - d / 2, z + d / 2, y + h
    def edge(p, q):
        tube(sc, p, q, r, col, n=5, caps=False)
    for k in range(int(w / gap) + 1):  # 앞뒤 세로살
        xx = x0 + min(w, k * gap)
        edge((xx, y, z0), (xx, y1, z0)); edge((xx, y, z1), (xx, y1, z1))
        if bottom:
            edge((xx, y, z0), (xx, y, z1))
    for k in range(int(d / gap) + 1):  # 옆 세로살
        zz = z0 + min(d, k * gap)
        edge((x0, y, zz), (x0, y1, zz)); edge((x1, y, zz), (x1, y1, zz))
    for yy in (y, y + h * 0.5, y1):  # 가로 테두리
        rr = r * (1.8 if yy == y1 else 1.0)
        for p, q in (((x0, yy, z0), (x1, yy, z0)), ((x1, yy, z0), (x1, yy, z1)), ((x1, yy, z1), (x0, yy, z1)), ((x0, yy, z1), (x0, yy, z0))):
            tube(sc, p, q, rr, col, n=5, caps=False)


def wheel(sc, x, y, z, r, th, col, axis="x", hub=(200, 200, 205)):
    """바퀴(누운 원통). pos는 바퀴가 땅에 닿는 점"""
    c0 = np.array([x, y + r, z], float)
    dv = np.array([th / 2, 0, 0]) if axis == "x" else np.array([0, 0, th / 2])
    tube(sc, c0 - dv, c0 + dv, r, col, n=12)
    tube(sc, c0 - dv * 1.15, c0 + dv * 1.15, r * 0.35, hub, n=8)


def bx(sc, x, y, z, w, h, d, col, top_col=None):
    sc.box(x, z, w, d, h, col, y0=y, shadow=False, top_col=top_col)


# ---------- 모형 ----------
def person(sc, x, z, s=1.0, y0=0.0, color="white", hat=None, hold=None, skin=SKIN, **kw):
    robe = c(color)
    prism(sc, x, z, 0.42 * s, 1.25 * s, robe, y0, n=8, r_top=0.28 * s)  # 옷(아래가 넓음)
    prism(sc, x, z, 0.30 * s, 0.10 * s, tuple(int(v * 0.75) for v in robe), y0 + 0.75 * s, n=8)  # 허리띠
    ball(sc, x, y0 + 1.55 * s, z, 0.30 * s, skin)  # 머리
    # 눈
    bx(sc, x - 0.1 * s, y0 + 1.58 * s, z + 0.29 * s, 0.05 * s, 0.07 * s, 0.02 * s, (40, 30, 25))
    bx(sc, x + 0.1 * s, y0 + 1.58 * s, z + 0.29 * s, 0.05 * s, 0.07 * s, 0.02 * s, (40, 30, 25))
    top = y0 + 1.85 * s
    if hat == "crown":
        prism(sc, x, z, 0.26 * s, 0.22 * s, c("gold"), top - 0.08 * s, n=8)
        for k in range(5):
            a = 2 * math.pi * k / 5
            cone(sc, x + 0.22 * s * math.cos(a), z + 0.22 * s * math.sin(a), 0.06 * s, 0.22 * s, c("gold"), top + 0.12 * s, n=4)
        top += 0.35 * s
    elif hat == "gat":  # 조선 갓
        prism(sc, x, z, 0.55 * s, 0.03 * s, c("black"), top - 0.05 * s, n=12)
        prism(sc, x, z, 0.18 * s, 0.3 * s, c("black"), top - 0.05 * s, n=8, r_top=0.16 * s)
        top += 0.3 * s
    elif hat == "helmet":
        ball(sc, x, top - 0.12 * s, z, 0.32 * s, c("gray"), sy=0.8)
        cone(sc, x, z, 0.06 * s, 0.25 * s, c("red"), top + 0.1 * s, n=4)
        top += 0.35 * s
    elif hat == "topknot":  # 상투
        ball(sc, x, top, z, 0.12 * s, c("black"))
        top += 0.15 * s
    elif hat == "hood":
        ball(sc, x, top - 0.25 * s, z, 0.34 * s, c(color), sy=0.9)
    elif hat == "hair":
        ball(sc, x, top - 0.2 * s, z - 0.04 * s, 0.32 * s, c("black"), sy=0.7)
    if hold == "sword":
        bx(sc, x + 0.5 * s, y0 + 0.7 * s, z + 0.2 * s, 0.08 * s, 1.0 * s, 0.03 * s, c("gray"))
        bx(sc, x + 0.5 * s, y0 + 0.65 * s, z + 0.2 * s, 0.25 * s, 0.06 * s, 0.06 * s, c("gold"))
    elif hold == "mirror":
        disc_v(sc, x, y0 + 1.0 * s, z + 0.45 * s, 0.3 * s, 0.05 * s, c("bronze"))
    elif hold == "scroll":
        bx(sc, x, y0 + 0.95 * s, z + 0.42 * s, 0.6 * s, 0.35 * s, 0.03 * s, (244, 228, 196))
    elif hold == "staff":
        bx(sc, x + 0.5 * s, y0, z + 0.1 * s, 0.07 * s, 1.9 * s, 0.07 * s, c("brown"))
    elif hold == "torch":
        bx(sc, x + 0.45 * s, y0 + 0.6 * s, z + 0.15 * s, 0.07 * s, 0.8 * s, 0.07 * s, c("brown"))
        cone(sc, x + 0.45 * s, z + 0.15 * s, 0.13 * s, 0.35 * s, c("orange"), y0 + 1.4 * s, n=5)
    return top - y0


def mirror(sc, x, z, s=1.0, y0=0.0, color="bronze", **kw):
    """청동거울: 받침 위에 세운 원판 + 동심원 무늬"""
    r = 1.1 * s
    bx(sc, x, y0, z, 0.25 * s, 0.5 * s, 0.25 * s, c("brown"))
    cy = y0 + 0.5 * s + r
    disc_v(sc, x, cy, z, r, 0.12 * s, tuple(int(v * 0.8) for v in c(color)), n=20, face_col=c(color))
    for k, rr in enumerate((0.85, 0.62, 0.38)):
        disc_v(sc, x, cy, z + 0.07 * s + 0.005 * k, r * rr, 0.01 * s, c(color) if k % 2 else tuple(int(v * 0.82) for v in c(color)), n=20)
    ball(sc, x, cy, z + 0.12 * s, 0.12 * s, tuple(int(v * 0.7) for v in c(color)))
    return 0.5 * s + 2 * r


def dolmen(sc, x, z, s=1.0, y0=0.0, **kw):
    g = c("gray")
    bx(sc, x - 0.8 * s, y0, z, 0.35 * s, 1.2 * s, 1.0 * s, tuple(int(v * 0.95) for v in g))
    bx(sc, x + 0.8 * s, y0, z, 0.35 * s, 1.2 * s, 1.0 * s, tuple(int(v * 0.9) for v in g))
    bx(sc, x, y0 + 1.2 * s, z, 2.6 * s, 0.35 * s, 1.7 * s, g)
    return 1.55 * s


def boat(sc, x, z, s=1.0, y0=0.0, color="brown", sail=True, **kw):
    col = c(color)
    L, Wd, H = 2.6 * s, 0.7 * s, 0.45 * s
    # 배 몸통: 아래가 좁은 상자
    pts_top = [(x - L / 2, y0 + H, z - Wd / 2), (x + L / 2, y0 + H, z - Wd / 2), (x + L / 2, y0 + H, z + Wd / 2), (x - L / 2, y0 + H, z + Wd / 2)]
    pts_bot = [(x - L / 2 + 0.4 * s, y0, z - Wd / 4), (x + L / 2 - 0.4 * s, y0, z - Wd / 4), (x + L / 2 - 0.4 * s, y0, z + Wd / 4), (x - L / 2 + 0.4 * s, y0, z + Wd / 4)]
    sc.quad([pts_bot[3], pts_bot[2], pts_top[2], pts_top[3]], col)
    sc.quad([pts_bot[1], pts_bot[0], pts_top[0], pts_top[1]], col)
    sc.quad([pts_bot[2], pts_bot[1], pts_top[1], pts_top[2]], tuple(int(v * 0.85) for v in col))
    sc.quad([pts_bot[0], pts_bot[3], pts_top[3], pts_top[0]], tuple(int(v * 0.85) for v in col))
    sc.quad(pts_top[::-1][::-1], tuple(int(v * 0.7) for v in col), np.array([0, 1, 0.]))
    top = H
    if sail:
        bx(sc, x, y0 + H, z, 0.08 * s, 1.8 * s, 0.08 * s, c("brown"))
        p = [(x + 0.05 * s, y0 + H + 1.7 * s, z), (x + 1.0 * s, y0 + H + 0.4 * s, z), (x + 0.05 * s, y0 + H + 0.4 * s, z)]
        sc.quad(p, (244, 236, 214), np.array([0, 0, 1.]))
        sc.quad(p[::-1], (230, 220, 196), np.array([0, 0, -1.]))
        top = H + 1.8 * s
    return top


def hut(sc, x, z, s=1.0, y0=0.0, **kw):
    """초가·움집: 둥근 벽 + 원뿔 지붕"""
    prism(sc, x, z, 0.8 * s, 0.7 * s, (196, 164, 120), y0, n=10)
    cone(sc, x, z, 1.05 * s, 1.0 * s, (206, 176, 98), y0 + 0.7 * s, n=10)
    bx(sc, x, y0, z + 0.78 * s, 0.4 * s, 0.5 * s, 0.05 * s, (90, 64, 40))
    return 1.7 * s


def house(sc, x, z, s=1.0, y0=0.0, color="white", roof="black", **kw):
    """기와집·궁궐: 상자 벽 + 박공 지붕"""
    w, d, h = 2.0 * s, 1.3 * s, 0.9 * s
    bx(sc, x, y0, z, w, h, d, c(color))
    for k in range(3):
        bx(sc, x - 0.6 * s + 0.6 * s * k, y0, z + d / 2 + 0.01, 0.12 * s, h, 0.03 * s, c("red"))
    rc = c(roof)
    yb, yt = y0 + h, y0 + h + 0.7 * s
    ov = 0.25 * s
    L, R = x - w / 2 - ov, x + w / 2 + ov
    F, Bk = z + d / 2 + ov, z - d / 2 - ov
    sc.quad([(L, yb, F), (R, yb, F), (R, yt, z), (L, yt, z)], rc)
    sc.quad([(R, yb, Bk), (L, yb, Bk), (L, yt, z), (R, yt, z)], tuple(int(v * 0.9) for v in rc))
    sc.quad([(L, yb, Bk), (L, yb, F), (L, yt, z)], tuple(int(v * 0.8) for v in rc))
    sc.quad([(R, yb, F), (R, yb, Bk), (R, yt, z)], tuple(int(v * 0.8) for v in rc))
    return h + 0.7 * s


def wall(sc, x, z, s=1.0, y0=0.0, length=4.0, color="gray", **kw):
    """성벽: 긴 벽 + 톱니(여장)"""
    col = c(color)
    L = length * s
    bx(sc, x, y0, z, L, 1.0 * s, 0.6 * s, col)
    n = int(L / (0.5 * s))
    for k in range(n):
        if k % 2 == 0:
            bx(sc, x - L / 2 + 0.25 * s + k * 0.5 * s, y0 + 1.0 * s, z + 0.15 * s, 0.4 * s, 0.3 * s, 0.3 * s, tuple(int(v * 0.95) for v in col))
    return 1.3 * s


def pagoda(sc, x, z, s=1.0, y0=0.0, floors=5, color="gray", **kw):
    """석탑: 층마다 작아지는 몸돌 + 지붕돌"""
    col = c(color)
    y = y0
    bx(sc, x, y, z, 1.6 * s, 0.3 * s, 1.6 * s, col); y += 0.3 * s
    for k in range(int(floors)):
        f = 1 - k * 0.12
        bx(sc, x, y, z, 0.8 * s * f, 0.35 * s, 0.8 * s * f, col); y += 0.35 * s
        bx(sc, x, y, z, 1.3 * s * f, 0.12 * s, 1.3 * s * f, tuple(int(v * 0.88) for v in col)); y += 0.12 * s
    cone(sc, x, z, 0.12 * s, 0.5 * s, col, y, n=6)
    return y - y0 + 0.5 * s


def pot(sc, x, z, s=1.0, y0=0.0, color="brown", pointed=False, **kw):
    """토기·항아리. pointed=True면 빗살무늬토기처럼 바닥이 뾰족"""
    col = c(color)
    if pointed:
        # 거꾸로 선 원뿔: 위가 넓음
        n = 10
        ang = [2 * math.pi * k / n for k in range(n)]
        tip = (x, y0, z)
        r, h = 0.6 * s, 1.5 * s
        for k in range(n):
            a, b = ang[k], ang[(k + 1) % n]
            sc.quad([tip, (x + r * math.cos(a), y0 + h, z + r * math.sin(a)), (x + r * math.cos(b), y0 + h, z + r * math.sin(b))], col)
            if k % 2 == 0:  # 빗살무늬
                for j in range(3):
                    yy = y0 + h * (0.45 + 0.18 * j); rr = r * (0.45 + 0.18 * j)
                    sc.quad([(x + rr * math.cos(a), yy, z + rr * math.sin(a)), (x + rr * 1.01 * math.cos(b), yy - 0.08 * s, z + rr * 1.01 * math.sin(b)),
                             (x + rr * 1.01 * math.cos(b), yy - 0.04 * s, z + rr * 1.01 * math.sin(b))], tuple(int(v * 0.7) for v in col))
        return h
    prism(sc, x, z, 0.35 * s, 0.25 * s, col, y0, n=10, r_top=0.55 * s)
    prism(sc, x, z, 0.55 * s, 0.6 * s, col, y0 + 0.25 * s, n=10, r_top=0.35 * s)
    prism(sc, x, z, 0.3 * s, 0.2 * s, tuple(int(v * 0.85) for v in col), y0 + 0.85 * s, n=10, r_top=0.36 * s)
    return 1.05 * s


def sword(sc, x, z, s=1.0, y0=0.0, color="gray", **kw):
    bx(sc, x, y0, z, 0.25 * s, 0.1 * s, 0.25 * s, c("brown"))
    bx(sc, x, y0 + 0.1 * s, z, 0.1 * s, 0.5 * s, 0.1 * s, c("brown"))
    bx(sc, x, y0 + 0.6 * s, z, 0.5 * s, 0.1 * s, 0.14 * s, c("gold"))
    bx(sc, x, y0 + 0.7 * s, z, 0.16 * s, 2.0 * s, 0.05 * s, c(color))
    cone(sc, x, z, 0.1 * s, 0.25 * s, c(color), y0 + 2.7 * s, n=4)
    return 2.95 * s


def scroll(sc, x, z, s=1.0, y0=0.0, **kw):
    bx(sc, x, y0 + 0.15 * s, z, 1.8 * s, 1.3 * s, 0.05 * s, (244, 228, 196))
    for yy in (0.0, 1.45):
        bx(sc, x, y0 + yy * s, z, 2.1 * s, 0.15 * s, 0.15 * s, c("brown"))
    for k in range(4):
        bx(sc, x - 0.4 * s + k * 0.25 * s, y0 + 0.35 * s, z + 0.04 * s, 0.06 * s, 0.9 * s, 0.01 * s, (120, 100, 80))
    return 1.6 * s


def mountain(sc, x, z, s=1.0, y0=0.0, snow=True, **kw):
    cone(sc, x, z, 1.6 * s, 2.4 * s, (128, 150, 104), y0, n=7)
    cone(sc, x + 1.1 * s, z - 0.6 * s, 1.0 * s, 1.5 * s, (110, 136, 92), y0, n=6)
    if snow:
        cone(sc, x, z, 0.55 * s, 0.82 * s, (246, 246, 244), y0 + 1.6 * s, n=7)
    return 2.4 * s


def tree(sc, x, z, s=1.0, y0=0.0, kind="pine", **kw):
    prism(sc, x, z, 0.12 * s, 0.6 * s, c("brown"), y0, n=6)
    if kind == "round":
        ball(sc, x, y0 + 1.2 * s, z, 0.6 * s, (102, 150, 84))
        return 1.8 * s
    cone(sc, x, z, 0.6 * s, 0.9 * s, (74, 124, 76), y0 + 0.5 * s, n=7)
    cone(sc, x, z, 0.45 * s, 0.8 * s, (84, 136, 84), y0 + 1.0 * s, n=7)
    return 1.8 * s


def crown(sc, x, z, s=1.0, y0=0.0, **kw):
    """신라 금관 느낌: 금 띠 + 세움 장식"""
    g = c("gold")
    bx(sc, x, y0, z, 0.25 * s, 0.6 * s, 0.25 * s, c("brown"))
    prism(sc, x, z, 0.6 * s, 0.25 * s, g, y0 + 0.6 * s, n=12)
    for k in range(5):
        a = math.pi * (0.15 + 0.7 * k / 4)
        xx, zz = x + 0.6 * s * math.cos(a), z + 0.6 * s * math.sin(a)
        bx(sc, xx, y0 + 0.85 * s, zz, 0.08 * s, 0.7 * s, 0.04 * s, g)
        for j in range(3):
            bx(sc, xx, y0 + 1.0 * s + j * 0.2 * s, zz, 0.25 * s, 0.05 * s, 0.04 * s, g)
    return 1.6 * s


def animal(sc, x, z, s=1.0, y0=0.0, kind="bear", **kw):
    col = {"bear": (120, 84, 56), "tiger": (226, 140, 50), "horse": (150, 110, 70), "dog": (200, 170, 120)}.get(kind, (150, 120, 90))
    bx(sc, x, y0 + 0.5 * s, z, 1.6 * s, 0.8 * s, 0.8 * s, col)
    for dx in (-0.55, 0.55):
        for dz in (-0.25, 0.25):
            bx(sc, x + dx * s, y0, z + dz * s, 0.22 * s, 0.5 * s, 0.22 * s, tuple(int(v * 0.85) for v in col))
    bx(sc, x + 0.95 * s, y0 + 0.9 * s, z, 0.6 * s, 0.55 * s, 0.6 * s, col)
    bx(sc, x + 1.27 * s, y0 + 0.95 * s, z, 0.1 * s, 0.25 * s, 0.35 * s, tuple(int(v * 0.7) for v in col))
    for dz in (-0.18, 0.18):
        bx(sc, x + 1.0 * s, y0 + 1.45 * s, z + dz * s, 0.15 * s, 0.15 * s, 0.12 * s, tuple(int(v * 0.8) for v in col))
        bx(sc, x + 1.26 * s, y0 + 1.25 * s, z + dz * s, 0.03 * s, 0.08 * s, 0.08 * s, (30, 25, 20))
    if kind == "tiger":
        for k in range(4):
            bx(sc, x - 0.5 * s + k * 0.35 * s, y0 + 1.29 * s, z, 0.1 * s, 0.02 * s, 0.82 * s, (40, 30, 25))
    if kind == "horse":
        bx(sc, x + 0.95 * s, y0 + 1.4 * s, z, 0.15 * s, 0.4 * s, 0.1 * s, (60, 40, 30))
    return 1.6 * s


def whale(sc, x, z, s=1.0, y0=0.0, **kw):
    col = (90, 110, 140)
    ball(sc, x, y0 + 0.6 * s, z, 1.0 * s, col, sy=0.55)
    ball(sc, x + 0.8 * s, y0 + 0.62 * s, z, 0.7 * s, col, sy=0.6)
    bx(sc, x - 1.2 * s, y0 + 0.6 * s, z, 0.8 * s, 0.15 * s, 0.25 * s, col)
    bx(sc, x - 1.6 * s, y0 + 0.6 * s, z, 0.2 * s, 0.6 * s, 0.9 * s, col)
    return 1.3 * s


def fire(sc, x, z, s=1.0, y0=0.0, t=0.0, **kw):
    for k in range(3):
        bx(sc, x - 0.3 * s + k * 0.3 * s, y0, z + (k - 1) * 0.1 * s, 0.7 * s, 0.12 * s, 0.12 * s, c("brown"))
    f = 1 + 0.12 * math.sin(t * 13)
    cone(sc, x, z, 0.45 * s, 1.0 * s * f, (240, 120, 40), y0 + 0.1 * s, n=6)
    cone(sc, x, z, 0.25 * s, 0.7 * s * f, (252, 210, 80), y0 + 0.1 * s, n=6)
    return 1.1 * s


def mold(sc, x, z, s=1.0, y0=0.0, **kw):
    """거푸집: 납작한 돌판 + 둥근 홈"""
    bx(sc, x, y0, z, 2.0 * s, 0.4 * s, 1.6 * s, (160, 156, 146))
    prism(sc, x, z, 0.55 * s, 0.02 * s, (110, 106, 98), y0 + 0.4 * s, n=16)
    return 0.45 * s


def stones(sc, x, z, s=1.0, y0=0.0, **kw):
    for k, (dx, dz, w) in enumerate(((0, 0, 0.6), (0.5, 0.3, 0.4), (-0.45, 0.25, 0.45))):
        bx(sc, x + dx * s, y0, z + dz * s, w * s, w * 0.7 * s, w * s, (150 - k * 8, 146 - k * 8, 138 - k * 8))
    return 0.45 * s


def coins(sc, x, z, s=1.0, y0=0.0, **kw):
    for k in range(5):
        prism(sc, x + 0.02 * k * s, z, 0.4 * s, 0.1 * s, c("gold"), y0 + k * 0.1 * s, n=12)
    return 0.5 * s


def cloud(sc, x, z, s=1.0, y0=1.5, **kw):
    for dx, dy, r in ((0, 0, 0.6), (0.6, -0.1, 0.45), (-0.6, -0.1, 0.45), (0.25, 0.3, 0.45)):
        ball(sc, x + dx * s, y0 + dy * s + 1.0 * s, z, r * s, (250, 250, 248))
    return 1.0 * s + 1.5


def rice(sc, x, z, s=1.0, y0=0.0, **kw):
    for k in range(6):
        xx = x + (k % 3 - 1) * 0.5 * s; zz = z + (k // 3 - 0.5) * 0.6 * s
        prism(sc, xx, zz, 0.06 * s, 0.9 * s, (120, 150, 80), y0, n=4)
        ball(sc, xx, y0 + 1.0 * s, zz, 0.12 * s, (230, 196, 90), sy=1.6)
    return 1.2 * s


def gate(sc, x, z, s=1.0, y0=0.0, **kw):
    """성문·궁궐 문"""
    bx(sc, x - 1.0 * s, y0, z, 0.6 * s, 1.6 * s, 0.8 * s, c("gray"))
    bx(sc, x + 1.0 * s, y0, z, 0.6 * s, 1.6 * s, 0.8 * s, c("gray"))
    bx(sc, x, y0 + 1.1 * s, z, 1.4 * s, 0.5 * s, 0.8 * s, c("gray"))
    bx(sc, x, y0, z + 0.2 * s, 1.4 * s, 1.1 * s, 0.05 * s, c("red"))
    return 1.6 * s + house(sc, x, z, s * 0.9, y0 + 1.6 * s, color="red", roof="black") * 0


PROPS = {"person": person, "mirror": mirror, "dolmen": dolmen, "boat": boat, "hut": hut, "house": house, "palace": house,
         "wall": wall, "pagoda": pagoda, "pot": pot, "sword": sword, "scroll": scroll, "mountain": mountain,
         "tree": tree, "crown": crown, "animal": animal, "bear": animal, "tiger": animal, "horse": animal, "whale": whale,
         "fire": fire, "mold": mold, "stones": stones, "coins": coins, "cloud": cloud, "rice": rice, "gate": gate}

CATALOG = """person(color: white/red/blue/green/yellow/brown/black/purple/hemp/navy, hat: crown/gat/helmet/topknot/hood/hair/null, hold: sword/mirror/scroll/staff/torch/null) ·
mirror(청동거울) · dolmen(고인돌) · boat(배, sail: true/false) · hut(움집·초가) · house(기와집·궁궐, color, roof) · wall(성벽) · gate(성문) ·
pagoda(석탑, floors: 3~9) · pot(토기, pointed: true면 빗살무늬토기) · sword(칼) · scroll(두루마리·책) · mountain(산) · tree(kind: pine/round) ·
crown(금관) · animal(kind: bear/tiger/horse/dog) · whale(고래) · fire(불) · mold(거푸집) · stones(돌무더기) · coins(엽전) · cloud(구름) · rice(벼)"""


def spec_of(v):
    """대본의 object 값(문자열 또는 dict) → {"prop": 이름, ...옵션}"""
    if isinstance(v, dict):
        return v
    s = str(v or "").lower()
    keys = [("mirror", "mirror"), ("dolmen", "dolmen"), ("goindol", "dolmen"), ("boat", "boat"), ("ship", "boat"), ("canoe", "boat"),
            ("hut", "hut"), ("pit house", "hut"), ("palace", "house"), ("house", "house"), ("wall", "wall"), ("fortress", "wall"),
            ("gate", "gate"), ("pagoda", "pagoda"), ("pot", "pot"), ("pottery", "pot"), ("sword", "sword"), ("dagger", "sword"),
            ("scroll", "scroll"), ("book", "scroll"), ("mountain", "mountain"), ("tree", "tree"), ("crown", "crown"),
            ("bear", "bear"), ("tiger", "tiger"), ("horse", "horse"), ("whale", "whale"), ("fire", "fire"), ("molten", "fire"),
            ("mold", "mold"), ("stone", "stones"), ("coin", "coins"), ("cloud", "cloud"), ("rice", "rice")]
    for k, p in keys:
        if k in s:
            sp = {"prop": p}
            if p in ("bear", "tiger", "horse"):
                sp = {"prop": "animal", "kind": p}
            if p == "pot" and ("comb" in s or "pointed" in s):
                sp["pointed"] = True
            return sp
    sp = {"prop": "person"}
    for col in COL:
        if col in s:
            sp["color"] = col; break
    if "king" in s or "crown" in s:
        sp["hat"] = "crown"
    elif "soldier" in s or "general" in s or "armor" in s:
        sp["hat"] = "helmet"; sp["hold"] = "sword"
    elif "scholar" in s or "joseon" in s:
        sp["hat"] = "gat"
    return sp


def _tone(c):
    """너무 쨍한 색(형광 초록·원색 파랑)을 살짝 차분하게: 장난감 같은 깔끔한 색감"""
    import colorsys
    r, g, b = [v / 255 for v in c[:3]]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s > 0.55:
        s = 0.55 + (s - 0.55) * 0.45
    l = min(0.88, max(0.14, l))
    return tuple(int(v * 255) for v in colorsys.hls_to_rgb(h, l, s))


def hexcol(v, default=(200, 200, 200)):
    if isinstance(v, (list, tuple)) and len(v) >= 3:
        return _tone(tuple(int(a) for a in v[:3]))
    s = str(v or "")
    if s.startswith("#") and len(s) == 7:
        return _tone(tuple(int(s[i:i + 2], 16) for i in (1, 3, 5)))
    return COL.get(s.lower(), default)


def assemble(sc, parts, x, z, s=1.0, y0=0.0, explode=0.0, **kw):
    """대본 AI가 도형으로 조립한 물건. parts: [{"shape": box/cyl/cone/ball/disc, "pos": [x,y,z], "size": [...], "color": "#hex"}]
    pos는 물건 바닥 가운데 기준(단위: 대략 1 = 손바닥). explode(0~1)면 부품이 바깥으로 벌어짐(분해도)."""
    top = 0.0
    for k, pt in enumerate(parts[:40]):
        try:
            px, py, pz = [float(v) for v in (pt.get("pos") or [0, 0, 0])[:3]]
            sz = [abs(float(v)) for v in (pt.get("size") or [0.5, 0.5, 0.5])]
            col = hexcol(pt.get("color"))
            shp = str(pt.get("shape", "box")).lower()
            if explode:
                # 가운데에서 바깥으로 벌어짐(위아래로 늘어나고 옆으로 살짝)
                py = py * (1 + 0.35 * explode) + 0.15 * explode
                px = px * (1 + 1.2 * explode) + (0.35 if k % 2 else -0.35) * explode * (1 if abs(px) < 0.05 else 0)
            X, Y, Z = x + px * s, y0 + py * s, z + pz * s
            sc.bias = 0.0
            if shp in ("cyl", "cylinder"):  # 몸통에 두른 띠(라벨·테두리): 같은 굵기면 줄무늬처럼 깨지므로 살짝 키우고 앞에 그림
                for o in parts[:40]:
                    if o is pt or str(o.get("shape", "")).lower() not in ("cyl", "cylinder"):
                        continue
                    try:
                        op = [float(v) for v in (o.get("pos") or [0, 0, 0])[:3]]
                        osz = [abs(float(v)) for v in (o.get("size") or [0.3, 0.5])]
                        if abs(op[0] - float(pt["pos"][0])) < 0.02 and abs(op[2] - float(pt["pos"][2])) < 0.02 \
                                and op[1] <= float(pt["pos"][1]) and float(pt["pos"][1]) + sz[1] <= op[1] + osz[1] + 1e-6 \
                                and sz[0] >= osz[0] * 0.95 and pt is not o and (sz[1] < osz[1]):
                            sz = [max(sz[0], osz[0] * 1.035)] + sz[1:]
                            sc.bias = 0.08 * s
                    except Exception:
                        pass
            if shp in ("rod", "tube", "wire", "handle"):
                ox, oy, oz = [float(v) for v in (pt.get("pos") or [0, 0, 0])[:3]]
                tx, ty, tz = [float(v) for v in (pt.get("to") or [ox, oy + 1, oz])[:3]]
                dx, dy, dz = px - ox, py - oy, pz - oz  # 분해도에서 같이 움직임
                r = sz[0] if sz else 0.04
                tube(sc, (X, Y, Z), (x + (tx + dx) * s, y0 + (ty + dy) * s, z + (tz + dz) * s), r * s, col,
                     n=int(pt.get("sides", 16 if r > 0.12 else (10 if r > 0.06 else 6))))
                top = max(top, py, ty + dy)
                continue
            if shp in ("wirebox", "mesh", "basket"):
                w, h, d = (sz + [1, 1, 1])[:3]
                wirebox(sc, X, Y, Z, w * s, h * s, d * s, col, gap=float(pt.get("gap", 0.2)) * s,
                        r=float(pt.get("r", 0.025)) * s, bottom=pt.get("bottom", True))
                top = max(top, py + h)
                continue
            if shp in ("lathe", "revolve", "bottle"):
                prof = pt.get("profile") or [[0.4, 0], [0.4, 1]]
                bands = [dict(b, _rgb=hexcol(b.get("color"))) for b in (pt.get("bands") or []) if isinstance(b, dict)]
                prof_s = [[float(r) * s, float(h) * s] for r, h in prof]
                bands_s = [dict(b, y0=float(b.get("y0", 0)) * s, y1=float(b.get("y1", 0)) * s) for b in bands]
                hh = lathe(sc, X, Y, Z, prof_s, col, n=int(pt.get("sides", 44)), bands=bands_s)
                top = max(top, py + max(float(h) for _, h in prof))
                continue
            if shp == "wheel":
                r, th = (sz + [0.3, 0.12])[:2]
                wheel(sc, X, Y, Z, r * s, th * s, col, axis=str(pt.get("axis", "x")))
                top = max(top, py + 2 * r)
                continue
            if shp == "box":
                w, h, d = (sz + [0.5, 0.5, 0.5])[:3]
                bx(sc, X, Y, Z, w * s, h * s, d * s, col)
                top = max(top, py + h)
            elif shp in ("cyl", "cylinder"):
                r, h = (sz + [0.3, 0.5])[:2]
                rt = float(pt.get("r_top", r))
                prism(sc, X, Z, r * s, h * s, col, Y, n=int(pt.get("sides", 32)), r_top=rt * s)
                top = max(top, py + h)
            elif shp == "cone":
                r, h = (sz + [0.3, 0.5])[:2]
                cone(sc, X, Z, r * s, h * s, col, Y, n=int(pt.get("sides", 28)))
                top = max(top, py + h)
            elif shp in ("ball", "sphere"):
                r = sz[0] if sz else 0.3
                ball(sc, X, Y + r * float(pt.get("squash", 1.0)) * s, Z, r * s, col, lat=10, lon=20, sy=float(pt.get("squash", 1.0)))
                top = max(top, py + 2 * r)
            elif shp == "disc":
                r = sz[0] if sz else 0.4
                th = sz[1] if len(sz) > 1 else 0.05
                disc_v(sc, X, Y + r * s, Z, r * s, th * s, col, n=int(pt.get("sides", 28)))
                top = max(top, py + 2 * r)
        except Exception:
            continue
    sc.bias = 0.0
    return top * s


def draw(sc, spec, x, z, s=1.0, y0=0.0, t=0.0, explode=0.0):
    """spec을 장면에 그리고 높이 돌려줌"""
    sp = spec_of(spec)
    if sp.get("parts"):
        return assemble(sc, sp["parts"], x, z, s * float(sp.get("scale", 1.0)), y0, explode)
    fn = PROPS.get(sp.get("prop"), person)
    opts = {k: v for k, v in sp.items() if k != "prop"}
    if sp.get("prop") in ("bear", "tiger", "horse") and "kind" not in opts:
        opts["kind"] = sp["prop"]
    try:
        return fn(sc, x, z, s=s, y0=y0, t=t, **opts)
    except TypeError:
        return fn(sc, x, z, s=s, y0=y0)


class _Dummy:
    def __init__(self):
        self.n = 0

    def quad(self, *a, **k):
        pass

    def box(self, *a, **k):
        pass


class _Rec:
    """그리지 않고 점만 모아 크기를 잼"""
    def __init__(self):
        self.pts = []

    def quad(self, pts, *a, **k):
        self.pts += [tuple(map(float, p)) for p in pts]

    def box(self, x, z, w, d, h, col, y0=0.0, **k):
        self.pts += [(x - w / 2, y0, z - d / 2), (x + w / 2, y0 + h, z + d / 2)]

    def sprite(self, *a, **k):
        pass

    def pole_flag(self, *a, **k):
        pass


_BB = {}


def bbox(spec):
    """모형의 실제 크기 (가로x, 높이y, 깊이z) — 배율 1"""
    import json as _j
    key = _j.dumps(spec, sort_keys=True, default=str)
    if key not in _BB:
        r = _Rec()
        try:
            draw(r, spec, 0, 0, 1.0)
        except Exception:
            pass
        if r.pts:
            a = np.array(r.pts)
            _BB[key] = tuple(float(v) for v in (a.max(0) - a.min(0)))
        else:
            _BB[key] = (1.5, 1.5, 1.5)
    return _BB[key]


def height_of(spec):
    """모형의 기본 높이(배율 1)"""
    try:
        return draw(_Dummy(), spec, 0, 0, 1.0) or 1.0
    except Exception:
        return 1.0


def width_of(spec):
    """조립 모형의 대략 가로 폭(배율 1)"""
    sp = spec_of(spec)
    parts = sp.get("parts") if isinstance(sp, dict) else None
    if not parts:
        return 1.5
    w = 0.0
    for pt in parts:
        try:
            px, _, pz = [abs(float(v)) for v in (pt.get("pos") or [0, 0, 0])[:3]]
            sz = [abs(float(v)) for v in (pt.get("size") or [0.5])]
            shp = pt.get("shape", "box")
            if shp in ("rod", "tube", "wire", "handle"):
                tx, _, tz = [abs(float(v)) for v in (pt.get("to") or [0, 0, 0])[:3]]
                w = max(w, px, pz, tx, tz); continue
            if shp in ("lathe", "revolve", "bottle"):
                w = max(w, max(px, pz) + max(float(r) for r, _ in (pt.get("profile") or [[0.4, 0]]))); continue
            r = sz[0] / 2 if shp in ("box", "wirebox", "mesh", "basket") else max(sz[0], float(pt.get("r_top", 0) or 0))
            w = max(w, max(px, pz) + r)
        except Exception:
            continue
    return 2 * w * float(sp.get("scale", 1.0))


def part_boxes(parts):
    """부품마다 실제 차지하는 상자 [(이름, (x0,y0,z0), (x1,y1,z1))]"""
    out = []
    for k, pt in enumerate(parts[:40]):
        r = _Rec()
        try:
            assemble(r, [pt], 0, 0, 1.0)
        except Exception:
            continue
        if r.pts:
            a = np.array(r.pts)
            nm = pt.get("label") or f"{k}번 {pt.get('shape', 'box')}"
            out.append((k, nm, a.min(0), a.max(0)))
    return out


def float_issues(parts, tol=0.04):
    """공중에 뜬 부품 찾기: 땅(y=0)에 닿은 부품에서 시작해 서로 닿은 부품을 따라가고, 못 닿은 건 떠 있는 것"""
    bs = part_boxes(parts)
    if not bs:
        return []
    ymin = min(b[2][1] for b in bs)
    issues = []
    if ymin > tol:
        issues.append(f"모형 전체가 땅에서 {ymin:.2f} 떠 있음(가장 낮은 부품의 바닥이 y=0이어야 함)")
    touch = lambda a, b: all(a[2][i] <= b[3][i] + tol and b[2][i] <= a[3][i] + tol for i in range(3))
    seen = {i for i, b in enumerate(bs) if b[2][1] <= ymin + tol}
    stack = list(seen)
    while stack:
        i = stack.pop()
        for j, b in enumerate(bs):
            if j not in seen and touch(bs[i], b):
                seen.add(j); stack.append(j)
    for j, b in enumerate(bs):
        if j not in seen:
            gap = min((max([0.0] + [max(o[2][i] - b[3][i], b[2][i] - o[3][i]) for i in range(3)]) for o in (bs[k] for k in seen)), default=0)
            issues.append(f"{b[1]}(parts[{b[0]}])이 다른 부품과 안 닿고 떠 있음(약 {gap:.2f} 떨어짐)")
    return issues


def snap_parts(parts, tol=0.04, rounds=6):
    """떠 있는 부품을 코드로 바로 붙임(AI를 다시 부르지 않아 공짜).
    1) 전체를 땅(y=0)에 내림 2) 안 닿은 부품은 가장 가까운 닿은 부품 쪽으로 틈만큼 옮김"""
    import copy
    parts = copy.deepcopy(parts)

    def shift(pt, d):
        pt["pos"] = [float(v) + float(dd) for v, dd in zip((pt.get("pos") or [0, 0, 0])[:3], d)]
        if pt.get("to") is not None:
            pt["to"] = [float(v) + float(dd) for v, dd in zip(pt["to"][:3], d)]
    bs = part_boxes(parts)
    if not bs:
        return parts
    ymin = min(b[2][1] for b in bs)
    if abs(ymin) > tol:
        for pt in parts[:40]:
            shift(pt, (0, -ymin, 0))
    for _ in range(rounds):
        bs = part_boxes(parts)
        touch = lambda a, b: all(a[2][i] <= b[3][i] + tol and b[2][i] <= a[3][i] + tol for i in range(3))
        seen = {i for i, b in enumerate(bs) if b[2][1] <= tol}
        stack = list(seen)
        while stack:
            i = stack.pop()
            for j, b in enumerate(bs):
                if j not in seen and touch(bs[i], b):
                    seen.add(j); stack.append(j)
        loose = [j for j in range(len(bs)) if j not in seen]
        if not loose:
            break
        for j in loose:
            b = bs[j]
            best = None
            for k in seen:
                o = bs[k]
                d = [0.0, 0.0, 0.0]
                for i in range(3):  # 축마다 틈(겹치면 0)
                    if b[2][i] > o[3][i]:
                        d[i] = o[3][i] - b[2][i]
                    elif b[3][i] < o[2][i]:
                        d[i] = o[2][i] - b[3][i]
                dist = sum(v * v for v in d)
                if best is None or dist < best[0]:
                    best = (dist, d)
            if best:
                shift(parts[b[0]], best[1])
    return parts
