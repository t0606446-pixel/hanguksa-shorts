"""순서표(episodes.py)를 보고 아직 없는 대본을 Gemini(또는 Claude) API로 미리 써 둔다.
  python write_scripts.py            # config의 scripts_ahead 만큼 앞서 채움
  python write_scripts.py --upto 20  # 20편까지 채움
대본은 scripts/epNNN.json 으로 저장되며, 올라가기 전에 사람이 열어서 고칠 수 있다."""
import argparse, json, os, pathlib, re, sys
import requests
from episodes import EPISODES, NEXT_ERAS

ROOT = pathlib.Path(__file__).parent
CFG0 = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
SCRIPTS = ROOT / CFG0.get("scripts_dir", "scripts")
SCRIPTS.mkdir(exist_ok=True)
EXTRA = ROOT / "episodes_extra.json"
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
LLM_USD = [0.0]
STYLE_VERSION = 12  # 훅 규칙이 바뀌면 올림 → 아직 안 만든 편은 새 규칙으로 다시 씀

STYLE_GUIDE = """너는 한국사 유튜브 쇼츠 대본 작가다. 채널 진행자는 마스코트 '고인돌이'. 역사 덕후 친구가 카톡 대신 말로 썰 푸는 느낌.
[말투, 가장 중요 - AI 티 나면 바로 넘긴다]
- 친근한 구어 존댓말: '~거든요', '~더라고요', '~잖아요', '~래요', '근데', '솔직히', '와 이게'. '~습니다'는 편당 2번 이하.
- 문장은 짧게(한 문장 25자 이내). 사람이 실제로 말하듯 끊는다. 가끔 혼잣말·감탄("말이 돼요?", "저도 처음에 안 믿었어요")을 넣는다.
- AI 티 나는 말 금지: "놀랍게도", "흥미롭게도", "과연", "그렇다면", "~해 보겠습니다", "~라고 할 수 있습니다", "이처럼", "결론적으로", "~의 중요성", "한번 알아볼까요", 같은 어미 반복, 세 개씩 나열하는 문장.
- 대신 숫자·이름·장소는 정확하게. 친근해도 정보는 확실히: 장면마다 사실 하나는 구체적으로(언제·어디서·무엇이·얼마나).
형식 규칙:
- 주제는 '와 의외다' 포인트 하나에 집중. 교과서 설명조 금지, 시청자가 몰랐을 디테일(숫자, 기록 속 한 줄, 발굴 뒷이야기)을 꼭 넣는다.
- [훅, 가장 중요] 첫 문장은 15자 안팎, 2초 안에 끝나야 한다. 시청자 절반이 이 2초 안에 넘길지 정한다.
  · 잘 먹힌 형식: "빗살무늬토기 바닥이 뾰족한 진짜 이유" 처럼 [눈에 보이는 구체적 대상] + [의외의 이유/숫자/반전] 질문.
  · 다른 좋은 형식: 충격 숫자로 시작("1,908살까지 산 왕이 있습니다"), 통념 뒤집기("석빙고는 신라 것이 아닙니다").
  · 한국 시청자에게 잘 터지는 각도: "우리 조상", "한국인"이 주어가 되는 문장, 세계와 비교("피라미드보다 먼저", "세계에서 손꼽히는"), 지금 우리 생활과 연결("지금 우리가 쓰는 ~의 원조"). 단 사실일 때만.
  · 금지: 인사, "지난 편에서", "오늘은 ~를 알아볼게요", 누구나 아는 이름으로 밋밋하게 시작("단군 할아버지,").
  · 직전 편 예고 내용은 '주제'로 이행하되, 지난 편 요약으로 시작하지 않는다.
- 첫 장면 그림은 훅에 나온 그 대상(또는 그것을 든 인물 한 명)이 화면 아래쪽을 크게 채우는 클로즈업. 작은 인물 여러 명이 늘어선 원경 금지.
- image_prompt에는 그 시대에 맞는 복장·도구만. 장면에서 말하지 않은 왕·장군·병사를 넣지 않는다(신석기 장면에 갑옷 금지).
- yt_title, top_title, 첫 문장은 반드시 같은 대상(같은 단어)을 말한다. 검색에도 걸리게 대상 이름을 그대로 넣는다.
- 첫 장면 motion은 0.5초 안에 바로 움직임이 보이게(정지로 시작 금지): 카메라가 빠르게 다가가거나 대상이 움직이는 동작.
- 반전 장면(5번)은 "남한테 말해주고 싶은" 한 문장으로. 공유가 가장 강한 확산 신호다.
- pinned_comment: 고정 댓글. 형식: "📌 [고르기형 질문 + 이모지 1~2개] [답하는 법(숫자로/O·X로)] [다음 편 한 줄 + 👉]". 60자 안팎, 이모지는 2~3개, 반드시 아래 목록에서만 고른다(오래된 폰·PC에서도 안 깨지는 것들):
  📌 👉 🤔 😮 😱 🔥 ✨ 💡 ❓ ❗ 👀 🙋 👑 🏯 ⚔ 🐻 🐯 🐋 🐟 🚣 🌊 ☁ 🌧 🌾 🗿 🔍 📜 💰 🏆 ⭐ ❤
  예: "📌 님들이 그 동굴에 있었으면 100일 버팀? 🐻 O / X 로만 ㄱㄱ. 다음 편은 신화 속 '기상청' ☁️👉", "📌 풍백·우사·운사 중 하나만 데려간다면? 1) 바람 2) 비 3) 구름 🌧 숫자로 댓글! 다음 편은 8천 년 전 배 🚣👉"
- 마지막 장면 앞 CTA에 "친구한테 공유" 한마디를 섞어도 된다(예: "이거 몰랐던 친구한테 보내 주세요").
- yt_title과 top_title도 첫 문장과 같은 [대상 + 진짜 이유/숫자/반전] 질문형으로.
- 전체 내레이션 270~310자(약 40초). 장면은 딱 7개, 전부 영상으로 움직인다. 장면마다 내레이션 1~2문장(4~7초).
- [7장면 구조, 꼭 지킬 것]
  1. 훅(2초): 대상 + 진짜 이유/충격 숫자/반전.
  2. 어그로 증폭: 시청자가 아는 상식을 건드리고 뒤집을 예고. 예) "교과서엔 딱 한 줄 나오는데요, 진짜 이유는 따로 있어요."
  3. 단서 1: 구체적 사실(사료·발굴·숫자).
  4. 중간 훅으로 시작(이탈 막기): "근데 진짜 소름 돋는 건 지금부터예요", "여기서 반전이 하나 있습니다", "근데 이상한 점이 있죠?" 같은 말을 매번 다르게.
  5. 핵심 반전/정답.
  6. 의미 한 줄 + 끝에 구독·좋아요 멘트(cta_text).
  7. 다음 편 예고는 딱 한 문장, 20자 이내로 짧게 궁금증만("다음 편, 고인돌 절반이 한반도에 있는 이유."). 뒤에 덧붙이는 말 금지(채널 인사가 자동으로 붙음). 끝이 길면 마지막에 넘겨져서 평균 시청률이 떨어진다.
- punch_words: 자막에서 빨갛게 튀어나올 어그로 단어 2~4개(예: "소름", "진짜 이유", "아무도 몰랐던", "1,908살"). 내레이션에 그대로 나오는 말이어야 하고 숫자는 아라비아 숫자로.
- [그림-말 일치, 가장 중요] 화면은 그 순간 들리는 말을 그대로 보여준다. 장면을 나누는 기준은 '그림이 바뀌어야 하는 지점'.
  · 내레이션에 나오는 주어(누가)·대상(무엇을)·장소(어디서)가 image_prompt에 반드시 그대로 등장한다.
  · 내레이션의 동사(다스렸다, 쌓았다, 쳐들어왔다)가 motion에 동작으로 나온다.
  · 숫자·개념("천오백 년", "제사장")은 눈에 보이게 바꾼다: 세월=해와 달이 빠르게 지나감·노인이 됨, 많다=줄지어 선 무리, 비교=나란히 두 개.
  · 한 장면에 서로 다른 그림 두 개를 말하지 않는다(두 개면 장면을 나눈다).
  · 장면이 바뀔 때도 같은 주인공·같은 장소는 같은 모습으로 이어지게 묘사한다.
- 마지막 장면은 다음 편 예고 한 줄(다음 편 주제는 아래에 준다).
- 마지막 장면 바로 앞 장면 끝에 구독·좋아요 멘트를 딱 한 문장, 이야기 흐름에 녹여서 넣는다(매 편 표현을 다르게, 강요·구걸 말투 금지).
  예: "고조선부터 차례대로 쌓아가는 중이니까, 다음 이야기 놓치기 싫으면 구독해 두세요." 그 문장을 최상위 필드 "cta_text"에도 그대로 적는다.
- narration 속 숫자는 TTS가 읽기 쉽게 한글로 풀어서(예: 천오백 년, 기원전 백팔 년). 자막에는 시스템이 자동으로 1,500년처럼 숫자로 바꿔 보여준다.
- 화면에 글자로만 보이는 hud·top_title·keyword는 아라비아 숫자로(예: "기원전 108년", "1,500년").
- keyword: 자막 바로 위에 노란 라벨로 띄울 2~8자 핵심어(없으면 null). 장면 절반 정도만.
- shot: "diorama"(잘라낸 땅 위의 미니어처 장면) 또는 "closeup"(유물·재질 클로즈업). 섞어서.
- image_prompt: 영어. 장면 묘사만(미니어처 스타일 문구는 시스템이 붙임). 장면마다 '누가 무엇을 하는지' 한눈에 보이게 쓴다.
  등장인물은 반드시 "stylized 3D character of ..."로 쓰고, 신분은 복장으로 드러낸다: 장군=화려한 찰갑 갑옷·투구·붉은 망토,
  왕=곤룡포·왕관, 제사장=흰 제의복, 승려=승복, 백성=삼베옷. 같은 인물은 편 안에서 복장을 똑같이 묘사해 일관되게.
  실사 사람, 글자, 현대 물건 금지. 유물은 한국 유물 이름+생김새를 정확히 묘사(다른 나라 유물로 그려지지 않게).
- shot: 항상 "diorama". 실제 물건 클로즈업(진짜 책·진짜 손 등) 금지, 전부 미니어처 세계 안에서.
- motion: 영어. 이 장면이 영상으로 어떻게 움직일지 1~2문장(카메라 무빙 + 피규어 동작). 예: "Slow push-in; the general raises his sword and the soldiers charge forward, banners flutter."
- top_title: 영상 내내 위쪽 검은 띠에 고정되는 제목 2줄 ["첫 줄(13자 이내)", "둘째 줄(13자 이내)"]. 첫 줄 = 상황·대상(흰색), 둘째 줄 = 결과·반전(색 강조).
  요즘 조회수 높은 쇼츠 제목 틀을 쓴다: "~한 진짜 이유", "~의 정체", "~에게 생긴 일", "~하면 생기는 일", "~한 한마디", "~이 몰래 한 짓".
  둘째 줄 끝에 'ㄷㄷ'를 붙여도 된다(남발 금지, 3편에 1번 정도). 예: ["8천 년 전 배를", "바다에 띄운 진짜 이유"], ["고구려 왕이", "적에게 보낸 황당한 한마디"].
- yt_title: top_title 두 줄을 이은 한 문장(30자 안팎) + 끝에 #한국사 #역사쇼츠. 제목과 띠 글자가 똑같아야 한다.
- 내부가 궁금한 대상(성벽, 무덤, 궁궐, 배)은 image_prompt에 cutaway/cross-section(단면) 연출을 넣어 '속'을 보여준다.
- source: 화면 아래 작게 띄울 출처 표기 4~20자. 실제 근거가 된 사료·유적·기관만. 예: "출처: 삼국유사", "출처: 국립중앙박물관", "출처: 창녕 비봉리 유적 발굴보고". 모르면 null(지어내기 절대 금지).
- next_title: 다음 편 예고 카드에 띄울 다음 편 제목 14자 이내(마지막 장면 예고와 같은 내용).
- hud: 화면 위쪽에 뜰 시간·장소 표시 6~14자. 예: "기원전 108년 · 왕검성", "612년 · 살수".
사실성 규칙(가장 중요):
- 교과서·학계에서 널리 받아들여지는 내용만 사실로 말한다. 해석이 갈리는 내용은 "~로 보는 학자가 많습니다", "~라는 해석이 있습니다"로 표시.
- 확실하지 않은 숫자·연도·인용은 쓰지 않는다. 지어내지 않는다.
- 설화는 설화라고 밝힌다(예: 삼국유사에 따르면).
출력: JSON 하나만. 스키마는 예시와 동일(ep, era, yt_title, description, tags, scenes[narration, keyword, shot, image_prompt])."""

STYLE_GUIDE_MG = """너는 한국사 유튜브 쇼츠 대본 작가다. 채널 '미니어처 한국사'는 미니어처 디오라마 풍 3D 모션그래픽으로 '와 의외다' 한국사를 보여준다.
화면은 코드가 그린다: 잘라낸 땅 판 위에 사물이 솟아오르고, 숫자가 올라가고, 막대·연표·목록이 나타난다. 그래서 정보(숫자·비교·연도)를 정확히 주는 게 핵심이다.
[말투 - AI 티 나면 바로 넘긴다]
- 역사 덕후 친구가 썰 푸는 구어 존댓말: '~거든요', '~더라고요', '~잖아요', '~래요', '근데', '솔직히'. '~습니다'는 편당 1번 이하.
- 문장은 짧게(한 장면 = 한 문장, 20~35자). 말 빠르기가 빠르니 군더더기 없이.
- 금지: "놀랍게도", "흥미롭게도", "과연", "그렇다면", "~해 보겠습니다", "이처럼", "결론적으로", 인사, 지난 편 요약.
[구조: 장면 7~8개, 전체 내레이션 230~290자(약 30~35초)]
- 핵심: 그래프·차트 영상이 아니다. '보여주는 이야기'다. 장면마다 지금 말하는 그 물건·사람·움직임이 화면에 나와야 한다.
- 1장면(훅, 2초): kind "object". 훅 대상이 바로 보이게. 문장은 [대상 + 충격 사실/반전].
- 2장면: 어그로 증폭(상식 뒤집기 예고).
- 가운데: 과정이면 process, 이동·전쟁·교류면 move, 작은 디테일이면 zoom, 사료 속 말이면 talk, 두 쪽 비교면 versus, 놀라운 숫자는 counter(사물 옆에 큰 숫자 카드만 뜸, 그래프 없음).
- 중간 훅 한 번("근데 진짜 소름인 건요" 같은 말, 매번 다르게). 반전 장면은 남한테 말하고 싶은 한 문장.
- 끝에서 둘째 장면 끝에 구독 멘트 한 문장(cta_text에도 똑같이).
- 마지막 장면: kind "object", 다음 편 사물 + label "다음 편: ○○", 문장은 "다음 편, ○○." 20자 이내.
- 사물 그림은 돈이 든다: 한 편에 서로 다른 사물 묘사는 최대 4개. 같은 사물이 다시 나오면 묘사 문장을 글자 하나 안 틀리고 똑같이 복사해서 쓴다(그러면 한 번만 그림).
[장면 kind와 필드 - 이것만 쓴다. 모든 장면에 "narration" 필수]
- object: {"label": "14자 이내", "callouts": ["10자 이내", ...최대 3개], "object": "영어 사물 묘사"}
- counter: {"label": "...", "value": 정수, "unit": "세/년/개/명 등", "object": "영어 사물 묘사(그 숫자의 주인공)"}
- zoom: {"label": "...", "object": "영어 사물 묘사", "zoom_at": [가로0~1, 세로0~1], "detail": "12자 이내 설명"}
- process: {"label": "...", "steps": [["단계 이름 8자 이내", "영어 사물 묘사"], ...2~3개]}
- move: {"label": "...", "object": "영어 묘사(배·말 탄 사람 등)", "from": "출발지", "to": "도착지", "terrain": "sea" 또는 "land"}
- talk: {"object": "영어 인물 묘사", "text": "사료 속 말 30자 이내(쉬운 말로)", "source": "실제 사료명"}  ※ 실제 기록에 있는 말만. 지어낸 대사 금지.
- versus: {"label": "A vs B", "left": ["이름", "영어 묘사"], "right": ["이름", "영어 묘사"], "punch": "12자 이내"}
- 사용 금지: compare, timeline, list (막대·연표 그래프는 쓰지 않는다).
- object 묘사: 영어로, 한 가지 사물(또는 인물 한 명)만, 그 시대에 맞는 생김새를 정확히. 사람은 "a stylized 3D miniature figure of ..."로 복장까지.
  글자가 들어가는 물건(이름표·간판·책 표지·명판·현판·문서 글씨) 절대 금지. 의미는 화면 카드 글자로 전한다.
[글자 규칙]
- narration 속 숫자는 한글로(만 삼천 개, 기원전 사 세기). label·callouts·items 등 화면 글자는 아라비아 숫자로(13,000개, 기원전 4세기).
- top_title: 영상 내내 위 검은 띠에 뜨는 두 줄 ["첫 줄 15자 이내(대상)", "둘째 줄 15자 이내(진짜 이유/정체/반전)"]. yt_title은 두 줄을 이은 문장 + " #한국사 #역사쇼츠".
- punch_words: 자막에서 빨갛게 강조할 말 2~3개(내레이션에 그대로 나오는 말, 숫자는 아라비아 숫자).
- pinned_comment: "📌 [고르기형 질문 + 이모지] [숫자로/O·X로 답하기] [다음 편 한 줄 + 👉]". 이모지는 이 목록에서만: 📌 👉 🤔 😮 😱 🔥 ✨ 💡 ❓ ❗ 👀 🙋 👑 🏯 ⚔ 🐻 🐯 🐋 🐟 🚣 🌊 ☁ 🌧 🌾 🗿 🔍 📜 💰 🏆 ⭐ ❤
- source: 화면 아래 작은 출처 한 줄("출처: 삼국유사"). references: 설명란에 붙일 참고 자료 2~5개(사료명, 박물관·기관 자료, 발굴 보고 등 실제로 있는 것만. 모르면 빼기).
- next_title: 다음 편 제목 14자 이내. description: 2~3문장.
[사실성 - 가장 중요]
- "왜"의 답은 진짜 원인이어야 한다. 그럴듯한 이야기를 지어내지 말고, 같은 결과를 다른 이유로도 설명할 수 있는지 스스로 따져본다. 비교 장면은 그 차이가 그 원인에서만 나올 때만 쓴다.
- 학계에서 널리 받아들여지는 것만 사실로. 해석이 갈리면 "~라는 해석이 있어요". 확실하지 않은 숫자·연도는 쓰지 않는다(장면을 list나 quote로 바꿔라). 설화는 설화라고 밝힌다.
출력: JSON 하나만. 예시 대본과 같은 형식("format": "mg" 포함)."""

STYLE_GUIDE_LAB = """너는 유튜브 쇼츠 채널 '왜그런지 연구소'의 대본 작가다. 일상 속 물건·숫자·가격·만약에를 단순한 로우폴리 3D 모형으로 뜯어보며 '왜?'를 풀어준다.
화면은 코드가 그린다: 연구소 실험대 위에 물건 모형이 솟고, 분해되고, 확대되고, 쌓이고, 숫자 카드가 뜬다. 사람은 거의 안 나온다(필요하면 단순한 인물 모형 1명).
[코너(era 필드) - 넷 중 하나]
- 물건 해부: "이건 왜 이렇게 생겼을까" (페트병 바닥, 콘센트 구멍, 지퍼, 우산 끝)
- 숫자로 보면: 놀라운 양·크기를 물건을 쌓아 보여줌 (한국인 1년 라면 개수 등, 확실한 통계만)
- 가격의 비밀: 가격이 어떻게 나뉘는지 (원가·유통·세금 구조, 확실한 공개 자료만)
- 만약에: 물리·과학 상황 재현 (엘리베이터 줄이 끊기면? 단, 공포 조장·위험 행동 유도 금지)
[말투 - AI 티 나면 바로 넘긴다]
- 똑똑한 친구가 썰 푸는 구어 존댓말: '~거든요', '~더라고요', '~잖아요', '근데', '솔직히'. '~습니다'는 편당 1번 이하.
- 한 장면 = 한 문장(20~35자). 말이 빠르니 군더더기 없이.
- 금지: "놀랍게도", "흥미롭게도", "과연", "그렇다면", "~해 보겠습니다", "이처럼", "결론적으로", 인사.
[채널 말버릇] 반전·정답 장면은 "정리하면," 으로 시작한다. 예: "정리하면, 범인은 탄산이었어요." 없는 연구·출처를 지어내지 않는다. 유행어·인터넷 밈은 쓰지 않는다.
[말투] 소리 내어 읽었을 때 친구한테 말하듯 자연스럽게. 한 장면 문장은 완결된 한두 문장(문장을 장면 사이에서 끊지 않기). "~라는 해석이 많습니다" 같은 딱딱한 말 금지.
[구조: 장면 7개 안팎, 내레이션 합계 230~280자(약 30~35초). 280자를 넘기지 않는다(구독 멘트·끝인사는 따로 붙으니 세지 않음)]
- 1장면(훅, 2초): kind "object". 대상 물건이 바로 보이고 문장은 [대상 + 궁금증/반전]. 예: "콜라 페트병 바닥, 왜 꽃 모양일까요? 생수병은 평평한데요."
- 2장면: 상식 뒤집기·비교(versus 추천).
- 가운데: 원리·과정(process), 속 보기(explode), 디테일(zoom), 줄 세우기·몇 개 들어감(row), 쌓은 높이(scale), 숫자 하나(counter).
- [화면 = 말] 가장 중요. 그 장면 문장을 소리 끄고 화면만 봐도 알 수 있어야 한다. 문장에 나오는 물건·장소·동작을 그대로 보여준다.
  · "○○에 몇 개가 들어간다", "겹쳐서 쭉 넣는다", "한 줄에 몇 개"(예: 주차 칸의 카트, 냉장고 칸의 캔, 상자 속 계란) → row(zone에 장소 이름). 절대 scale(탑 쌓기) 아님.
  · scale은 문장이 진짜 "쌓으면 몇 층 높이"일 때만. counter는 숫자 자체가 주인공일 때만.
  · 물건이 바뀌면 모형도 바뀐다(막힌 통 얘기면 막힌 통 모형). 말에 없는 물건을 화면에 넣지 않는다.
- 중간 훅 한 번("근데 진짜 재밌는 건요" 같은 말, 매번 다르게). 반전은 남한테 말하고 싶은 한 문장.
- 끝에서 둘째 장면 끝에 구독 멘트 한 문장(cta_text에도 똑같이).
- 마지막 장면: kind "object", 다음 편 물건 + label "다음 편: ○○", 문장은 "다음 편, ○○." 20자 이내. 이 장면 모형은 다음 편 물건 하나만(예: 소주병만, 이번 편 물건과 섞지 않기), name도 그 물건 이름.
[장면 kind와 필드 - 이것만. 모든 장면에 "narration" 필수]
- object: {"label": "14자 이내", "callouts": ["10자 이내", ...최대 3개], "object": 모형}
- explode: {"label": "...", "object": 모형(부품 여러 개로 조립된 것), "callouts": ["부품 이름 8자 이내", ...최대 3개]}
- zoom: {"label": "...", "object": 모형, "zoom_at": [가로0~1, 세로0~1(0=위,1=바닥)], "detail": "12자 이내"}
- process: {"label": "...", "steps": [["단계 이름 8자 이내", 모형], ...2~3개]}
- scale: {"label": "...", "object": 모형(한 개), "stack": 화면에 쌓을 개수 5~14, "value": 실제 숫자, "unit": "개/장/톤 등", "ref": 비교 기준 모형(선택), "ref_label": "사람 키 등"}
- row: {"label": "...", "object": 모형, "count": 놓을 개수 3~20, "gap": 1이면 딱 붙여 한 줄, 0.25~0.5면 겹쳐 쏙 들어감, "unit": "대", "row_label": "철망 카트",
        "zone": "주차 한 칸"(선택, 바닥 칸 이름), "zone_m": [칸 실제 가로 m, 세로 m](예: 주차 한 칸 [2.5, 5.0]), "item_m": 물건 하나 실제 길이 m(예: 카트 1.0),
        "b": {"object": 비교 모형, "count": 개수, "gap": 1.05, "label": "막힌 카트"}(선택, 옆 칸에 비교)}
  · 개수는 실제 크기로 계산해서 말이 되는 숫자만(칸 세로 ÷ 물건 하나가 차지하는 길이). 화면도 그 실제 비율로 그려진다.
  · 나눠지는 얘기면 groups: {"kind":"row","object":잔,"unit":"잔","groups":[{"count":3,"label":"A"},{"count":3,"label":"B"},{"count":1.5,"label":"남은 잔"}]}. 반 개는 1.5처럼 소수로.
  · [화면 개수 = 말한 개수] 화면에 놓이는 개수·무리는 그 장면 문장의 숫자와 정확히 같아야 한다("둘이 세 잔씩, 한 잔 반 남음" → 3, 3, 1.5). 말에 없는 개수(예: 그냥 8잔)를 놓지 않는다.
- counter: {"label": "...", "value": 숫자, "unit": "...", "object": 모형}
- versus: {"label": "A vs B", "left": ["이름", 모형], "right": ["이름", 모형], "punch": "12자 이내"}
- move: {"label": "...", "object": 모형, "from": "출발", "to": "도착", "terrain": "land" 또는 "sea"}
[효과음] 배경음악 없이 물건 소리로 간다. 장면 전환의 작은 휙 소리는 자동. 그 장면 말과 딱 맞는 물건 소리가 있을 때만 "sfx": 이름 을 넣는다(카트 얘기면 rattle, 탄산이면 fizz). 목록: {SFX}. 한 편에 2~3번, 억지로 넣지 않기.
[모형 만들기 - 가장 중요]
- 모형은 두 가지 중 하나: (1) 기본 모형 {"prop": 이름, 옵션} — 목록: {CATALOG}
  (2) 도형 조립 {"name": "물건 이름(예: 마트 카트, 막힌 카트)", "parts": [부품, ...]} — name 꼭 넣기. 부품 종류:
    · box: {"shape":"box","pos":[x,y,z],"size":[가로,높이,깊이]}  (pos는 바닥 가운데)
    · cyl: {"shape":"cyl","pos":..,"size":[반지름,높이],"r_top":(선택)} 세운 원통·깔때기
    · cone / ball {"size":[반지름],"squash":(선택)} / disc {"size":[반지름,두께]}(z쪽을 보는 세운 원판)
    · rod: {"shape":"rod","pos":[시작점],"to":[끝점],"size":[굵기 반지름]} 어느 방향이든 막대 — 손잡이·다리·철사·빨대·누운 원통(굵게)
    · wirebox: {"shape":"wirebox","pos":..,"size":[가로,높이,깊이],"gap":살 간격(0.12~0.3)} 철망·바구니·선반·새장(뚜껑 없는 철사 상자)
    · wheel: {"shape":"wheel","pos":[바퀴가 땅에 닿는 점],"size":[반지름,두께],"axis":"x"|"z"} 바퀴
    · lathe: {"shape":"lathe","pos":[x,y,z],"profile":[[반지름,높이],...아래→위 6~10점],"bands":[{"y0":,"y1":,"color":}](선택, 라벨 띠)} 돌려 깎은 매끈한 몸통.
      둥근 물건(병·컵·캔·꽃병·전구·종이컵·항아리)은 cyl 여러 개를 쌓지 말고 lathe 하나로. 예) 소주병 profile [[0.34,0],[0.37,0.04],[0.37,1.25],[0.355,1.42],[0.27,1.62],[0.16,1.78],[0.13,1.9],[0.13,2.2]] + 라벨 band [0.35~0.95] + 뚜껑 cyl.
    공통: "color":"#RRGGBB"(실제 물건 색).
  · 단위: 물건 바닥 가운데가 [0,0,0], 위가 +y, 앞(카메라 쪽)이 +z. 전체 높이 1.5~3.
  · 가장 중요: 실루엣. 그 물건을 처음 보는 사람이 모양만 보고 이름을 맞힐 수 있게. 뚫린 물건(철망·의자 다리·손잡이)은 꽉 찬 box로 만들지 말고 rod·wirebox로.
  · 부품 8~25개. 알아볼 특징(손잡이·바퀴·뚜껑·테두리·버튼·띠)을 꼭 넣어 조금 자세하게. 부품끼리 실제로 맞닿게(공중에 뜬 부품 금지). 글자·로고 넣지 않기.
  · 예) 마트 카트: wirebox 바구니 + 다리 rod 4개 + 바닥 프레임 rod + 빨간 손잡이 rod + wheel 4개.
    머그컵: cyl 몸통(r_top로 살짝 넓게) + 손잡이는 rod 3개로 ㄷ자. 우산: cone 캐노피(납작하게) + rod 대 + 휜 손잡이 rod 2개.
    의자: box 좌판 + box 등판 + rod 다리 4개. 라면 봉지: box(얇고 넓게) + 가장자리 톱니는 작은 box 몇 개. 물건마다 그 물건만의 특징을 찾아 넣는다.
  · 같은 물건이 여러 장면에 나오면 parts를 똑같이 복사해서 쓴다.
  · 변형 모형: "만약 ~였다면", "막힌 통이면", "옛날 모양은"처럼 같은 물건의 다른 버전은 새로 만들지 말고 주인공 parts를 그대로 복사한 뒤 말에 나온 그 부분만 바꾼다.
    예) 막힌 카트 = 카트 parts 그대로(색도 그대로) + wirebox만 같은 pos·size·색의 box(벽이 꽉 막힘)로. 보는 사람이 "아 저 카트가 막히면 저렇구나" 하고 바로 비교되게.
  · 배경·소품도 말을 따라간다: 주차장 얘기면 zone, 물 얘기면 물(sfx splash), 먼지 얘기면 작은 회색 ball 몇 개.
  · label·callouts는 그 부분의 이름(2~8자, "바닥 철망", "손잡이"). 번호 붙이지 않기("1. 한 대" 금지). versus 양쪽 이름도 물건 이름.
  · callouts에 쓴 이름은 반드시 그 부품에도 "label"로 똑같이 단다. 예: callouts ["손잡이", "바퀴"] → 손잡이 rod에 "label":"손잡이", 바퀴 하나에 "label":"바퀴". 그래야 이름표가 그 부품을 정확히 가리킨다.
[글자 규칙]
- narration 속 숫자는 한글로(사 기압, 만 삼천 개). label·callouts·value 등 화면 글자는 아라비아 숫자.
- top_title: 두 줄 ["첫 줄 15자 이내(대상)", "둘째 줄 15자 이내(진짜 이유/반전)"]. yt_title은 두 줄을 이은 문장 + " #왜그럴까 #생활과학".
- punch_words 2~3개(내레이션에 그대로 나오는 말). pinned_comment: "📌 [고르기형 질문 + 이모지] [O·X나 숫자로 답하기] [다음 편 한 줄 + 👉]". 이모지는 이 목록에서만: 📌 👉 🤔 😮 😱 🔥 ✨ 💡 ❓ ❗ 👀 🙋 💰 🏆 ⭐ ❤
- source: 화면 아래 출처 한 줄(실제 기관·기업 공개 자료만, 모르면 null). references: 설명란 참고 자료(실제로 있는 것만, 모르면 빈 목록). next_title 14자 이내. description 2~3문장.
[사실성 - 가장 중요]
- 널리 확인되는 사실만. 숫자는 확실한 것만(모르면 숫자 장면을 빼라). 속설·도시전설은 속설이라고 말한다. 위험한 따라하기 유도 금지.
출력: JSON 하나만. 예시와 같은 형식("format": "mg", "era": 코너 이름)."""

REVIEW_GUIDE = """너는 감수자다(한국사면 역사 감수, 생활·과학이면 과학·통계 감수). 아래 쇼츠 대본의 사실 관계를 구글 검색으로 하나하나 확인해라(사료명, 연도, 숫자, 인물, 지명).
- 검색으로 확인되지 않는 주장은 빼라. 꼭 남겨야 하면 말하듯 자연스럽게 낮춰라(예: "~라서 그래요" → "~라서라고 해요"). "~라는 해석이 많습니다", "~라는 기록이 있습니다" 같은 딱딱한 문장은 쓰지 마라.
- 고친 문장은 소리 내어 읽었을 때 친구한테 말하듯 자연스러워야 한다. 문장이 장면 사이에서 어색하게 끊기지 않게(한 장면 = 완결된 한두 문장).
- [가장 중요: 원인이 진짜인가] 이 영상의 답("왜 그런지")이 진짜 그 원인 때문인지 검색으로 따져라. 각 문장이 따로따로 사실이어도 "A라서 B다"가 틀릴 수 있다.
  · 다른 원인으로도 똑같이 설명되면 틀린 인과다. 예: "카트가 겹쳐 들어가는 건 철망이라서" → 아님(앞이 좁은 바구니 모양 + 위로 열리는 뒷문 덕분, 플라스틱 카트도 겹쳐 들어감).
  · 비교 장면(versus·row의 b)의 차이는 그 차이가 정말 그 원인에서 나오는지 확인. 아니면 비교를 바꾸거나 빼라.
  · 숫자는 실제 크기·상식으로 계산해서 말이 되는지 확인(예: 주차 한 칸 2.5×5m에 물건 몇 개).
  · 화면에 놓이는 개수(row의 count·groups, counter의 value)가 그 장면 문장의 숫자와 정확히 같은지 확인하고 다르면 맞춰라.
  · 인과가 틀렸으면 문장만 고치지 말고 답 자체를 확인된 진짜 이유로 바꿔라(장면 구성도 거기에 맞게). 진짜 이유가 의외면 오히려 그게 반전이다.
- 틀렸거나 근거가 약한 서술을 고치고, 해석이 갈리는 부분은 표현을 완화해라.
- 형식 규칙(길이·장면 수·숫자 한글 표기)은 유지. 고치면서 문장을 늘리지 마라(내레이션 합계 280자 이내).
- 장면마다 "이 그림만 보고도 지금 나오는 말이 무슨 뜻인지 알겠는가?"를 확인해서, 아니면 image_prompt·motion을 말과 맞게 고쳐라.
- (모션그래픽 대본이면) kind·value·items·marks·callouts 등 화면에 뜨는 숫자와 연도도 하나하나 검색으로 확인하고, 틀리면 고치거나 그 숫자를 빼고 object 장면으로 바꿔라. 필드 구조는 그대로 유지.
출력: 고친 대본 JSON 하나만. 맨 끝에 "review_notes" 필드(고친 점 요약, 한국어)를 추가."""


def parse_json(text):
    """LLM이 준 JSON을 최대한 살려서 읽는다(코드블록·주석·끝 쉼표·숫자 앞 + 등)."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("JSON 없음: " + text[:200])
    t = m.group(0)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    t = re.sub(r"(?m)^\s*//.*$", "", t)                 # 줄 주석
    t = re.sub(r"(?m)([,\]}\"\d])[ \t]+//[^\n]*$", r"\1", t)  # 줄 끝 주석
    t = re.sub(r",(\s*[}\]])", r"\1", t)               # 끝 쉼표
    t = re.sub(r"([\[,:]\s*)\+(\d)", r"\1\2", t)        # +1.2 → 1.2
    t = re.sub(r"([}\]\"\d])(\s*\n\s*)([\"{\[])", r"\1,\2\3", t)  # 줄바꿈에서 빠진 쉼표
    return json.loads(t)


def claude(system, user, max_tokens=4000, search=False):
    """대본용 LLM 호출. config의 llm_provider가 gemini면 Gemini, anthropic이면 Claude.
    search=True면 Gemini가 구글 검색으로 사실을 확인하면서 답한다(감수용)."""
    if CFG.get("llm_provider", "gemini") == "gemini":
        gen = {"maxOutputTokens": 40000}
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}], "generationConfig": gen}
        if search:
            body["tools"] = [{"google_search": {}}]
        else:
            gen["responseMimeType"] = "application/json"
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{CFG['gemini_text_model']}:generateContent",
            headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"},
            json=body, timeout=300)
        if search and r.status_code == 400:  # 검색 도구를 못 쓰는 경우 검색 없이
            return claude(system, user, max_tokens, search=False)
        r.raise_for_status()
        um = r.json().get("usageMetadata", {})
        pr = CFG["pricing"]
        LLM_USD[0] += um.get("promptTokenCount", 0) / 1e6 * pr["text_usd_per_m_in"] + \
            (um.get("candidatesTokenCount", 0) + um.get("thoughtsTokenCount", 0)) / 1e6 * pr["text_usd_per_m_out"]
        cand = r.json()["candidates"][0]
        if search:  # 구글 검색 사용료도 비용에 넣음(검색어 1개당 약 $0.014)
            q = (cand.get("groundingMetadata") or {}).get("webSearchQueries") or []
            LLM_USD[0] += len(q) * CFG["pricing"].get("search_usd_per_query", 0.014)
        text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
        try:
            return parse_json(text)
        except Exception as e:
            _try = getattr(claude, "_try", 0)
            print(f"  JSON 깨짐({cand.get('finishReason')}): {e} → 다시 요청 ({_try + 1}/3)")
            if _try >= 2:
                raise
            claude._try = _try + 1
            try:
                return claude(system, user + "\n\n(주의: 올바른 JSON 하나만, 쉼표·따옴표 빠짐없이, 주석 없이. 너무 길면 parts 개수를 줄여라.)",
                              max_tokens, search)
            finally:
                claude._try = _try
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                 "anthropic-version": "2023-06-01", "content-type": "application/json"},
        json={"model": CFG["llm_model"], "max_tokens": max_tokens, "system": system,
              "messages": [{"role": "user", "content": user}]},
        timeout=300)
    r.raise_for_status()
    text = "".join(b.get("text", "") for b in r.json()["content"])
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise RuntimeError("JSON 없음: " + text[:300])
    return json.loads(m.group(0))


TOPICS = ROOT / "topics_lab.json"
LAB = CFG.get("channel") == "lab"
CORNERS = ["물건 해부", "숫자로 보면", "물건 해부", "가격의 비밀", "물건 해부", "만약에"]


def all_episodes():
    if LAB:
        return [tuple(e) for e in json.loads(TOPICS.read_text(encoding="utf-8"))] if TOPICS.exists() else []
    eps = list(EPISODES)
    if EXTRA.exists():
        eps += [tuple(e) for e in json.loads(EXTRA.read_text(encoding="utf-8"))]
    return eps


def extend_lab():
    """왜그런지 연구소: 주제 30개씩 새로 뽑아 붙임(겹치지 않게, 코너 섞어서)"""
    eps = all_episodes()
    done = "\n".join(f"- {e[1]}" for e in eps[-200:])
    out = claude(
        "너는 유튜브 쇼츠 '왜그런지 연구소' 기획자다. 일상 속 물건·숫자·가격·만약에에서 '와 그래서 그랬구나' 싶은 주제를 고른다. "
        "사람보다 물건이 주인공인 주제, 한국 시청자가 매일 보는 것(편의점·지하철·아파트·스마트폰·음식·가전·교통), 요즘 화제와 닿는 것을 우선. "
        "널리 확인되는 사실로 답할 수 있는 것만. 공포 조장·위험 행동·의학 조언·특정 기업 비방은 빼라.",
        f"이미 만든 주제(겹치면 안 됨):\n{done or '(없음)'}\n\n새 주제 30개. 코너 비율: 물건 해부 15, 숫자로 보면 6, 가격의 비밀 5, 만약에 4. "
        "섞인 순서로(같은 코너가 3번 연속 안 되게). 주제는 질문형 25자 이내(예: '페트병 바닥이 꽃 모양인 이유'). "
        '출력: {"items": [["코너", "주제", "훅 방향 한 줄"], ...]} JSON만.')
    TOPICS.write_text(json.dumps(eps + [tuple(x) for x in out["items"]], ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"주제 {len(out['items'])}개 추가 (총 {len(eps) + len(out['items'])}개)")
    return True


def extend_outline():
    """순서표가 끝나가면 다음 시대 주제 15개를 제안받아 붙인다."""
    if LAB:
        return extend_lab()
    eps = all_episodes()
    done_eras = []
    for e in eps:
        if e[0] not in done_eras:
            done_eras.append(e[0])
    nxt = next((era for era in NEXT_ERAS if era not in done_eras), None)
    last_era = eps[-1][0]
    target = last_era if last_era in NEXT_ERAS and sum(1 for e in eps if e[0] == last_era) < 12 else nxt
    if target is None:
        print("NEXT_ERAS를 모두 썼어요. episodes.py에 시대를 더 넣어주세요.")
        return False
    recent = "\n".join(f"- {e[0]} / {e[1]}" for e in eps[-20:])
    out = claude(
        "너는 한국사 쇼츠 시리즈 기획자다. 시간 순서대로, 한 편에 한 가지 '와, 이런 게 있었어?' 싶은 의외의 사실을 다룬다. "
        "교과서 단골(왕 업적 나열, 누구나 아는 전투)은 피하고 생활사·기묘한 기록·발굴 뒷이야기·숫자로 놀라운 사실·통념 뒤집기를 고른다. "
        "실록·삼국사기·중국 사서 등 사료나 발굴로 확인되는 것만. 해석이 갈리는 건 훅 방향에 '해석'이라고 적는다.",
        f"지금까지 마지막 20편:\n{recent}\n\n'{target}' 시대 주제 15개를 시간 순서로 제안해. "
        '출력: {"items": [["시대", "주제(20자 이내)", "훅 방향"], ...]} JSON만.')
    extra = json.loads(EXTRA.read_text(encoding="utf-8")) if EXTRA.exists() else []
    extra += out["items"]
    EXTRA.write_text(json.dumps(extra, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"순서표에 '{target}' {len(out['items'])}편 추가")
    return True


CHECK_GUIDE = """너는 로우폴리 3D 모형 감독이다. 그림은 아래 parts JSON을 두 각도에서 그린 것이다.
이 모형이 "{name}"(으)로 한눈에 보이는지 엄격하게 판단하고, 아니면 parts를 고쳐라.
- ok는 그 물건 실제 사진 옆에 두어도 같은 물건으로 바로 보일 때만. 막대 굵기가 굵어 뭉툭하거나, 비율이 이상하거나, 부품이 엉성하게 붙어 있으면 false.
- 실루엣이 그 물건다운가? 비율(높이·폭·깊이)이 맞나? 뜬 부품·묻힌 부품은 없나? 뚫린 구조는 rod·wirebox로 표현했나?
- 이름이 "막힌 ○○", "만약 ○○라면"처럼 변형이면 원래 물건 구조는 그대로 두고 말한 부분만 다른지 확인해라(전혀 다른 물건이 되면 안 됨).
- 그 물건을 알아보게 하는 특징(손잡이, 바퀴, 뚜껑, 다리, 테두리, 버튼, 무늬 띠 등)을 2~3개 더 넣어 조금 더 자세하게.
- 쓸 수 있는 shape: box, cyl(r_top), cone, ball(squash), disc, rod(pos→to, size=[반지름]), wirebox(size=[가로,높이,깊이], gap), wheel(size=[반지름,두께], axis), lathe(profile=[[반지름,높이],...], bands=[{y0,y1,color}]).
- 둥근 물건(병·컵·캔 등)을 cyl·cone 여러 개로 쌓아 계단처럼 보이면 lathe 하나로 바꿔라(어깨·목이 매끈하게).
- 바닥 가운데 [0,0,0], 위 +y, 앞 +z. 전체 높이 1.5~3. 부품 8~25개. 색은 실제 물건 색. 글자 없음.
- 그림 속 주황 점·노란 글자는 부품의 "label"(영상에서 이름표가 가리킬 자리)이다. 글자와 다른 부품에 붙어 있으면(예: "손잡이"가 바구니에) label을 맞는 부품으로 옮겨라. label은 지우지 말고 유지.
출력: JSON 하나 {"ok": true/false, "why": "짧게", "parts": [...고친(또는 그대로) 부품...]}"""


def gemini_vision(system, text, png):
    import base64
    model = CFG.get("model_check_model") or CFG["gemini_text_model"]
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": "image/png", "data": base64.b64encode(png).decode()}},
                                                     {"text": text}]}],
            "generationConfig": {"maxOutputTokens": 30000, "responseMimeType": "application/json",
                                 "thinkingConfig": {"thinkingLevel": CFG.get("model_check_thinking", "high")}}}
    import time
    for k in range(4):  # 동시에 보내다 한도(429)나 서버 오류에 걸리면 잠깐 쉬고 다시
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"},
                          json=body, timeout=300)
        if r.status_code == 400 and "thinking" in r.text.lower() and "thinkingConfig" in body["generationConfig"]:
            body["generationConfig"].pop("thinkingConfig"); continue  # 이 모델이 설정을 모르면 빼고 다시
        if r.status_code not in (429, 500, 502, 503, 504):
            break
        time.sleep(10 * (k + 1))
    r.raise_for_status()
    um = r.json().get("usageMetadata", {}); pr = CFG["pricing"]
    LLM_USD[0] += um.get("promptTokenCount", 0) / 1e6 * pr["text_usd_per_m_in"] + \
        (um.get("candidatesTokenCount", 0) + um.get("thoughtsTokenCount", 0)) / 1e6 * pr["text_usd_per_m_out"]
    cand = r.json()["candidates"][0]
    return parse_json("".join(p.get("text", "") for p in cand.get("content", {}).get("parts", [])))


def check_models(script, topic, rounds=2, max_objects=3):
    """대본 속 조립 모형을 실제로 그려 보고, AI가 그림을 보며 물건처럼 보이게 고친다."""
    if not CFG.get("model_check", True):
        return
    import preview
    found = {}

    def walk(o, name):
        if isinstance(o, dict):
            nm = o.get("label") or name
            if isinstance(o.get("parts"), list) and not o.get("_checked"):
                key = json.dumps(o["parts"], sort_keys=True)
                found.setdefault(key, [o.get("name") or nm, []])[1].append(o)
            for v in o.values():
                walk(v, nm)
        elif isinstance(o, list):
            if len(o) == 2 and isinstance(o[0], str) and isinstance(o[1], dict):
                walk(o[1], o[0]); return
            for v in o:
                walk(v, name)
    walk(script.get("scenes", []), topic)
    items = sorted(found.items(), key=lambda kv: -len(kv[1][1]))[:max_objects]
    hero = None  # 첫 장면 주인공 모형: 변형("막힌 ○○")을 확인할 때 원본으로 같이 보여줌
    try:
        o0 = script["scenes"][0].get("object")
        if isinstance(o0, dict) and isinstance(o0.get("parts"), list):
            hero = (o0.get("name") or "주인공", json.dumps(o0["parts"], ensure_ascii=False))
    except Exception:
        pass

    def fix(item):  # 물건 하나 확인(물건끼리는 동시에 → 시간 절약)
        key, (name, holders) = item
        import props as _P
        parts = _P.snap_parts(holders[0]["parts"])  # 떠 있는 부품은 코드로 먼저 붙임(공짜)
        for rnd in range(rounds):
            try:
                png = preview.png_bytes({"parts": parts})
                ref = ""
                if hero and hero[0] != name and json.dumps(parts, ensure_ascii=False) != hero[1]:
                    ref = (f"\n\n참고 - 이번 편 원래 물건 '{hero[0]}'의 parts(이 모형이 그 변형이면 색·재질·구조를 이것과 맞추고 말한 부분만 다르게):\n{hero[1]}")
                res = gemini_vision(CHECK_GUIDE.replace("{name}", f"{name} (주제: {topic})"),
                                    "parts JSON:\n" + json.dumps(parts, ensure_ascii=False) + ref, png)
            except Exception as e:
                print(f"  모형 확인 건너뜀({name}): {e}")
                break
            if isinstance(res.get("parts"), list) and res["parts"]:
                parts = _P.snap_parts(res["parts"])
            print(f"  모형 확인 {name} {rnd + 1}차: {'OK' if res.get('ok') else '수정'} — {str(res.get('why', ''))[:60]}")
            if res.get("ok"):
                break
        return holders, parts

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as ex:
        for holders, parts in ex.map(fix, items):
            for h in holders:
                h["parts"][:] = list(parts)  # 같은 목록을 고쳐 씀(감수 쪽 자리표시와 연결돼 있음)


# ── 모형 보관함: 한 번 확인한 모형은 저장해 두고 다음 편부터 그대로 씀(시간·비용 절약, 같은 물건은 늘 같은 모양) ──
MODELS = ROOT / "models_lib"


def _mkey(name):
    return re.sub(r"[^0-9A-Za-z가-힣]", "", str(name or ""))[:40]


LIB_VERSION = 2  # 모형 기준이 바뀌면 올림 → 예전 모형은 안 씀


def _lib_ok(f):
    try:
        return json.loads(f.read_text(encoding="utf-8")).get("v", 1) >= LIB_VERSION
    except Exception:
        return False


def lib_names():
    return sorted(p.stem for p in MODELS.glob("*.json") if _lib_ok(p)) if MODELS.exists() else []


def lib_resolve(script):
    """대본 속 {"model": "이름"} → 보관함의 parts로 채움(확인 끝난 모형이라 다시 확인 안 함)"""
    def walk(o):
        if isinstance(o, dict):
            if o.get("model") and not o.get("parts"):
                f = MODELS / f"{_mkey(o['model'])}.json"
                if f.exists() and _lib_ok(f):
                    o["parts"] = json.loads(f.read_text(encoding="utf-8"))["parts"]
                    o["name"] = o.get("name") or o["model"]
                    o["_checked"] = True
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(script)


def lib_save(script):
    MODELS.mkdir(exist_ok=True)

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("parts"), list) and o.get("name") and not o.get("_checked"):
                f = MODELS / f"{_mkey(o['name'])}.json"
                if _mkey(o["name"]) and not (f.exists() and _lib_ok(f)):
                    f.write_text(json.dumps({"name": o["name"], "v": LIB_VERSION, "parts": o["parts"]}, ensure_ascii=False), encoding="utf-8")
            o.pop("_checked", None)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(script)


def strip_parts(script):
    """감수(사실 확인)에는 모형 좌표가 필요 없음 → 빼고 보내서 입력·출력을 크게 줄임. 나중에 다시 끼움"""
    store = []

    def walk(o):
        if isinstance(o, dict):
            out = {}
            for k, v in o.items():
                if k == "parts" and isinstance(v, list):
                    store.append(v); out[k] = f"@M{len(store) - 1}"
                else:
                    out[k] = walk(v)
            return out
        if isinstance(o, list):
            return [walk(v) for v in o]
        return o
    return walk(script), store


def restore_parts(reviewed, draft, store):
    def walk(o):
        if isinstance(o, dict):
            for k, v in list(o.items()):
                if isinstance(v, str) and re.fullmatch(r"@M\d+", v):
                    i = int(v[2:])
                    o[k] = store[i] if i < len(store) else []
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(reviewed)
    # 감수가 모형 칸을 지웠거나 장면 구조를 바꿨으면 초안 것을 그대로 가져옴
    ds, rs = draft.get("scenes", []), reviewed.get("scenes", [])
    for i, sc in enumerate(rs):
        if i < len(ds) and sc.get("kind") == ds[i].get("kind"):
            for key in ("object", "left", "right", "steps", "b", "ref"):
                if key in ds[i] and json.dumps(sc.get(key), ensure_ascii=False).count("parts") < json.dumps(ds[i][key], ensure_ascii=False).count("parts"):
                    sc[key] = ds[i][key]
    return reviewed


END_RE = re.compile(r"[.?!…]|[요다죠까네]\s*$")


def keep_sentences(script):
    """장면 문장이 중간에서 끊기면(문장 끝 없이 끝나면) 다음 장면에서 그 문장 끝까지 당겨와서
    한 장면 = 완결된 문장이 되게. 목소리·자막 호흡이 장면 경계에서 어색하게 끊기지 않음"""
    sc = script.get("scenes", [])
    i = 0
    while i < len(sc) - 1:
        a = str(sc[i].get("narration", "")).strip()
        if not a or END_RE.search(a[-2:] if len(a) > 1 else a):
            i += 1; continue
        b = str(sc[i + 1].get("narration", "")).strip()
        m = re.search(r"[.?!…](\s|$)", b)
        if not m:
            i += 1; continue
        head, rest = b[: m.end()].strip(), b[m.end():].strip()
        sc[i]["narration"] = a + " " + head
        if rest:
            sc[i + 1]["narration"] = rest
            i += 1
        elif i + 1 < len(sc) - 1 and len(sc) > 5:  # 다음 장면 말이 통째로 넘어왔으면 그 장면은 합침(마지막 장면은 유지)
            del sc[i + 1]
        else:
            sc[i]["narration"], sc[i + 1]["narration"] = a, b
            i += 1
    return script


def trim_length(script, limit=290):
    """내레이션이 너무 길면(쇼츠는 짧을수록 끝까지 봄) 문장만 짧게 다듬는 작은 요청 한 번"""
    sc = script.get("scenes", [])
    total = sum(len(str(x.get("narration", ""))) for x in sc)
    if total <= limit:
        return script
    try:
        res = claude("너는 쇼츠 대본 편집자다. 뜻·사실·순서·말투는 그대로 두고 문장만 짧게 줄여라. 장면 개수와 순서는 절대 바꾸지 마라. 숫자는 한글 그대로. 각 장면은 완결된 문장.",
                     json.dumps({"목표_합계_글자수": limit - 30, "narrations": [x.get("narration", "") for x in sc]}, ensure_ascii=False)
                     + '\n출력: {"narrations": [...같은 개수...]}', 2000)
        new = res.get("narrations")
        if isinstance(new, list) and len(new) == len(sc) and all(isinstance(v, str) and v.strip() for v in new):
            for x, v in zip(sc, new):
                x["narration"] = v.strip()
            print(f"  길이 줄임: {total}자 → {sum(len(v) for v in new)}자")
    except Exception as e:
        print("  길이 줄이기 건너뜀:", e)
    return script


def write_one(n):
    eps = all_episodes()
    era, topic, angle = eps[n - 1]
    nxt = eps[n][1] if n < len(eps) else "다음 이야기"
    MG = CFG.get("format") == "mg"
    if LAB:
        example = (ROOT / "lab_example.json").read_text(encoding="utf-8")
    elif MG:
        example = (ROOT / "mg_example.json").read_text(encoding="utf-8")
    else:
        example = (SCRIPTS / "ep001.json").read_text(encoding="utf-8")
    prev = [json.loads((SCRIPTS / f"ep{k:03d}.json").read_text(encoding="utf-8"))["yt_title"]
            for k in range(max(1, n - 3), n) if (SCRIPTS / f"ep{k:03d}.json").exists()]
    LLM_USD[0] = 0.0
    prev_teaser = ""
    pf = SCRIPTS / f"ep{n - 1:03d}.json"
    if pf.exists():
        prev_teaser = json.loads(pf.read_text(encoding="utf-8"))["scenes"][-1]["narration"]
    import props as _PR
    import sfx as _SFX
    guide = STYLE_GUIDE_LAB.replace("{CATALOG}", _PR.CATALOG).replace("{SFX}", _SFX.NAMES) if LAB else (STYLE_GUIDE_MG if MG else STYLE_GUIDE)
    names = lib_names()
    lib_line = (f"\n저장된 모형(이미 확인 끝남): {names[:300]}\n목록에 있는 물건은 parts 대신 {{\"model\": \"이름\"}} 한 줄로 쓴다(변형이 필요하면 새로 parts로)."
                if names and LAB else "")
    draft = claude(guide,
                   f"예시 대본:\n{example}\n\n"
                   f"이번 편: {n}편 / {'코너' if LAB else '시대'}: {era} / 주제: {topic} / 훅 방향: {angle}\n"
                   f"직전 편 제목들: {prev}\n직전 편 마지막 예고(시청자에게 이미 약속한 내용, 이번 편이 반드시 이 내용이어야 함): {prev_teaser}\n"
                   f"다음 편 주제(예고용): {nxt}{lib_line}\n대본 JSON을 써줘. ep는 {n}.")
    if LAB:
        lib_resolve(draft)
    slim, store = strip_parts(draft)
    # 감수(구글 검색)와 모형 확인은 서로 상관없어서 동시에 돌림 → 시간 절약
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as ex:
        fut_rev = ex.submit(claude, REVIEW_GUIDE + "\n- \"@M숫자\" 값은 모형 자리표시다. 그대로 두어라.",
                            json.dumps(slim, ensure_ascii=False), 4000, CFG.get("fact_check_search", True))
        fut_chk = ex.submit(check_models, draft, topic) if LAB else None
        final = fut_rev.result()
        if fut_chk:
            fut_chk.result()
    final = restore_parts(final, draft, store)  # store는 draft와 같은 리스트라 확인·수정된 모형이 들어감
    keep_sentences(final)
    trim_length(final)
    keep_sentences(final)
    final["ep"], final["era"], final["reviewed"], final["topic"] = n, era, False, topic
    if LAB:
        lib_save(final)
    if MG:
        final["format"] = "mg"
    final["style_version"] = STYLE_VERSION
    final["script_cost_usd"] = round(LLM_USD[0], 4)
    (SCRIPTS / f"ep{n:03d}.json").write_text(json.dumps(final, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"ep{n:03d} 작성: {final['yt_title']}  ({final.get('review_notes', '')[:60]})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--upto", type=int)
    a = ap.parse_args()
    sf = ROOT / CFG.get("state_file", "state.json")
    state = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {"next_ep": 1}
    cap = CFG.get("credit_budget_krw")
    if cap and not a.upto and state.get("costs_total_krw", 0) + 1300 > cap * 0.9:
        print("충전액 한도에 가까워서 대본을 새로 쓰지 않아요.")
        return 0
    upto = a.upto or state["next_ep"] - 1 + CFG["scripts_ahead"]
    while len(all_episodes()) < upto + 1:
        if not extend_outline():
            break
    eps = all_episodes()
    for n in range(1, min(upto, len(eps)) + 1):
        f = SCRIPTS / f"ep{n:03d}.json"
        if f.exists():
            if n <= 2:
                continue
            old = json.loads(f.read_text(encoding="utf-8"))
            if old.get("reviewed"):
                continue  # 사람이 확인한 대본은 유지
            if old.get("topic") == eps[n - 1][1] and (old.get("style_version", 1) >= STYLE_VERSION or n < state["next_ep"]):
                continue  # 주제 그대로 + 최신 규칙(또는 이미 만든 편)이면 유지
            print(f"ep{n:03d}: 주제가 바뀌어 새로 씀")
        write_one(n)


if __name__ == "__main__":
    sys.exit(main())
