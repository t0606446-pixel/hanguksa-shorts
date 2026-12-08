"""장면 이미지(Gemini)와 내레이션(ElevenLabs, 글자 단위 타이밍)을 만든다.
API 키가 없거나 --mock 이면 확인용 가짜 이미지·무음 타이밍으로 대신한다."""
import base64, json, math, os, pathlib, subprocess, time
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = pathlib.Path(__file__).parent
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
PRICE = CFG["pricing"]
COST = {"images": 0, "video_sec": 0, "usd": 0.0, "tts_chars": 0}  # 이번 편에서 실제로 API를 부른 만큼
import threading
_LOCK = threading.Lock()


def cost_reset():
    COST.update(images=0, video_sec=0, usd=0.0, tts_chars=0)


def _retry(fn, tries=4):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:  # noqa
            if i == tries - 1:
                raise
            wait = 5 * 2 ** i
            print(f"  재시도 {i + 1} ({e}) {wait}s 후")
            time.sleep(wait)


# ── 이미지 ──────────────────────────────────────────────
def make_image(scene, path, mock=False, ref=None):
    """ref: 앞 장면 그림. 넣으면 같은 그림체·같은 인물 얼굴/복장으로 이어 그림."""
    path = pathlib.Path(path)
    if path.exists():
        return path
    st = CFG["image_style"]
    prompt = f"{scene['image_prompt']}\n\n{st[scene.get('shot', 'diorama')]}\n{st['common']}"
    parts = [{"text": prompt}]
    if ref and pathlib.Path(ref).exists():
        parts = [{"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(pathlib.Path(ref).read_bytes()).decode()}},
                 {"text": "The image above is the previous scene of the same short film. Create a NEW scene (new composition and camera angle) "
                          "that keeps exactly the same art style, color palette, lighting, materials and the same character designs "
                          "(same faces, hair and costumes) for any recurring character. Do not copy the layout.\n\nNEW SCENE:\n" + prompt}]
    if mock or not os.environ.get("GEMINI_API_KEY"):
        mock_image(scene, path)
        return path

    def call():
        model = CFG["image_model"]
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"},
            json={"contents": [{"parts": parts}],
                  "generationConfig": {"responseModalities": ["IMAGE"],
                                       "imageConfig": {"aspectRatio": "9:16"}}},
            timeout=180)
        if r.status_code == 404:  # 모델 이름이 -preview 유무로 바뀐 경우 대비
            alt = model[:-8] if model.endswith("-preview") else model + "-preview"
            r = requests.post(r.url.replace(model, alt), headers=r.request.headers, data=r.request.body, timeout=180)
        if r.status_code in (403, 429):
            raise SystemExit(f"Gemini 이미지 권한/한도 오류({r.status_code}): API 키 프로젝트에 결제가 연결됐는지 확인하세요.\n{r.text[:300]}")
        r.raise_for_status()
        for part in r.json()["candidates"][0]["content"]["parts"]:
            data = part.get("inlineData") or part.get("inline_data")
            if data:
                return base64.b64decode(data["data"])
        raise RuntimeError("이미지가 응답에 없음")
    raw = _retry(call)
    with _LOCK:
        COST["images"] += 1
        COST["usd"] += PRICE["image_usd"]
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(raw)
    Image.open(tmp).convert("RGB").save(path, quality=95)
    tmp.unlink()
    return path


def mock_image(scene, path):
    """API 없이 레이아웃 확인용: 회색 배경 위 잘라낸 땅 블록(디오라마) 또는 질감 클로즈업."""
    W, H = 1080, 1920
    rng = np.random.default_rng(abs(hash(scene["image_prompt"])) % 2**32)
    if scene.get("shot") == "closeup":
        base = rng.normal(0, 1, (H // 8, W // 8))
        img = Image.fromarray(((base - base.min()) / (np.ptp(base) + 1e-9) * 90 + 60).astype("uint8")).resize((W, H), Image.BICUBIC)
        img = Image.merge("RGB", [img.point(lambda v: v * 1.05), img.point(lambda v: v * 0.92), img.point(lambda v: v * 0.75)])
        img = img.filter(ImageFilter.GaussianBlur(6))
        d = ImageDraw.Draw(img)
        d.ellipse((W * .2, H * .32, W * .8, H * .62), fill=(120, 140, 110))
        d.ellipse((W * .26, H * .36, W * .74, H * .58), fill=(150, 168, 132))
        img = img.filter(ImageFilter.GaussianBlur(3))
    else:
        img = Image.new("RGB", (W, H), (226, 226, 222))
        d = ImageDraw.Draw(img)
        cx, cy, a, b, h = W / 2, H * .44, 430, 250, 260
        top = [(cx, cy - b), (cx + a, cy), (cx, cy + b), (cx - a, cy)]
        d.polygon([(cx - a, cy), (cx, cy + b), (cx, cy + b + h), (cx - a, cy + h)], fill=(120, 84, 56))
        d.polygon([(cx, cy + b), (cx + a, cy), (cx + a, cy + h), (cx, cy + b + h)], fill=(98, 68, 46))
        for k in range(1, 4):
            y = h * k / 4
            d.line([(cx - a, cy + y), (cx, cy + b + y), (cx + a, cy + y)], fill=(140, 104, 70), width=6)
        d.polygon(top, fill=(108, 142, 78))
        for _ in range(60):
            u, v = rng.uniform(-.8, .8, 2)
            x, y = cx + (u - v) * a / 2, cy + (u + v) * b / 2
            d.ellipse((x - 14, y - 10, x + 14, y + 10), fill=(86, 120, 62))
        d.ellipse((cx - a, cy + b + h + 10, cx + a, cy + b + h + 70), fill=(205, 205, 200))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 30, index=1) \
        if os.path.exists("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc") else ImageFont.load_default()
    d.text((40, H - 120), "[샘플용 가짜 그림 · 실제는 AI 이미지]", font=f, fill=(255, 255, 255, 200))
    img.save(path, quality=92)


# ── AI 영상 (그림 → 움직이는 클립) ────────────────────────
def _find_video_b64(obj):
    if isinstance(obj, dict):
        if obj.get("type") == "video" and obj.get("data"):
            return obj["data"]
        for v in obj.values():
            r = _find_video_b64(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_video_b64(v)
            if r:
                return r
    return None


def make_clip(scene, image_path, seconds, path, mock=False):
    """장면 그림을 첫 프레임으로 seconds초짜리 미니어처 영상 클립 생성 (Gemini Omni Flash)."""
    path = pathlib.Path(path)
    if path.exists():
        return path
    vc = CFG["video"]
    seconds = int(min(15, max(3, math.ceil(seconds))))
    motion = scene.get("motion") or vc["default_motion"]
    prompt = (f"{seconds} second, 9:16 vertical video. Use the image as the first frame. {motion} "
              f"{vc['motion_style']}")
    if mock or not os.environ.get("GEMINI_API_KEY"):
        # 확인용: 천천히 다가가는 카메라
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(image_path), "-t", str(seconds),
                        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                               "zoompan=z='1+0.0015*on':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=720x1280:fps=30",
                        "-pix_fmt", "yuv420p", str(path)], check=True)
        return path
    img_b64 = base64.b64encode(pathlib.Path(image_path).read_bytes()).decode()

    def call():
        r = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"].strip(), "Content-Type": "application/json"},
            json={"model": vc["model"],
                  "input": [{"type": "image", "data": img_b64, "mime_type": "image/jpeg"},
                            {"type": "text", "text": prompt}],
                  "response_format": {"type": "video", "aspect_ratio": "9:16",
                                      "duration": f"{seconds}s", "resolution": vc["resolution"]},
                  "background": False, "store": False, "stream": False},
            timeout=900)
        if 400 <= r.status_code < 500 and r.status_code != 429:
            raise SystemExit(f"Gemini 영상 오류 {r.status_code}: {r.text[:600]}")
        r.raise_for_status()
        data = _find_video_b64(r.json())
        if not data:
            raise RuntimeError("응답에 영상이 없음: " + r.text[:300])
        return base64.b64decode(data)
    raw = _retry(call, tries=3)
    with _LOCK:
        COST["video_sec"] += seconds
        COST["usd"] += seconds * PRICE["video_usd_per_sec"].get(vc["resolution"], 0.074)
    tmp = path.with_suffix(".part.mp4")
    tmp.write_bytes(raw)
    tmp.rename(path)
    return path


# ── 내레이션 ────────────────────────────────────────────
def make_voice(text, wav_path, align_path, mock=False, model=None):
    """wav와 글자별 [시작, 끝] 타이밍을 만든다."""
    wav_path, align_path = pathlib.Path(wav_path), pathlib.Path(align_path)
    if wav_path.exists() and align_path.exists():
        return json.loads(align_path.read_text(encoding="utf-8"))
    if mock or not os.environ.get("ELEVENLABS_API_KEY"):
        al = mock_alignment(text)
        dur = al["end"][-1] + 0.5
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                        "-t", f"{dur:.2f}", str(wav_path)], check=True)
    else:
        def call():
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{CFG['elevenlabs_voice_id']}/with-timestamps"
            hdr = {"xi-api-key": os.environ["ELEVENLABS_API_KEY"].strip(), "Content-Type": "application/json"}
            bodies = [
                {"text": text, "model_id": model or CFG["elevenlabs_model"], "voice_settings": CFG["voice_settings"]},
                {"text": text, "model_id": CFG["elevenlabs_model"]},          # 설정값 문제일 때
                {"text": text, "model_id": "eleven_turbo_v2_5"},               # 빠른 모델 이름이 다를 때
                {"text": text, "model_id": "eleven_multilingual_v2"},          # 모델 문제일 때
            ]
            for body in bodies:
                r = requests.post(url, params={"output_format": "mp3_44100_128"}, headers=hdr, json=body, timeout=300)
                if r.ok:
                    return r.json()
                print(f"  ElevenLabs 거절 {r.status_code}: {r.text[:400]}")
                if r.status_code not in (400, 422):
                    break
            raise SystemExit(f"ElevenLabs 오류 {r.status_code}: {r.text[:600]}")
        res = _retry(call)
        COST["tts_chars"] += len(text)
        mp3 = wav_path.with_suffix(".mp3")
        mp3.write_bytes(base64.b64decode(res["audio_base64"]))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ac", "1", "-ar", "44100", str(wav_path)], check=True)
        a = res["alignment"]
        al = {"chars": a["characters"], "start": a["character_start_times_seconds"], "end": a["character_end_times_seconds"]}
        al = tighten_pauses(wav_path, al)
    align_path.write_text(json.dumps(al, ensure_ascii=False), encoding="utf-8")
    return al


def tighten_pauses(wav_path, al, max_gap=0.3, keep=0.2):
    """문장 사이 1초씩 멍하게 쉬는 걸 0.2초 정도로 줄인다(쇼츠 호흡). 글자 타이밍도 같이 당김."""
    import wave
    import numpy as np
    with wave.open(str(wav_path), "rb") as w:
        sr, n = w.getframerate(), w.getnframes()
        x = np.frombuffer(w.readframes(n), np.int16).copy()
    ch, st, en = al["chars"], list(al["start"]), list(al["end"])
    idx = [i for i, c in enumerate(ch) if c.strip()]
    cuts = []  # (시작초, 끝초)
    for a, b in zip(idx, idx[1:]):
        g0, g1 = en[a], st[b]
        kp = 0.34 if ch[a] in ".?!…" else (0.2 if ch[a] in ",~" else keep)  # 문장 끝은 숨 한 번, 쉼표는 짧게
        if g1 - g0 > max(max_gap, kp + 0.1):
            c0, c1 = g0 + kp / 2, g1 - kp / 2
            seg = x[int(c0 * sr):int(c1 * sr)].astype(float)
            if len(seg) and np.sqrt(np.mean(seg ** 2)) < 600:  # 정말 조용할 때만 자름
                cuts.append((c0, c1))
    lead = st[idx[0]] if idx else 0  # 맨 앞 침묵도 0.12초만
    if lead > 0.25:
        cuts.insert(0, (0.0, lead - 0.12))
    if not cuts:
        return al
    keep_mask = np.ones(len(x), bool)
    for c0, c1 in cuts:
        a0, a1 = int(c0 * sr), int(c1 * sr)
        keep_mask[a0:a1] = False
        f = min(int(0.01 * sr), a0)  # 자른 자리 딸깍 소리 방지
        if f > 0:
            x[a0 - f:a0] = (x[a0 - f:a0] * np.linspace(1, 0, f)).astype(np.int16)
        if a1 + f < len(x):
            x[a1:a1 + f] = (x[a1:a1 + f] * np.linspace(0, 1, f)).astype(np.int16)
    y = x[keep_mask]

    def shift(t):
        return t - sum(max(0.0, min(t, c1) - c0) for c0, c1 in cuts)
    al = dict(al, start=[shift(t) for t in st], end=[shift(t) for t in en])
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.tobytes())
    print(f"  쉬는 구간 {len(cuts)}곳 줄임 (-{(len(x) - len(y)) / sr:.1f}초)")
    return al


def mock_alignment(text, cps=7.2):
    chars, start, end, t = [], [], [], 0.25
    for ch in text:
        d = 0.0 if ch == " " else (0.32 if ch in ",." else 1 / cps)
        if ch == " ":
            d = 0.05
        chars.append(ch); start.append(t); end.append(t + d); t += d
    return {"chars": chars, "start": start, "end": end}


def elevenlabs_quota():
    """ElevenLabs 이번 달 사용 글자 수 / 한도 (요금제 안에서 차감)"""
    try:
        r = requests.get("https://api.elevenlabs.io/v1/user/subscription",
                         headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"].strip()}, timeout=30)
        if r.ok:
            j = r.json()
            return j.get("character_count"), j.get("character_limit")
    except Exception:
        pass
    return None, None


# ---------- 모션그래픽용: 배경 없는 미니어처 사물 그림 ----------
OBJ_STYLE = ("single isolated object, stylized 3D miniature diorama prop, soft clay and painted-resin materials, "
             "warm soft studio lighting, slight top-down three-quarter view, centered, fills 80% of the frame, "
             "on a perfectly plain flat solid light grey background (#E6E6E6), no ground, no floor, no cast shadow, "
             "absolutely no text, no letters, no writing, no signs, no labels, no nameplates, no numbers, no people unless described")


def cut_background(src, dst, tol=38):
    """배경 지우기. 너무 적게 지워지면(배경에 그라데이션) 허용치를 올려 다시"""
    for t in (tol, 60, 85):
        frac = _cut(src, dst, t)
        if frac > 0.18:
            break
    return dst


def _cut(src, dst, tol):
    """테두리에서 이어진 배경색을 투명하게 (단색 배경 전제)"""
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.open(src).convert("RGB")
    w, h = im.size
    key = (255, 0, 255)
    work = im.copy()
    for xy in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]:
        if work.getpixel(xy) != key:
            ImageDraw.floodfill(work, xy, key, thresh=tol)
    import numpy as np
    arr = np.array(work)
    mask = ~((arr[:, :, 0] == 255) & (arr[:, :, 1] == 0) & (arr[:, :, 2] == 255))
    alpha = Image.fromarray((mask * 255).astype("uint8")).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    out = im.convert("RGBA")
    out.putalpha(alpha)
    bbox = alpha.point(lambda v: 255 if v > 20 else 0).getbbox()
    if bbox:
        out = out.crop(bbox)
    out.save(dst)
    return 1 - mask.mean()  # 지워진 비율


def make_object(desc, path, mock=False):
    """desc(영어 사물 묘사) → 배경 지운 PNG. 테스트(mock)면 None(엔진이 대체 그림 사용)"""
    path = pathlib.Path(path)
    if path.exists():
        return path
    if mock or not os.environ.get("GEMINI_API_KEY") or not desc:
        return None
    prompt = f"{desc}\n\n{OBJ_STYLE}"

    def call():
        model = CFG.get("object_model") or CFG["image_model"]
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"},
            json={"contents": [{"parts": [{"text": prompt}]}],
                  "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "1:1"}}},
            timeout=180)
        if r.status_code == 404:
            alt = model[:-8] if model.endswith("-preview") else model + "-preview"
            r = requests.post(r.url.replace(model, alt), headers=r.request.headers, data=r.request.body, timeout=180)
        r.raise_for_status()
        for part in r.json()["candidates"][0]["content"]["parts"]:
            data = part.get("inlineData") or part.get("inline_data")
            if data:
                return base64.b64decode(data["data"])
        raise RuntimeError("이미지가 응답에 없음")
    raw = _retry(call)
    with _LOCK:
        COST["images"] += 1
        COST["usd"] += PRICE.get("object_usd", PRICE["image_usd"])
    tmp = path.with_suffix(".raw.png")
    tmp.write_bytes(raw)
    cut_background(tmp, path)
    tmp.unlink()
    return path


def voice_with_outro(text, sig, wav_path, align_path, mock=False):
    """마지막 인사(매번 같은 문장)는 고음질 모델로 한 번만 녹음해 저장해 두고 이어 붙인다.
    → 끝인사 억양이 매번 자연스럽고, 그만큼 크레딧도 덜 씀"""
    import hashlib, wave
    import numpy as np
    wav_path, align_path = pathlib.Path(wav_path), pathlib.Path(align_path)
    if mock or not sig or not text.rstrip().endswith(sig) or not os.environ.get("ELEVENLABS_API_KEY"):
        return make_voice(text, wav_path, align_path, mock=mock)
    if wav_path.exists() and align_path.exists():
        return json.loads(align_path.read_text(encoding="utf-8"))
    body = text.rstrip()[: -len(sig)].rstrip()
    cache = pathlib.Path(__file__).parent / "voice_cache"
    cache.mkdir(exist_ok=True)
    key = hashlib.md5(f"{CFG['elevenlabs_voice_id']}|{sig}|v2".encode()).hexdigest()[:12]
    cw, ca = cache / f"outro_{key}.wav", cache / f"outro_{key}.json"
    sal = make_voice(sig, cw, ca, model=CFG.get("outro_model", "eleven_multilingual_v2"))
    bw = wav_path.with_name("body.wav"); ba = align_path.with_name("body_align.json")
    bal = make_voice(body, bw, ba)
    with wave.open(str(bw), "rb") as w:
        sr = w.getframerate(); xb = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    with wave.open(str(cw), "rb") as w:
        xs = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    # 본문 끝 무음 다듬고 0.3초 쉬고 끝인사
    nz = np.nonzero(np.abs(xb) > 300)[0]
    xb = xb[: (nz[-1] + int(0.05 * sr)) if len(nz) else len(xb)]
    lead = np.nonzero(np.abs(xs) > 300)[0]
    k0 = max(0, (lead[0] - int(0.03 * sr)) if len(lead) else 0)
    xs = xs[k0:]
    cut_s = k0 / sr
    gap = 0.3
    off = len(xb) / sr + gap - cut_s
    y = np.concatenate([xb, np.zeros(int(gap * sr), np.int16), xs])
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.tobytes())
    t_end = len(xb) / sr
    al = {"chars": list(bal["chars"]) + [" "] + list(sal["chars"]),
          "start": list(bal["start"]) + [t_end] + [t + off for t in sal["start"]],
          "end": list(bal["end"]) + [t_end + gap] + [t + off for t in sal["end"]]}
    align_path.write_text(json.dumps(al, ensure_ascii=False), encoding="utf-8")
    return al
