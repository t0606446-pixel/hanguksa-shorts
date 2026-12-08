"""완성 영상을 텔레그램으로 휴대폰에 보내기 + 업로드용 제목·설명·태그 정리.
GitHub Secrets에 TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID가 있으면 자동으로 보냄(없으면 건너뜀)."""
import os, pathlib
import requests


def upload_card(script, description, tags, publish_hint=None):
    title = f"{script['yt_title']} #shorts"
    tag_line = " ".join("#" + t.replace(" ", "") for t in tags[:12])
    lines = [f"🎬 {script.get('era', '')} #{script['ep']:03d}"]
    if publish_hint:
        lines.append(f"⏰ 예약: {publish_hint}")
    lines += ["", "▼ 제목 (길게 눌러 복사)", title, "", "▼ 설명", description, "", "▼ 태그", tag_line]
    if script.get("pinned_comment"):
        lines += ["", "📌 고정 댓글 (올린 뒤 댓글로 달고 '고정')", script["pinned_comment"]]
    if script.get("_prev_title"):
        lines += ["", "🔗 관련 동영상에 걸 것 (이전 편)", script["_prev_title"]]
    return title, "\n".join(lines)


def save_card(out_mp4, card_text):
    p = pathlib.Path(out_mp4).with_name(pathlib.Path(out_mp4).stem + "_업로드정보.txt")
    p.write_text(card_text, encoding="utf-8")
    return p


def send(out_mp4, title, card_text):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not tok or not chat:
        return False
    base = f"https://api.telegram.org/bot{tok}"
    try:
        with open(out_mp4, "rb") as f:
            r = requests.post(f"{base}/sendVideo", data={"chat_id": chat, "caption": title[:1000],
                                                         "supports_streaming": "true", "width": 1080, "height": 1920},
                              files={"video": (pathlib.Path(out_mp4).name, f, "video/mp4")}, timeout=300)
        if not r.ok:  # 영상이 너무 크면 파일로
            with open(out_mp4, "rb") as f:
                r = requests.post(f"{base}/sendDocument", data={"chat_id": chat, "caption": title[:1000]},
                                  files={"document": (pathlib.Path(out_mp4).name, f, "video/mp4")}, timeout=300)
        requests.post(f"{base}/sendMessage", data={"chat_id": chat, "text": card_text[:4000]}, timeout=60)
        print("  텔레그램 전송", "완료" if r.ok else f"실패 {r.status_code} {r.text[:200]}")
        return r.ok
    except Exception as e:  # 알림 실패가 제작을 막지 않게
        print("  텔레그램 전송 실패:", e)
        return False


def send_text(text):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if tok and chat:
        try:
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", data={"chat_id": chat, "text": text[:4000]}, timeout=60)
        except Exception as e:
            print("  텔레그램 전송 실패:", e)


def send_reels(path):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not (tok and chat and pathlib.Path(path).exists()):
        return
    try:
        with open(path, "rb") as f:
            requests.post(f"https://api.telegram.org/bot{tok}/sendVideo",
                          data={"chat_id": chat, "caption": "📱 인스타 릴스용 (팔로우 버튼 버전)", "supports_streaming": "true"},
                          files={"video": (pathlib.Path(path).name, f, "video/mp4")}, timeout=300)
    except Exception as e:
        print("  릴스 전송 실패:", e)


def send_photo(path, caption=""):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not (tok and chat and pathlib.Path(path).exists()):
        return
    try:
        with open(path, "rb") as f:  # 압축 없는 원본으로 받도록 문서로 전송
            requests.post(f"https://api.telegram.org/bot{tok}/sendDocument",
                          data={"chat_id": chat, "caption": caption},
                          files={"document": (pathlib.Path(path).name, f, "image/jpeg")}, timeout=120)
    except Exception as e:
        print("  썸네일 전송 실패:", e)
