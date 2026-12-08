"""사물 효과음 (직접 합성, 저작권 걱정 0). 장면 움직임에 맞춰 자동으로 깔림.
대본에서 장면마다 "sfx": "fizz" 처럼 물건 소리를 골라도 됨."""
import numpy as np

SR = 44100
RNG = np.random.default_rng(3)


def _t(d):
    return np.arange(int(d * SR)) / SR


def _env(n, a=0.003, k=10.0):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t * k)


def _bp(x, lo, hi):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    X[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(X, n=len(x))


def thud(amp=0.35):
    t = _t(0.35)
    s = np.sin(2 * np.pi * (60 + 80 * np.exp(-t * 25)) * t) * np.exp(-t * 12)
    s += 0.25 * _bp(RNG.normal(0, 1, len(t)), 100, 900) * np.exp(-t * 40)
    return amp * s


def pop(amp=0.45):
    t = _t(0.12)
    s = np.sin(2 * np.pi * (900 - 500 * t / 0.12) * t) * np.exp(-t * 45)
    return amp * (s + 0.3 * _bp(RNG.normal(0, 1, len(t)), 800, 5000) * np.exp(-t * 80))


def click(amp=0.3):
    t = _t(0.03)
    return amp * _bp(RNG.normal(0, 1, len(t)), 2000, 9000) * np.exp(-t * 200)


def clack(amp=0.4, f=820):
    t = _t(0.15)
    return amp * (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * 2.7 * f * t)) * _env(len(t), 0.001, 35)


def clink(amp=0.3):
    t = _t(0.9)
    s = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((2100, 1, 5), (3350, 0.6, 7), (4720, 0.4, 9)))
    return amp * s * np.minimum(1, t / 0.002)


def fizz(dur=0.9, amp=0.25):
    n = int(dur * SR)
    x = _bp(RNG.normal(0, 1, n), 3000, 12000) * 0.25
    for _ in range(int(dur * 120)):
        i = RNG.integers(0, n - 200)
        x[i:i + 200] += RNG.uniform(0.3, 1) * np.exp(-np.arange(200) / 25) * RNG.choice([-1, 1])
    fade = np.linspace(1, 0, n) ** 0.7 * np.minimum(1, np.arange(n) / (0.05 * SR))
    return amp * x * fade


def crinkle(dur=0.7, amp=0.3):
    n = int(dur * SR); x = np.zeros(n)
    for _ in range(int(dur * 90)):
        i = RNG.integers(0, n - 300)
        x[i:i + 300] += _bp(RNG.normal(0, 1, 300), 1500, 9000) * np.exp(-np.arange(300) / 60)
    return amp * x * np.linspace(1, 0.3, n)


def boil(dur=1.6, amp=0.3):
    n = int(dur * SR); x = np.zeros(n)
    for _ in range(int(dur * 18)):
        i = RNG.integers(0, n - 4000); L = RNG.integers(1500, 4000); t = np.arange(L) / SR
        f0 = RNG.uniform(250, 700)
        x[i:i + L] += np.sin(2 * np.pi * (f0 + 900 * t) * t) * np.exp(-t * 40)
    return amp * x * np.minimum(1, np.arange(n) / (0.1 * SR)) * np.linspace(1, 0.4, n)


def drip(amp=0.35):
    t = _t(0.18)
    return amp * np.sin(2 * np.pi * (500 + 2500 * t) * t) * np.exp(-t * 28)


def zap(amp=0.3):
    t = _t(0.35)
    saw = 2 * ((t * (180 - 120 * t / 0.35)) % 1) - 1
    return amp * (saw * 0.6 + _bp(RNG.normal(0, 1, len(t)), 2000, 8000) * 0.4) * np.exp(-t * 9)


def coins(amp=0.3):
    out = np.zeros(int(0.8 * SR))
    for k in range(6):
        c = clink(0.6) [: int(0.5 * SR)] * RNG.uniform(0.4, 1)
        i = int(RNG.uniform(0, 0.3) * SR)
        out[i:i + len(c)] += c[: len(out) - i]
    return amp * out


def ding(amp=0.35):
    t = _t(1.2)
    return amp * (np.sin(2 * np.pi * 1320 * t) + 0.5 * np.sin(2 * np.pi * 1980 * t)) * np.exp(-t * 3.5) * np.minimum(1, t / 0.003)


def splash(amp=0.4):
    t = _t(0.7)
    return amp * _bp(RNG.normal(0, 1, len(t)), 200, 4000) * np.exp(-t * 7) * np.minimum(1, t / 0.01)


def motor(dur=1.2, amp=0.2):
    t = _t(dur)
    saw = 2 * ((t * 70) % 1) - 1
    return amp * _bp(saw + 0.3 * RNG.normal(0, 1, len(t)), 60, 800) * np.minimum(1, t / 0.15) * np.minimum(1, (dur - t) / 0.2)


def whoosh(dur=0.5, amp=0.3):
    n = int(dur * SR)
    x = _bp(RNG.normal(0, 1, n), 400, 5000)
    return amp * x * np.sin(np.pi * np.arange(n) / n) ** 2


def ticks(dur=1.5, amp=0.22):
    """숫자 올라갈 때 '타다닥' (점점 느려짐)"""
    out = np.zeros(int(dur * SR) + SR // 10)
    t = 0.0; gap = 0.035
    while t < dur:
        c = click(1.0)
        i = int(t * SR); out[i:i + len(c)] += c
        t += gap; gap *= 1.07
    return amp * out


LIB = {"thud": thud, "pop": pop, "click": click, "clack": clack, "clink": clink, "fizz": fizz, "crinkle": crinkle,
       "boil": boil, "drip": drip, "zap": zap, "coins": coins, "ding": ding, "splash": splash, "motor": motor,
       "whoosh": whoosh, "ticks": ticks}
# 진짜 녹음 같은 효과음(일레븐랩스로 한 번만 만들어 sfx_lib/ 에 저장. make_sfx_lib.py). 없으면 합성음으로 대신.
REAL = {
    "whoosh": ("very soft short air swoosh transition, subtle, clean, no reverb", 0.6),
    "pop": ("bottle cap popping open, short crisp pop", 0.7),
    "fizz": ("soda can opening with a short carbonation fizz", 1.2),
    "clink": ("two glasses lightly clinking, single clink", 0.8),
    "crinkle": ("plastic snack bag crinkling briefly", 1.0),
    "boil": ("water boiling in a small pot, bubbling", 1.5),
    "drip": ("single water drop falling into water", 0.6),
    "coins": ("a few coins dropping onto a wooden table", 1.0),
    "zap": ("small electric spark zap", 0.6),
    "ding": ("soft elevator ding chime", 1.0),
    "splash": ("small splash of water", 0.9),
    "motor": ("small electric motor whirring, short", 1.2),
    "click": ("plastic button click, single", 0.4),
    "clack": ("light metal parts clacking together, single hit", 0.5),
    "rattle": ("metal shopping cart rattling briefly as it rolls", 1.2),
    "rustle": ("paper sheet rustling briefly", 0.8),
    "pour": ("pouring water into a glass, short", 1.2),
    "ice": ("ice cubes clinking in a glass", 0.9),
    "squeak": ("rubber squeak, short", 0.5),
    "snap": ("dry stick snapping, crisp", 0.5),
    "tear": ("tearing a piece of paper quickly", 0.7),
    "spray": ("short aerosol spray burst", 0.8),
    "beep": ("soft electronic beep, single", 0.4),
    "knock": ("knocking twice on a wooden surface", 0.6),
    "zipper": ("zipper being pulled quickly", 0.7),
    "cap": ("twisting a plastic bottle cap open", 0.8),
    "paper": ("flipping a book page", 0.7),
    "cash": ("cash register drawer open with a ding", 1.0),
}
NAMES = ("fizz(탄산) · pop(뚜껑 뻥) · cap(병뚜껑 돌리기) · crinkle(비닐·과자봉지) · boil(끓는 물) · drip(물방울) · pour(물 따르기) · ice(얼음) · "
         "clink(유리잔) · coins(동전) · cash(계산대) · zap(전기) · ding(알림·엘리베이터) · beep(전자음) · splash(물) · motor(기계·모터) · "
         "click(버튼) · rattle(카트·철망 덜컹) · rustle(종이) · paper(책장) · tear(찢기) · squeak(고무) · snap(뚝 부러짐) · spray(스프레이) · "
         "knock(두드림) · zipper(지퍼)")


# 소리 종류별 크기 (치익·바스락처럼 넓게 퍼지는 소음은 귀에 크게 들려서 많이 줄임)
GAIN = {"fizz": 0.4, "crinkle": 0.35, "boil": 0.4, "splash": 0.4, "motor": 0.45, "whoosh": 0.3,
        "ticks": 0.7, "coins": 0.6, "zap": 0.5, "clink": 0.7, "ding": 0.7}


import pathlib, subprocess
LIB_DIR = pathlib.Path(__file__).parent / "sfx_lib"
REAL_GAIN = {"whoosh": 0.35, "fizz": 0.6, "boil": 0.5, "motor": 0.55, "rattle": 0.6, "crinkle": 0.55, "spray": 0.5, "pour": 0.6}
_CACHE = {}


def _load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).astype(float)
    if not len(x):
        return None
    x = x / (np.sqrt(np.mean(x ** 2)) + 1e-9) * 0.08  # 소리 크기를 고르게(평균 크기 기준)
    fade = min(len(x), int(0.04 * SR))
    x[-fade:] *= np.linspace(1, 0, fade)
    return x


def get(name):
    nm = str(name or "").lower()
    f = LIB_DIR / f"{nm}.mp3"
    if f.exists():
        if nm not in _CACHE:
            try:
                _CACHE[nm] = _load(f)
            except Exception:
                _CACHE[nm] = None
        if _CACHE[nm] is not None:
            return _CACHE[nm] * REAL_GAIN.get(nm, 0.8)
    fn = LIB.get(nm)
    if fn is None and nm in REAL:  # 녹음 파일이 아직 없는 새 이름은 비슷한 합성음으로
        fn = LIB.get({"rattle": "clack", "rustle": "crinkle", "paper": "crinkle", "tear": "crinkle", "pour": "splash", "ice": "clink",
                      "squeak": "click", "snap": "clack", "spray": "fizz", "beep": "ding", "knock": "thud", "zipper": "crinkle",
                      "cap": "click", "cash": "ding"}.get(nm, "click"))
        return fn() * 0.6 if fn else None
    return fn() * GAIN.get(nm, 1.0) if fn else None
