# 🎯 Grok 혜택 레이더 · Grok Benefit Radar

> 한국어 공고·이벤트·경품 공지를 **xAI Grok** 으로 구조화해서, "이거 응모할 가치가 있나?"를
> **가성비 점수** 하나로 정렬해 주는 CLI + 로컬 웹 UI.
>
> A CLI + local web UI that turns Korean give-away notices into structured JSON and
> ranks them by a transparent **value-for-effort score**, using the xAI Grok API.

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![No dependencies](https://img.shields.io/badge/deps-stdlib--only-brightgreen.svg)](#설치--install)

---

## 왜 만들었나 · Why

공공기관 공모전, 대기업 이벤트, 앱 신규가입 혜택, 경품 추첨 공지는 매일 쏟아지지만
실제로 읽어 보면 대부분 이렇게 생겼습니다.

- 경품은 큰데 당첨 인원이 3명 → 기대값이 낮다
- 상품권 1만원인데 SNS 팔로우 + 리포스트 + 앱 설치 + 본인인증이 필요하다
- 마감이 이미 지났다
- "AI 자동 응모 금지" 조항이 있어 자동화하면 오히려 위험하다

**혜택 레이더**는 공고문을 붙여 넣으면 주최·경품·마감일·참여 조건·SNS/로그인 필수 여부·
AI 자동응모 금지 여부·추첨 인원을 뽑아내고, **1인당 기대 가치 ÷ 참여 난이도**로 점수를 매겨
표로 정렬합니다. `XAI_API_KEY` 가 없어도 내장 파서와 샘플 데이터로 바로 체험할 수 있습니다.

---

## 주요 기능 · Features

| | 기능 | 설명 |
|---|---|---|
| 🧠 | **Grok 구조화 추출** | `https://api.x.ai/v1/chat/completions` (`grok-4`, `grok-3`, `grok-3-mini`) 로 비정형 공고문을 JSON 으로 변환 |
| 🛡 | **오프라인 폴백** | API 키가 없거나 호출이 실패해도 규칙 기반 한국어 파서로 항상 결과를 냄 |
| 📊 | **가성비 점수** | 1인당 경품 가치(로그 스케일) × 참여 난이도 계수. 계산 근거를 `score_breakdown` 에 그대로 노출 |
| 🇰🇷 | **한국어 특화 파싱** | `10만원`, `3,000,000원`, `12/18`, `2026년 12월 24일`, `총 1,000명 추첨` 등 |
| 🚩 | **리스크 플래그** | SNS 필수 / 로그인·앱 설치 필수 / **AI 자동응모 금지** / 마감 경과 |
| 🖥 | **CLI + 로컬 웹 UI** | 표·Markdown·JSON 출력, `python -m grok_benefit_radar --serve` 로 브라우저 UI |
| 📦 | **의존성 제로** | 표준 라이브러리만으로 동작 (`httpx`, `openai` 는 선택) |
| ✅ | **테스트** | 39개 단위 테스트, 네트워크·API 키 없이 실행 |

---

## 설치 · Install

Python 3.9 이상이면 됩니다.

```bash
git clone https://github.com/roka8854/grok-benefit-radar.git
cd grok-benefit-radar

# 방법 1) 설치해서 어디서나 명령으로
pip install -e .
grok-benefit-radar --demo

# 방법 2) 설치 없이 소스에서 바로
PYTHONPATH=src python3 -m grok_benefit_radar --demo
```

Grok API 로 실제 분석하려면 [xAI Console](https://console.x.ai) 에서 키를 발급받아 넣습니다.
(키가 없으면 자동으로 규칙 기반 파서로 동작하며, 그 사실을 경고로 알려 줍니다.)

```bash
export XAI_API_KEY="xai-..."
```

선택 의존성:

```bash
pip install -e ".[http]"     # httpx 로 커넥션 재사용
pip install -e ".[openai]"   # OpenAI SDK 의 base_url 을 api.x.ai 로 지정해 사용
```

---

## 사용법 · Usage

### 1) 내장 샘플로 바로 실행 (API 키 불필요)

```bash
python3 -m grok_benefit_radar --demo
```

```
┌───┬──────────────────────────────────────────┬─────────────────┬────────────────────────────┬───────────┬──────┬────────────┬──────┬──────┬────────┬────────┬──────┐
│ # │ 제목                                     │ 주최            │ 경품                       │  가치(원) │ 인원 │ 마감       │ 남은 │ SNS  │ 로그인 │ AI자동 │ 점수 │
├───┼──────────────────────────────────────────┼─────────────────┼────────────────────────────┼───────────┼──────┼────────────┼──────┼──────┼────────┼────────┼──────┤
│ 1 │ 2026 AI 아이디어 공모전 - 생활 속 인공…  │ 과학기술정보통… │ 대상 1인 300만원 상당 상…  │ 3,000,000 │   15 │ 2026-12-24 │ 17일 │  -   │  필수  │  금지  │ 78.6 │
│ 2 │ LG전자 구독 캠페인 - 사연 응모           │ LG전자          │ 1인 80만원 상당 가전 교환… │   800,000 │    5 │ 2026-12-18 │ 11일 │ 필수 │   -    │   -    │ 78.1 │
│ 3 │ 카카오뱅크 신규 고객 웰컴 이벤트         │ 카카오뱅크      │ 1인 5만원 카카오페이 포인… │    50,000 │1,000 │ 2026-12-31 │ 24일 │  -   │  필수  │   -    │ 25.3 │
│ … │ …                                        │ …               │ …                          │         … │    … │ …          │    … │  …   │   …    │   …    │    … │
│ 8 │ 서울시 따릉이 이용 인증 이벤트           │ 서울시설공단    │ 1인 2만원 모바일 문화상…   │    20,000 │  500 │ 2026-11-30 │ -7일 │ 필수 │  필수  │   -    │  0.0 │
└───┴──────────────────────────────────────────┴─────────────────┴────────────────────────────┴───────────┴──────┴────────────┴──────┴──────┴────────┴────────┴──────┘
[안내] 오프라인 모드: 규칙 기반 파서로 분석했습니다.
[모드] heuristic · 공고 8건
```

같은 실행의 전체 결과는 [`examples/sample_output.json`](examples/sample_output.json) 과
[`examples/sample_output.md`](examples/sample_output.md) 에 들어 있습니다.

### 2) 내 파일 분석 (Grok 사용)

```bash
# 텍스트 파일
python3 -m grok_benefit_radar notices.txt --model grok-4

# 표준입력
cat today_notices.txt | python3 -m grok_benefit_radar -

# JSON 으로 저장, 60점 이상만
python3 -m grok_benefit_radar notices.txt --format json -o report.json --min-score 60

# Grok 없이(오프라인) 빠르게
python3 -m grok_benefit_radar notices.txt --offline --format md
```

여러 공고는 빈 줄 두 개 또는 `---`, `===` 로 구분하면 됩니다.

```text
2026 AI 아이디어 공모전 - 생활 속 인공지능 활용
주최: 과학기술정보통신부
경품: 대상 1인 300만원 상당 상품권, 우수상 1인 100만원 상당 상품권
마감: 2026-12-24 18:00
참여 조건: 대한민국 국민 누구나, 개인 또는 3인 이하 팀, 본인인증 후 온라인 접수
총 15명 선정
https://example.go.kr/ai-idea-2026
---
이마트 겨울 감사 페스티벌
주최: 이마트
경품: 1인 50만원 상품권
마감: 2026-12-20
참여 조건: 이마트 앱 설치 및 로그인, 인스타그램 팔로우 후 해시태그 게시
총 10명 추첨
```

### 3) 로컬 웹 UI

```bash
python3 -m grok_benefit_radar --serve            # http://127.0.0.1:8765/
python3 -m grok_benefit_radar --serve --port 9000 --host 0.0.0.0
```

브라우저에서 공고문을 붙여 넣고 **분석**을 누르면 점수순 표가 나옵니다.
"샘플로 채우기" 버튼으로 내장 예제를 바로 볼 수 있습니다. 서버는 로컬(`127.0.0.1`)에만
바인딩되며, 입력한 본문을 디스크에 저장하지 않습니다.

### 4) 라이브러리로

```python
from grok_benefit_radar import analyze

text = open("notices.txt", encoding="utf-8").read()
result = analyze(text, model="grok-4")          # XAI_API_KEY 사용
for n in result.notices[:3]:
    print(n.score, n.title, n.deadline, n.prize_value_krw, n.winners)

# 키 없이 / 네트워크 없이
result = analyze(text, offline=True)
```

---

## 출력 스키마 · Output schema

```json
{
  "mode": "grok",
  "model": "grok-4",
  "count": 1,
  "warnings": [],
  "notices": [
    {
      "title": "2026 AI 아이디어 공모전 - 생활 속 인공지능 활용",
      "organizer": "과학기술정보통신부",
      "prize": "대상 1인 300만원 상당 상품권, 우수상 1인 100만원 상당 상품권",
      "prize_value_krw": 3000000,
      "winners": 15,
      "deadline": "2026-12-24",
      "days_left": 17,
      "expired": false,
      "conditions": ["대한민국 국민 누구나", "개인 또는 3인 이하 팀", "본인인증 후 온라인 접수"],
      "requires_sns": false,
      "requires_login": true,
      "ai_auto_entry_forbidden": true,
      "url": "https://example.go.kr/ai-idea-2026",
      "score": 78.6,
      "score_breakdown": {
        "per_winner_krw": 200000,
        "value_part": 88.4,
        "effort_multiplier": 0.89,
        "penalty": 0.11,
        "days_left": 17,
        "expired": false
      },
      "source": "heuristic",
      "raw_text": "…원문…"
    }
  ]
}
```

| 필드 | 의미 |
|---|---|
| `organizer` | 주최 기관/기업 |
| `prize`, `prize_value_krw` | 경품 설명과 1인 기준 원화 환산 가치 |
| `winners` | 당첨·선정 인원 (`null` = 미기재) |
| `deadline`, `days_left`, `expired` | 마감일(YYYY-MM-DD), 남은 일수, 마감 경과 여부 |
| `conditions` | 참여 조건 목록 |
| `requires_sns` | 팔로우·리포스트·해시태그 등 SNS 활동 필수 |
| `requires_login` | 회원가입·로그인·앱 설치·본인인증 필수 |
| `ai_auto_entry_forbidden` | "AI 자동응모/매크로 금지" 문구 존재 |
| `score`, `score_breakdown` | 가성비 점수와 계산 근거 |

---

## 가성비 점수 · Scoring

```text
per_winner = prize_value_krw / max(winners, 1)
value_part = 100 × log10(per_winner + 1) / log10(1,000,001)      # 0~100, 100만원 이상 포화

penalty = 0.08·requires_sns + 0.05·requires_login + 0.02·(조건 수 − 1)   # 최대 0.10
effort_multiplier = clip(1 − penalty, 0.5, 1.0)

score = round(value_part × effort_multiplier, 1)      # 마감 경과 시 0.0
```

이렇게 정한 이유:

- **1인당 가치**로 나눕니다. "총 500만원" 이라도 1,000명 추첨이면 1인당 5,000원입니다.
- **로그 스케일**을 씁니다. 1만원과 5만원의 차이는 크지만, 100만원과 300만원의 차이는 상대적으로 작습니다.
- **참여 난이도**는 곱셈으로 반영합니다. 조건이 많을수록 기대 효용이 줄어듭니다.
- **마감 경과는 0점**. 아무리 큰 상이라도 이미 끝났으면 가치는 없습니다.

`score_breakdown` 에 모든 중간값이 있으므로, 점수가 마음에 안 들면 공식을 고쳐 쓰면 됩니다.

---

## Grok API 연동 · Grok integration

```text
POST https://api.x.ai/v1/chat/completions
Authorization: Bearer $XAI_API_KEY
{
  "model": "grok-4",
  "temperature": 0,
  "messages": [
    {"role": "system", "content": "당신은 한국어 공고문을 구조화하는 데이터 추출기입니다…"},
    {"role": "user",   "content": "…JSON 스키마 + 공고 원문…"}
  ]
}
```

- 긴 입력은 공고 구분선 기준으로 약 9,000자씩 나눠 여러 번 호출하고 결과를 합칩니다.
- 응답은 코드펜스(```` ```json ````)·앞뒤 설명 문장이 섞여 와도 파싱합니다.
- 호출 실패(401·429·네트워크) 시 경고를 남기고 규칙 기반 파서로 자동 폴백합니다.

**OpenAI SDK 로 쓰고 싶다면** — xAI 는 OpenAI 호환 엔드포인트를 제공합니다.

```python
from openai import OpenAI
client = OpenAI(api_key="xai-...", base_url="https://api.x.ai/v1")
resp = client.chat.completions.create(model="grok-4", messages=[{"role": "user", "content": "..."}])
```

---

## 프로젝트 구조 · Layout

```
grok-benefit-radar/
├── src/grok_benefit_radar/
│   ├── __main__.py      # python -m grok_benefit_radar
│   ├── cli.py           # argparse CLI
│   ├── engine.py        # Grok → 폴백 → 점수 파이프라인
│   ├── grok_client.py   # xAI chat-completions 클라이언트
│   ├── parser.py        # 규칙 기반 한국어 파서 (API 불필요)
│   ├── scoring.py       # 가성비 점수
│   ├── models.py        # BenefitNotice 데이터 모델
│   ├── render.py        # 표 / Markdown / JSON 출력
│   ├── web.py           # http.server 기반 로컬 웹 UI
│   └── demo.py          # 내장 샘플 로더
├── examples/
│   ├── sample_notices.txt
│   ├── sample_output.json
│   └── sample_output.md
└── tests/test_radar.py  # 39 tests, no network needed
```

---

## 테스트 · Tests

```bash
python3 -m unittest discover -s tests -v
```

```
Ran 39 tests in 0.02s
OK
```

Grok 클라이언트는 주입된 가짜 transport 로 테스트하므로 **API 키도 네트워크도 필요 없습니다.**

---

## 한계와 원칙 · Limitations & ethics

- 규칙 기반 파서는 **최선 노력(best-effort)** 입니다. 비문·이미지 공고·표 형태 공고는 Grok 쪽이 훨씬 정확합니다.
- `prize_value_krw` 는 텍스트에 적힌 금액 기준의 **추정치**입니다. 실제 시장 가치와 다를 수 있습니다.
- 점수는 **참고용 정렬 지표**입니다. 당첨 확률·개인 선호·세금(제세공과금)은 반영하지 않습니다.
- 이 도구는 **자동 응모를 하지 않습니다**. 공고에 "AI 자동 응모 금지" 가 있으면 플래그만 세웁니다.
  응모는 언제나 사람이 직접, 해당 공고의 약관에 따라 하세요.
- 스크래핑 기능은 없습니다. 공고문은 사용자가 직접 붙여 넣습니다.

## 라이선스 · License

MIT © 2026 Hyunwoo Song ([@roka8854](https://github.com/roka8854)) — [LICENSE](LICENSE)
