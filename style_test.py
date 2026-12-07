"""그림 스타일만 빠르게 확인: 4장만 그려서 out/style/ 에 저장 (약 4장 값만 듦)."""
import pathlib
from assets import make_image, make_clip

OUT = pathlib.Path(__file__).parent / "out" / "style"
OUT.mkdir(parents=True, exist_ok=True)

SAMPLES = [
    ("01_장군", "diorama", "A heroic Goguryeo general figurine in ornate lamellar armor, a plumed helmet and a flowing red cape, standing on a stone fortress wall and pointing his sword forward, tiny soldier figurines with spears and banners behind him."),
    ("02_왕", "closeup", "A king figurine in red royal robes embroidered with a golden dragon and a golden crown, seated on a carved wooden throne inside a palace hall, two court official figurines bowing in front of him."),
    ("03_제사장", "diorama", "A priest-king figurine in white ritual robes and a bronze crown raising a round bronze mirror at a stone altar on a mountain top, a crowd of villager figurines in hemp clothes bowing around the altar, incense smoke."),
    ("04_마을", "diorama", "A Bronze Age village with thatched pit houses, villager figurines carrying baskets of grain, a farmer figurine with an ox plowing a field, and a big stone dolmen at the edge of the village."),
]

for name, shot, prompt in SAMPLES:
    make_image({"image_prompt": prompt, "shot": shot}, OUT / f"{name}.jpg")
    print("완료", name)

# 움직임 테스트: 장군 장면 하나만 6초 영상으로 (약 600원)
make_clip({"motion": "Slow push-in; the general raises his sword and shouts, the soldiers behind him lift their spears, banners and his red cape flutter in the wind."},
          OUT / "01_장군.jpg", 6, OUT / "01_장군_움직임.mp4")
print("완료 영상")
