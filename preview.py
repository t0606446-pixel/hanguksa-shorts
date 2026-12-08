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
        tiles.append(sc.render(E.dark_background(W, H)).convert("RGB"))
    out = Image.new("RGB", (W * len(tiles), H))
    for i, t in enumerate(tiles):
        out.paste(t, (i * W, 0))
    return out


def png_bytes(spec):
    b = io.BytesIO(); render(spec).save(b, "PNG"); return b.getvalue()
