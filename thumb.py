"""쇼츠 썸네일(1080x1920): 위 검은 띠에 큰 제목 2줄 + 가운데 장면 + 아래 채널 로고. 영상 상단 띠와 같은 디자인."""
import pathlib
from PIL import Image, ImageDraw, ImageFilter
from render import font, rich_sprite, W, H, WHITE, ROOT

ACCENTS = [(255, 222, 0, 255), (90, 255, 110, 255)]


def cover(img, w, h, cy=0.5):
    s = max(w / img.width, h / img.height)
    im = img.resize((int(img.width * s) + 1, int(img.height * s) + 1), Image.LANCZOS)
    y0 = int((im.height - h) * cy)
    x0 = (im.width - w) // 2
    return im.crop((x0, y0, x0 + w, y0 + h))


def make_thumb(scene_img, lines, ep, out, series="미니어처 한국사", crop_cy=0.5, zoom=1.0):
    accent = ACCENTS[ep % 2]
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    # 제목
    sps = [rich_sprite([(t, WHITE if k == 0 and len(lines) > 1 else accent)], 128, "black", stroke=0, shadow=0, maxw=W - 60)
           for k, t in enumerate(lines)]
    band_h = 150 + sum(s.height for s in sps) + 10 * (len(sps) - 1) + 40
    # 장면 (띠 아래 ~ 바닥)
    area_h = H - band_h
    src = scene_img.convert("RGB")
    if zoom != 1.0:
        cw, ch = src.width / zoom, src.height / zoom
        src = src.crop((int((src.width - cw) / 2), int((src.height - ch) * crop_cy), int((src.width + cw) / 2), int((src.height - ch) * crop_cy + ch)))
    scene = cover(src, W, area_h, crop_cy).convert("RGBA")
    canvas.alpha_composite(scene, (0, band_h))
    # 아래쪽 어둡게 + 로고
    grad = Image.new("L", (1, 420))
    for y in range(420):
        grad.putpixel((0, y), int(235 * (y / 419) ** 1.6))
    shade = Image.new("RGBA", (W, 420), (0, 0, 0, 255))
    shade.putalpha(grad.resize((W, 420)))
    canvas.alpha_composite(shade, (0, H - 420))
    d = ImageDraw.Draw(canvas)
    # 띠: EP 배지 + 채널 이름
    fb = font(46, "black")
    tag = f"EP.{ep}"
    tw = int(fb.getlength(tag))
    d.rounded_rectangle((44, 46, 44 + tw + 44, 46 + 76), radius=38, fill=accent)
    d.text((66, 56), tag, font=fb, fill=(10, 10, 10, 255))
    d.text((44 + tw + 70, 60), series, font=font(42, "bold"), fill=(210, 210, 210, 255))
    y = 150
    for s in sps:
        canvas.alpha_composite(s, ((W - s.width) // 2, y))
        y += s.height + 10
    # 고인돌이 + 채널 이름 (오른쪽 아래)
    for mp in (ROOT / "assets" / "mascot.png", ROOT / "mascot.png"):
        if mp.exists():
            m = Image.open(mp).convert("RGBA").resize((300, 300), Image.LANCZOS)
            canvas.alpha_composite(m, (W - 330, H - 360))
            break
    d.text((50, H - 150), series, font=font(64, "black"), fill=(255, 255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0, 255))
    canvas.convert("RGB").save(out, quality=92)
    return out
