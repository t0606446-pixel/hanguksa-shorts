"""모형(parts) 미리보기 그림: 대본 AI가 만든 모형이 진짜 그 물건처럼 보이는지 확인할 때 쓴다."""
import io
from PIL import Image, ImageDraw
import engine3d as E, props as P


def render(spec, W=520, H=620, azims=(-35, 30), elev=18):
    E.THEME = "dark"
    h = max(0.5, P.height_of(spec)); w = max(0.5, P.width_of(spec))
    size_ = max(h, w * 1.25)
    tiles = []
    for az in azims:
        cam = E.Camera(W, H, target=(0, h * 0.5, 0), dist=size_ * 3.6, azim=az, elev=elev, fov=32)
        sc = E.Scene(cam)
        P.draw(sc, spec, 0, 0, 1.0)
        im = sc.render(E.dark_background(W, H)).convert("RGB")
        # 부품 이름(label)이 붙은 자리에 작은 이름표: 이름표가 맞는 부품에 붙었는지 AI가 볼 수 있게
        try:
            from render import font
            d = ImageDraw.Draw(im); f = font(20, "bold")
            for b in P.part_boxes(spec.get("parts", [])):
                lab = spec["parts"][b[0]].get("label")
                if not lab:
                    continue
                c = (b[2] + b[3]) / 2
                (px, py), _ = cam.proj(c)
                d.ellipse((px - 5, py - 5, px + 5, py + 5), fill=(255, 120, 60))
                d.text((px + 8, py - 12), lab, font=f, fill=(255, 220, 120))
        except Exception:
            pass
        tiles.append(im)
    out = Image.new("RGB", (W * len(tiles), H))
    for i, t in enumerate(tiles):
        out.paste(t, (i * W, 0))
    return out


def png_bytes(spec):
    b = io.BytesIO(); render(spec).save(b, "PNG"); return b.getvalue()
