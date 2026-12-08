"""효과음 라이브러리를 일레븐랩스 '효과음 만들기'로 한 번만 만든다(진짜 녹음 같은 소리).
이미 있는 파일은 건너뛰니 여러 번 돌려도 크레딧이 다시 안 든다. 전부 만들면 약 1,000~1,500 크레딧."""
import os, sys, requests, pathlib
import sfx

out = sfx.LIB_DIR; out.mkdir(exist_ok=True)
key = os.environ["ELEVENLABS_API_KEY"].strip()
made = 0
for name, (prompt, dur) in sfx.REAL.items():
    f = out / f"{name}.mp3"
    if f.exists() and f.stat().st_size > 1000:
        continue
    r = requests.post("https://api.elevenlabs.io/v1/sound-generation",
                      headers={"xi-api-key": key, "Content-Type": "application/json"},
                      json={"text": prompt, "duration_seconds": max(0.5, dur), "prompt_influence": 0.6}, timeout=120)
    if not r.ok:
        print(f"{name}: 실패 {r.status_code} {r.text[:200]}")
        if r.status_code in (401, 402, 429):
            sys.exit(1)
        continue
    f.write_bytes(r.content); made += 1
    print(f"{name}: 완료 ({len(r.content) // 1024}KB)")
print(f"새로 만든 효과음 {made}개")
