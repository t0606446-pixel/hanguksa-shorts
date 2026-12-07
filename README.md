# 한국사 한 컷: 하루 3편 자동 업로드 쇼츠

고조선부터 시간 순서대로 하루 3편(09:00 · 15:00 · 23:00 KST)을 유튜브 쇼츠로 자동으로 올립니다.

## 동작 방식
매일 00:30 KST에 GitHub Actions가 아래 순서로 돌아갑니다.
1. `write_scripts.py`: 순서표(`episodes.py`)를 보고 앞으로 9편 분량의 대본을 Claude API로 미리 써 둡니다. 초안을 쓴 뒤 감수 단계를 한 번 더 거칩니다.
2. `daily.py`: 다음 3편을 만듭니다.
   - 장면 그림 7~9장: Gemini 이미지 모델로 생성하고, 스타일은 실사 3D 디오라마와 클로즈업을 섞습니다.
   - 내레이션: ElevenLabs로 만들고, 글자 단위 타이밍을 같이 받아서 자막 싱크에 씁니다.
   - 렌더(`render.py`): 장면을 천천히 줌·패닝하고, 위에는 큰 키워드, 가운데에는 굵은 자막을 넣습니다. 배경음(5음계 뜯는 소리와 낮은 지속음)과 전환 효과음도 깝니다.
3. 유튜브에 비공개로 올리면서 예약 공개 시간을 09:00, 15:00, 23:00으로 걸어 둡니다.
4. 진행 상황은 `state.json`, 새 대본은 `scripts/`에 저장되고 저장소에 자동 커밋됩니다.

> 올라가기 전에 대본을 보고 싶으면 GitHub에서 `scripts/epNNN.json`을 열어 고치면 됩니다. 대본은 9편(3일치) 앞서 미리 써 둡니다.

## 처음 설정 (한 번만)
1. **GitHub 저장소**: 이 폴더를 비공개 저장소로 올립니다.
2. **API 키 3개**: 저장소 Settings → Secrets and variables → Actions에 등록합니다.
   - `ANTHROPIC_API_KEY`: 대본 작성용 (console.anthropic.com)
   - `GEMINI_API_KEY`: 그림 생성용 (aistudio.google.com)
   - `ELEVENLABS_API_KEY`: 목소리용 (elevenlabs.io). `config.json`의 `elevenlabs_voice_id`에는 고른 한국어 목소리 ID를 넣습니다.
3. **유튜브 업로드 권한**
   - Google Cloud 콘솔에서 프로젝트를 만들고 *YouTube Data API v3*를 켭니다.
   - OAuth 동의 화면을 만들고(외부, 앱 게시), *OAuth 클라이언트 ID(데스크톱 앱)*를 만들어 `client_secret.json`으로 받습니다.
   - 내 컴퓨터에서 `python get_token.py`를 실행해 쇼츠 채널 계정으로 허용합니다. 출력된 세 값을 Secrets에 `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`으로 넣습니다.
   - ⚠️ **감사(Audit) 신청이 꼭 필요합니다.** 감사를 통과하지 않은 API 프로젝트로 올린 영상은 유튜브가 비공개로 잠그고, 나중에 풀 수도 없습니다. "YouTube API Services - Audit and Quota Extension Form"을 먼저 신청하세요. 통과하기 전에는 아래 수동 모드로 운영하세요.
4. **테스트**: Actions 탭 → daily-shorts → Run workflow.

## 감사 통과 전: 수동 모드
워크플로의 `python daily.py`를 `python daily.py --no-upload`로 바꾸면 영상만 만들어서 Actions 결과물(Artifacts)에 7일 동안 보관합니다. 휴대폰으로 받아서 YouTube 앱에서 예약 업로드하면 됩니다.

## 로컬 확인
```
pip install requests pillow numpy        # ffmpeg, Noto Sans CJK 폰트 필요
python daily.py --mock --no-upload --ep 1   # API 없이 1편 레이아웃 확인 (가짜 그림·무음)
python daily.py --no-upload --ep 1          # 키가 있으면 실제 그림·목소리로 1편 렌더
```

## 바꿀 수 있는 것 (`config.json`)
- `publish_slots`: 업로드 시각
- `image_style`: 그림 스타일 문구
- `voice_settings.speed`: 말 빠르기
- `bgm_volume_db`: 배경음 크기
- `scripts_ahead`: 대본을 며칠치 미리 쓸지
- 시리즈 순서는 `episodes.py`에서 바꿉니다. 1편부터 48편(가야)까지는 직접 짜 두었고, 그 뒤 시대는 자동으로 제안받아 `episodes_extra.json`에 이어 붙입니다.

## 비용 감 (편당 대략)
이미지 8~9장 + 내레이션 300자 정도 + 대본 작성·감수가 들어갑니다. 하루 3편이면 한 달에 90편입니다. ElevenLabs는 월 글자 수 요금제라서 한 달 약 3만 자를 기준으로 요금제를 고르세요.
