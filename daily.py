"""하루치(3편) 만들고 예약 업로드.
  python daily.py                  # 오늘 09/15/23시 슬롯 채우기 (GitHub Actions가 새벽에 실행)
  python daily.py --mock --no-upload --ep 1   # API 없이 1편 템플릿 확인용 렌더
"""
import argparse, datetime as dt, json, os, pathlib, shutil, sys
from zoneinfo import ZoneInfo

from assets import make_image, make_voice, make_clip, COST, cost_reset, elevenlabs_quota
from render import render, render_reels, full_text, scene_timing, read_wav, SR, XFADE

ROOT = pathlib.Path(__file__).parent
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
KST = ZoneInfo(CFG["timezone"])
STATE = ROOT / CFG.get("state_file", "state.json")
SCR = ROOT / CFG.get("scripts_dir", "scripts")
WORK = ROOT / "work"
OUT = ROOT / "out"


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"next_ep": 1, "done_slots": [], "uploads": []}


def save_state(s):
    STATE.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


CTA_LINES = [
    "이런 거 더 궁금하면 구독해 두세요. 매일 하나씩 뜯어봐요.",
    "재밌었으면 좋아요 한 번만요. 다음 실험 만드는 힘이 돼요.",
    "주변에 이거 모르는 친구 있으면 보내 주세요.",
    "궁금한 물건 있으면 댓글로 남겨 주세요. 다음에 뜯어볼게요.",
    "구독해 두시면 세상 모든 '왜?'를 하나씩 풀어 드려요.",
    "좋아요랑 구독, 그게 다음 편 만드는 힘이에요.",
]


def add_cta(script):
    """대본에 구독·좋아요 멘트가 없으면 마지막(예고) 장면 바로 앞에 자연스럽게 한 문장 넣기"""
    if script.get("cta_text") and any(script["cta_text"] in sc["narration"] for sc in script["scenes"]):
        return script
    script.pop("cta_text", None)
    for sc in script["scenes"]:
        if any(k in sc["narration"] for k in ("구독", "좋아요")):
            script["cta_text"] = next((x for x in sc["narration"].replace("!", ".").split(".") if "구독" in x or "좋아요" in x), "").strip()
            return script
    line = CTA_LINES[(script["ep"] - 1) % len(CTA_LINES)]
    target = script["scenes"][-2] if len(script["scenes"]) >= 2 else script["scenes"][-1]
    target["narration"] = target["narration"].rstrip() + " " + line
    script["cta_text"] = line
    return script


def build(ep, mock=False):
    script = json.loads((SCR / f"ep{ep:03d}.json").read_text(encoding="utf-8"))
    if CFG.get("cta", True):
        script = add_cta(script)
    sig = CFG.get("signature_outro")
    if sig and sig not in script["scenes"][-1]["narration"]:
        script["scenes"][-1]["narration"] = script["scenes"][-1]["narration"].rstrip() + " " + sig
    wd = WORK / f"ep{ep:03d}"
    wd.mkdir(parents=True, exist_ok=True)
    print(f"[ep{ep:03d}] {script['yt_title']}")
    cost_reset()
    # 목소리 먼저: 실패해도 그림 값(유료)을 안 쓰게
    text, _ = full_text(script)
    from assets import voice_with_outro
    al = voice_with_outro(text, sig, wd / "voice.wav", wd / "align.json", mock=mock)
    print("  내레이션 완료")
    from concurrent.futures import ThreadPoolExecutor
    n = len(script["scenes"])
    if script.get("format") == "mg":
        return build_mg(script, ep, wd, al, mock)
    # 그림: 1장면 먼저(기준 그림) → 나머지는 3개씩 동시에 (GitHub 실행 시간 절약)
    imgs = [None] * n
    imgs[0] = make_image(script["scenes"][0], wd / "scene01.jpg", mock=mock)
    ref = imgs[0] if CFG.get("style_reference", True) else None
    with ThreadPoolExecutor(3) as ex:
        futs = {i: ex.submit(make_image, script["scenes"][i], wd / f"scene{i + 1:02d}.jpg", mock, ref) for i in range(1, n)}
        for i, f in futs.items():
            imgs[i] = f.result()
    print(f"  이미지 {n}장 완료")
    clips = [None] * n
    if CFG.get("video", {}).get("enabled"):
        vdur = len(read_wav(wd / "voice.wav")) / SR
        starts, ends, _ = scene_timing(script, al, vdur)
        n_anim = CFG["video"].get("animate_scenes", "all")
        n_anim = n if n_anim == "all" else min(n, int(n_anim))
        with ThreadPoolExecutor(3) as ex:
            futs = {}
            for i in range(n_anim):
                need = min(ends[i] - starts[i] + XFADE + 0.4, CFG["video"].get("clip_max_sec", 15))
                futs[i] = ex.submit(make_clip, script["scenes"][i], imgs[i], need, wd / f"clip{i + 1:02d}.mp4", mock)
            for i, f in futs.items():
                clips[i] = f.result()
        print(f"  영상 {n_anim}개 완료")
    OUT.mkdir(exist_ok=True)
    out = OUT / f"ep{ep:03d}.mp4"
    dur = render(script, imgs, wd / "voice.wav", al, out, CFG["series_name"], CFG["bgm_volume_db"], clips=clips)
    print(f"  렌더 완료 {dur:.1f}s → {out}")
    try:  # 썸네일: 첫 장면 그림 + 상단 띠 제목 (영상과 같은 디자인)
        from thumb import make_thumb
        from numfmt import fmt as _nf
        from PIL import Image as _Im
        lines = [_nf(x) for x in (script.get("top_title") or [script["yt_title"][:14]])][:2]
        make_thumb(_Im.open(imgs[0]), lines, ep, out.with_name(out.stem + "_썸네일.jpg"), CFG["series_name"], crop_cy=0.75)
        print("  썸네일 완료")
    except Exception as e:
        print("  썸네일 생략:", e)
    if CFG.get("make_reels", True):
        render_reels(script, imgs, wd / "voice.wav", al, OUT / f"ep{ep:03d}_릴스.mp4", CFG["series_name"], CFG["bgm_volume_db"], clips=clips)
        print("  릴스 버전 완료")
    return script, out


def build_mg(script, ep, wd, al, mock):
    """모션그래픽 방식: 사물도 코드로 만든 3D 모형(max_objects=0이면 그림 비용 0원)"""
    if not CFG.get("max_objects", 0):
        hero = next((sc.get("object") for sc in script["scenes"] if sc.get("object")), None)
        return _render_mg(script, ep, [{"_hero_spec": hero} for _ in script["scenes"]], al)
    from concurrent.futures import ThreadPoolExecutor
    from assets import make_object
    from PIL import Image as _Im
    jobs = {}
    for i, sc in enumerate(script["scenes"]):
        if sc.get("object"):
            jobs[(i, "object")] = sc["object"]
        for k, st in enumerate(sc.get("steps", []) or []):
            if isinstance(st, list) and len(st) > 1 and st[1]:
                jobs[(i, f"step{k}")] = st[1]
        for side in ("left", "right"):
            v = sc.get(side)
            if isinstance(v, list) and len(v) > 1 and v[1]:
                jobs[(i, side)] = v[1]
    objs = [dict() for _ in script["scenes"]]
    # 비용 줄이기: 같은 묘사는 한 번만, 한 편에 최대 max_objects장. 넘치면 대표(첫) 사물로 대신함
    cap = CFG.get("max_objects", 5)
    uniq = []
    for k, desc in jobs.items():
        if desc not in uniq and len(uniq) < cap:
            uniq.append(desc)
    with ThreadPoolExecutor(3) as ex:
        futs = {desc: ex.submit(make_object, desc, wd / f"obj{j + 1:02d}.png", mock) for j, desc in enumerate(uniq)}
        made = {desc: (_Im.open(f.result()).convert("RGBA") if f.result() else None) for desc, f in futs.items()}
    hero = made.get(uniq[0]) if uniq else None
    for (i, key), desc in jobs.items():
        objs[i][key] = made.get(desc) or hero
    for o in objs:
        o["_hero"] = hero
    print(f"  사물 그림 {len(uniq)}장 완료 (장면 {len(jobs)}곳에 사용)")
    return _render_mg(script, ep, objs, al)


def _render_mg(script, ep, objs, al):
    wd = WORK / f"ep{ep:03d}"
    OUT.mkdir(exist_ok=True)
    out = OUT / f"ep{ep:03d}.mp4"
    dur = render(script, objs, wd / "voice.wav", al, out, CFG["series_name"], CFG["bgm_volume_db"])
    print(f"  렌더 완료 {dur:.1f}s → {out}")
    try:
        import mg
        from thumb import make_thumb
        from numfmt import fmt as _nf
        sc0 = dict(script["scenes"][0], _i=0)
        spec0 = sc0.get("object") or objs.get("_hero_spec") if isinstance(objs, dict) else sc0.get("object")
        try:
            shot = mg.hero_shot(spec0) if spec0 else None
        except Exception:
            shot = None
        if shot is None:
            shot = mg.frame(sc0, 3.6, 4.0, objs[0]).crop((0, 430, 1080, 1330))
        lines = [_nf(x) for x in (script.get("top_title") or [script["yt_title"][:14]])][:2]
        make_thumb(shot, lines, ep, out.with_name(out.stem + "_썸네일.jpg"), CFG["series_name"], crop_cy=0.5)
        print("  썸네일 완료")
    except Exception as e:
        print("  썸네일 생략:", e)
    return script, out


def description(script):
    d = script["description"].strip()
    refs = [r for r in script.get("references", []) if r]
    if refs:
        d += "\n\n📖 참고 자료\n" + "\n".join(f"· {r}" for r in refs)
    if CFG.get("channel") == "lab":
        d += f"\n\n🔬 {CFG['series_name']} EP.{script['ep']} · {script['era']}\n일상 속 모든 '왜?'를 3D로 뜯어보는 연구소."
    else:
        d += f"\n\n📚 {CFG['series_name']} EP.{script['ep']} · {script['era']}\n고조선부터 차례대로, 교과서에 안 나오는 한국사.\n※ 사물 그림은 AI로 재현한 것으로 실제 유물·유적과 다를 수 있어요."
    return d


def cost_report(script, state=None):
    """이번 편 비용(추정) + 이번 달 누적 → 알림용 문장"""
    krw = CFG["pricing"]["krw_per_usd"]
    usd = COST["usd"] + script.get("script_cost_usd", 0)
    won = round(usd * krw)
    lines = ["", "💸 이번 편 비용 (추정)",
             f"  그림 {COST['images']}장 · 영상 {COST['video_sec']}초 · 대본 → 약 {won:,}원"]
    if state is not None:
        month = dt.datetime.now(KST).strftime("%Y-%m")
        state.setdefault("costs_krw", {})
        state["costs_krw"][month] = state["costs_krw"].get(month, 0) + won
        state["costs_total_krw"] = state.get("costs_total_krw", 0) + won
        lines.append(f"  이번 달 누적 약 {state['costs_krw'][month]:,}원")
        cap = CFG.get("credit_budget_krw")
        if cap:
            left = cap - state["costs_total_krw"]
            lines.append(f"  충전액 {cap:,}원 중 남은 추정 {max(0, left):,}원 (약 {max(0, left) // 1300}편)")
    used, limit = elevenlabs_quota() if os.environ.get("ELEVENLABS_API_KEY") else (None, None)
    if used is not None and limit:
        lines.append(f"  🎙 목소리(월정액): {used:,} / {limit:,}자 사용 ({used / limit * 100:.0f}%)")
    print("\n".join(lines))
    return "\n".join(lines)


def deliver(script, out, hint=None, state=None):
    """업로드 정보(제목·설명·태그) 파일로 저장 + 비용 + 텔레그램으로 휴대폰에 보내기"""
    from notify import upload_card, save_card, send
    prev = SCR / f"ep{script['ep'] - 1:03d}.json"
    if prev.exists():
        script["_prev_title"] = json.loads(prev.read_text(encoding="utf-8")).get("yt_title", "")
    if not script.get("pinned_comment"):
        script["pinned_comment"] = "여러분은 이 사실, 알고 계셨나요? 🤔 댓글로 알려주세요"
    tags = CFG["youtube"]["base_tags"] + script.get("tags", [])
    title, card = upload_card(script, description(script), tags, hint)
    card += "\n" + cost_report(script, state)
    if state is not None:  # 지금까지 만든 편수 세기
        made = state.setdefault("made", [])
        if script["ep"] not in [m.get("ep") for m in made]:
            made.append({"ep": script["ep"], "date": dt.datetime.now(KST).strftime("%Y-%m-%d"), "title": script.get("yt_title", "")[:40]})
        month = dt.datetime.now(KST).strftime("%Y-%m")
        n_month = sum(1 for m in made if m.get("date", "").startswith(month))
        card += (f"\n📊 지금까지 만든 편: 총 {len(made)}편 (이번 달 {n_month}편)"
                 f"\n   방금 만든 건 EP.{script['ep']} · 다음은 EP.{max(m['ep'] for m in made) + 1}")
    save_card(out, card)
    send(out, title, card)
    from notify import send_reels, send_photo
    send_photo(out.with_name(out.stem + "_썸네일.jpg"), "🖼 썸네일 (업로드할 때 '썸네일 → 사진'에서 이걸 고르세요)")
    send_reels(out.with_name(out.stem + "_릴스.mp4"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true", help="API 없이 가짜 그림·무음으로")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--ep", type=int, help="이 편만 렌더")
    ap.add_argument("--one", action="store_true", help="다가오는 시간대 한 편만 만들고 끝")
    a = ap.parse_args()

    if a.ep:
        state = load_state()
        script, out = build(a.ep, mock=a.mock)
        deliver(script, out, state=None if a.mock else state)
        if not a.mock:
            state["next_ep"] = max(state["next_ep"], a.ep + 1)  # 매일 자동 제작은 그다음 편부터
            save_state(state)
        return

    state = load_state()
    now = dt.datetime.now(KST)
    today = now.date()
    for slot in CFG["publish_slots"]:
        key = f"{today.isoformat()} {slot}"
        if key in state["done_slots"]:
            continue
        hh, mm = map(int, slot.split(":"))
        when = dt.datetime.combine(today, dt.time(hh, mm), KST)
        if a.one and when < now - dt.timedelta(hours=2):  # 이미 한참 지난 시간대는 건너뜀(실패한 회차는 다음 시간대가 이어받음)
            continue
        ep = state["next_ep"]
        while ep in state.get("skip_eps", []):  # 이미 만들어 둔 편은 건너뛰기
            ep += 1
        month = now.strftime("%Y-%m")
        spent = state.get("costs_krw", {}).get(month, 0)
        budget = CFG.get("monthly_budget_krw")
        cap = CFG.get("credit_budget_krw")
        if cap and state.get("costs_total_krw", 0) + 1300 > cap * 0.9:  # 충전액의 90%에서 멈춤(추정치라 여유를 둠)
            msg = (f"⛔ 구글 충전액 {cap:,}원 중 약 {state.get('costs_total_krw', 0):,}원을 써서 제작을 멈췄어요. "
                   f"AI Studio에서 실제 잔액을 확인하고 충전한 뒤, config.json의 credit_budget_krw를 새 금액으로 바꾸고 "
                   f"state_lab.json의 costs_total_krw를 0으로 바꾸면 다시 시작해요.")
            print(msg)
            from notify import send_text
            send_text(msg)
            break
        if budget and spent + (800 if CFG.get("format") == "mg" else 2600) > budget:  # 한 편 더 만들면 예산을 넘으면 멈춤
            msg = f"⛔ 이번 달 예산 {budget:,}원에 도달해서 제작을 멈췄어요 (현재 약 {spent:,}원). 다음 달 1일에 자동으로 다시 시작해요."
            print(msg)
            from notify import send_text
            send_text(msg)
            break
        if not (SCR / f"ep{ep:03d}.json").exists():
            print(f"ep{ep:03d} 대본이 없어요. write_scripts.py가 먼저 돌아야 합니다.")
            sys.exit(1)
        script, out = build(ep, mock=a.mock)
        if a.no_upload:
            print("  (업로드 생략)")
            deliver(script, out, f"{today.month}/{today.day} {slot}", state)
        else:
            from upload import upload
            future = when - now > dt.timedelta(minutes=20)
            publish_at = when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if future else None
            vid = upload(out, f"{script['yt_title']} #shorts", description(script),
                         CFG["youtube"]["base_tags"] + script.get("tags", []), CFG, publish_at)
            print(f"  업로드 완료 https://youtube.com/shorts/{vid}  공개: {publish_at or '즉시'}")
            state["uploads"].append({"ep": ep, "video_id": vid, "slot": key})
            deliver(script, out, f"{today.month}/{today.day} {slot} 자동 예약 완료 ✅", state)
        state["done_slots"].append(key)
        state["next_ep"] = ep + 1
        save_state(state)
        shutil.rmtree(WORK / f"ep{ep:03d}", ignore_errors=True)
        if a.one:
            break


if __name__ == "__main__":
    main()
