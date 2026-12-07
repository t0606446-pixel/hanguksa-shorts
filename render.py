"""대본 + 이미지 + 내레이션 → 1080x1920 쇼츠 mp4.
화면: 천천히 줌·패닝되는 장면 그림, 위쪽 큰 키워드, 가운데 굵은 자막(말하는 타이밍에 맞춰 2~3어절씩)."""
import json, math, os, pathlib, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
XFADE = 0.30
ROOT = pathlib.Path(__file__).parent


def font(size, weight="black"):
    cands = {
        "black": ["/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc"],
        "bold": ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"],
    }[weight]
    for p in cands:
        if os.path.exists(p):
            return ImageFont.truetype(p, size, index=1)  # index 1 = KR
    out = subprocess.run(["fc-match", "-f", "%{file}", f"Noto Sans CJK KR:{weight}"], capture_output=True, text=True).stdout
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
    out, cur = [], []
    for w in words:
        clean_len = len(w[0].strip(",.?!"))
        cur_len = sum(len(x[0].strip(",.?!")) for x in cur)
        if cur and cur_len + clean_len > maxlen:
            out.append(cur); cur = []
        cur.append(w)
        if w[0].endswith((",", ".", "?", "!")):
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    res = []
    for k, c in enumerate(out):
        s = first_time(al, c[0][1])
        e = al["end"][min(c[-1][2] - 1, len(al["end"]) - 1)] + 0.12
        label = " ".join(x[0] for x in c).rstrip(",.")
        res.append([label, s, e])
    for k in range(len(res) - 1):  # 다음 자막 전까지 유지(빈틈 0.35초 이하면 메움)
        if res[k + 1][1] - res[k][2] < 0.35:
            res[k][2] = res[k + 1][1]
    return res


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
        self.k, self.last = -1, None

    def get(self, k):
        while self.k < k:
            buf = self.p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3:
                break  # 클립이 짧으면 마지막 프레임 유지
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
    h = 120
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(sh)
    d.text(((w - (b1[2] - b1[0])) / 2 - b1[0], 18 - b1[1]), main, font=f1, fill=(0, 0, 0, 200))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    d = ImageDraw.Draw(img)
    d.text(((w - (b1[2] - b1[0])) / 2 - b1[0], 14 - b1[1]), main, font=f1, fill=(255, 214, 140, 255))
    if sub:
        d.text(((w - (b2[2] - b2[0])) / 2 - b2[0], 76 - b2[1]), sub, font=f2, fill=(255, 255, 255, 170))
    return img


def title_sprite(lines):
    """상단 고정 제목 2줄 (노랑 / 빨강, 굵은 테두리)"""
    cols = [(255, 222, 0, 255), (255, 70, 70, 255)]
    parts = [text_sprite(t, 86, fill=cols[k % 2], stroke=9, shadow=10, maxw=W - 100) for k, t in enumerate(lines)]
    h = sum(p.height for p in parts) - 40 * (len(parts) - 1)
    img = Image.new("RGBA", (W, h), (0, 0, 0, 0))
    y = 0
    for p in parts:
        img.alpha_composite(p, ((W - p.width) // 2, y)); y += p.height - 40
    return img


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


def mix_audio(voice, total, boundaries, seed, bgm_db):
    n = int(total * SR)
    v = np.zeros(n); v[:min(n, len(voice))] = voice[:n]
    m = bgm(total, seed)
    env = np.convolve(np.abs(v), np.ones(4410) / 4410, mode="same")
    env = np.clip(env / (env.max() + 1e-9) * 4, 0, 1)
    duck = 1 - 0.5 * env
    g = 10 ** (bgm_db / 20) * 4
    out = v * 1.0 + m * g * duck
    for i, b in enumerate(boundaries):
        w = whoosh(seed=seed + i)
        a = int(max(0, b - 0.3) * SR); e = min(n, a + len(w))
        out[a:e] += w[:e - a]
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
def render(script, images, voice_wav, al, out_path, series_name="한국사 한 컷", bgm_db=-24, only_frames=None, clips=None):
    text, offsets = full_text(script)
    voice = read_wav(voice_wav)
    vdur = len(voice) / SR
    starts, ends, total = scene_timing(script, al, vdur)
    clips = clips or [None] * len(images)
    readers = {}
    caps = chunks(text, al)

    ims = [prep_image(p) for p in images]
    kinds = [(script["ep"] + i) % 4 for i in range(len(ims))]
    kw = [text_sprite(sc["keyword"], 120, fill=(255, 255, 255, 240), stroke=5, shadow=20) if sc.get("keyword") else None
          for sc in script["scenes"]]
    cap_sprites = {c[0]: text_sprite(c[0], 70, stroke=6, shadow=12) for c in caps}
    title = title_sprite(script["top_title"]) if script.get("top_title") else None
    sub = "" if script.get("top_title") else f"{series_name} #{script['ep']:03d}"
    huds = [hud_sprite(sc.get("hud") or script["era"], sub) for sc in script["scenes"]]

    def scene_frame(i, t):
        lt = max(0.0, t - starts[i] + XFADE / 2)
        if clips[i]:
            if i not in readers:
                readers[i] = ClipReader(clips[i])
            fr = readers[i].get(int(lt * FPS))
            if fr is not None:
                return fr
        d0 = ends[i] - starts[i] + XFADE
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
        img = img.convert("RGBA")
        # 아래쪽 살짝 어둡게 (자막 가독성)
        img.alpha_composite(GRAD)
        hs = huds[i]
        if title is not None:
            img.alpha_composite(title, (0, 120))
            img.alpha_composite(hs, ((W - hs.width) // 2, 120 + title.height - 10))
        else:
            img.alpha_composite(hs, ((W - hs.width) // 2, 170))
        # 키워드
        if kw[i] is not None:
            lt = t - starts[i]
            a = min(1, lt / 0.35)
            sp = kw[i]
            s = 0.92 + 0.08 * (1 - (1 - a) ** 3)
            if s < 0.999:
                sp = sp.resize((int(sp.width * s), int(sp.height * s)), Image.BICUBIC)
            if a < 1:
                sp = sp.copy(); sp.putalpha(sp.getchannel("A").point(lambda v: int(v * a)))
            img.alpha_composite(sp, ((W - sp.width) // 2, (640 if title is not None else 400) - sp.height // 2 + int((1 - a) * 20)))
        # 자막
        for label, s0, e0 in caps:
            if s0 <= t < e0:
                sp = cap_sprites[label]
                lt = t - s0
                if lt < 0.12:
                    sc = 0.86 + 0.14 * (lt / 0.12)
                    sp = sp.resize((int(sp.width * sc), int(sp.height * sc)), Image.BICUBIC)
                img.alpha_composite(sp, ((W - sp.width) // 2, 1280 - sp.height // 2))
                break
        return img.convert("RGB")

    if only_frames is not None:
        return [frame(t) for t in only_frames]

    out_path = pathlib.Path(out_path)
    mixwav = out_path.with_suffix(".mix.wav")
    write_wav(mixwav, mix_audio(voice, total, starts[1:], script["ep"], bgm_db))
    tmp = out_path.with_name(out_path.stem + ".partial.mp4")
    nf = int(total * FPS)
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", str(mixwav), "-c:v", "libx264", "-preset", "veryfast",
                           "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
                           "-movflags", "+faststart", str(tmp)], stdin=subprocess.PIPE)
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


def _grad():
    g = np.zeros((H, W, 4), dtype=np.uint8)
    ys = np.arange(H)
    a = np.clip((ys - H * 0.5) / (H * 0.5), 0, 1) ** 1.6 * 120
    top = np.clip((H * 0.16 - ys) / (H * 0.16), 0, 1) * 70
    g[..., 3] = (np.maximum(a, top))[:, None].astype(np.uint8)
    return Image.fromarray(g, "RGBA")


GRAD = _grad()
