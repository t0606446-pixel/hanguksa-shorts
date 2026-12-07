"""처음 한 번만 내 컴퓨터에서 실행: 유튜브 채널 업로드 권한(refresh token) 받기.
  1) Google Cloud 콘솔에서 'OAuth 클라이언트 ID(데스크톱 앱)'를 만들고 client_secret.json 으로 저장
  2) python get_token.py   → 브라우저에서 쇼츠 올릴 채널 계정으로 로그인·허용
  3) 출력된 YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN 을 GitHub Secrets에 등록"""
import http.server, json, threading, urllib.parse, webbrowser
import requests

SCOPE = "https://www.googleapis.com/auth/youtube.upload"
PORT = 8765

c = json.load(open("client_secret.json"))
c = c.get("installed") or c.get("web")
redirect = f"http://127.0.0.1:{PORT}/"
code_box = {}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        code_box["code"] = q.get("code", [None])[0]
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
        self.wfile.write("완료! 이 창을 닫고 터미널로 돌아가세요.".encode())

    def log_message(self, *a):
        pass


srv = http.server.HTTPServer(("127.0.0.1", PORT), H)
url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code",
    "scope": SCOPE, "access_type": "offline", "prompt": "consent"})
print("브라우저가 안 열리면 이 주소를 여세요:\n", url)
webbrowser.open(url)
srv.handle_request()  # 로그인 후 돌아올 때까지 기다림
r = requests.post("https://oauth2.googleapis.com/token", data={
    "code": code_box["code"], "client_id": c["client_id"], "client_secret": c["client_secret"],
    "redirect_uri": redirect, "grant_type": "authorization_code"})
r.raise_for_status()
print("\nYT_CLIENT_ID =", c["client_id"])
print("YT_CLIENT_SECRET =", c["client_secret"])
print("YT_REFRESH_TOKEN =", r.json()["refresh_token"])
