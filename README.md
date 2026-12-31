<div align="center">

# naver-itnews-bot

네이버 뉴스 IT/과학 섹션의 상위 기사를 매일 아침 텔레그램으로 보내는 봇

[![Daily news](https://github.com/rigizer/naver-itnews-bot/actions/workflows/daily.yml/badge.svg?branch=main)](https://github.com/rigizer/naver-itnews-bot/actions/workflows/daily.yml)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)

<p><img src="docs/images/telegram-example.svg" width="460" alt="텔레그램 채팅방에 기사 제목과 링크가 한 건씩 도착한 화면 예시"></p>

<sub>메시지 예시입니다. 기사 제목과 링크는 실제가 아닙니다.</sub>

</div>

매일 07:03(한국 시간)에 GitHub Actions가 기사를 최대 10건 가져와 제목과 링크를 한 건씩 보냅니다. 서버나 DB는 필요 없고, 저장소 시크릿 하나만 등록하면 됩니다.

[빠른 시작](#빠른-시작) · [로컬 실행](#로컬-실행) · [설정](#설정) · [문제 해결](#문제-해결) · [알려진 제약](#알려진-제약)

## 동작 방식

```mermaid
flowchart TD
    S["예약 실행<br/>매일 07:03 KST"] --> A["GitHub Actions"]
    M["수동 실행"] --> A
    A --> N["네이버 뉴스<br/>IT/과학 섹션"]
    N -->|"기사 최대 10건"| T["텔레그램 채팅방"]
    N -.->|"수집 실패"| E["오류 알림"]
    E -.-> T
```

- 섹션 페이지를 쓸 수 없으면 IT 일반 속보 목록에서 기사를 가져옵니다.
- 기사를 가져오지 못하면 같은 채팅방에 오류를 보내고 실행도 실패로 처리합니다. 네이버가 접근을 차단(403, 429)하면 재시도하지 않습니다.
- 일부 기사만 전송에 실패하면 나머지를 계속 보내고, 마지막에 실행을 실패로 처리합니다.
- 텔레그램이 요청 횟수를 제한(429)하면 안내받은 시간만큼 기다렸다가 다시 보냅니다. 중복 전송을 막기 위해 실패한 실행 전체를 자동으로 재시도하지는 않습니다.
- GitHub Actions 로그에서는 봇 토큰과 채팅 ID를 가립니다.

## 빠른 시작

### 1. 텔레그램 봇 준비

1. [@BotFather](https://t.me/BotFather)에서 `/newbot`으로 봇을 만들고 토큰을 받습니다.
2. 기사를 받을 채팅방에 봇을 초대합니다. 채널이라면 메시지를 올릴 수 있는 관리자로 추가하고, 1:1 대화라면 봇에게 먼저 말을 겁니다.
3. 채팅 ID를 확인합니다. 채팅방에 `/start`를 보낸 뒤 Bot API의 [getUpdates](https://core.telegram.org/bots/api#getupdates)를 호출하면 `chat.id`에서 볼 수 있습니다.

### 2. 시크릿 등록

저장소를 포크하고 Settings → Secrets and variables → Actions → **Secrets**에 `BOT_INFO`라는 이름으로 아래 형식의 JSON을 등록합니다.

```json
{"naverItNewsCrawlBot": {"token": "봇 토큰", "chatId": "채팅 ID"}}
```

### 3. 실행 확인

포크한 저장소는 Actions 탭에서 워크플로를 먼저 켜야 합니다. 그다음 **Daily news** → **Run workflow**에서 실행 방식을 고릅니다.

| 실행 방식 | 동작 |
| --- | --- |
| 확인만 (기본값) | 기사를 가져와 로그에만 출력 |
| 테스트 메시지 1건 | "메세지 테스트"만 전송 |
| 기사 10건 발송 | 매일 실행과 똑같이 전송 |

테스트 메시지가 도착하면 준비가 끝난 것입니다. 이후에는 매일 자동으로 실행됩니다.

## 로컬 실행

Python 3.14를 기준으로 합니다.

```bash
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

pytest                                      # 테스트
python src/lambda_function.py --dry-run     # 전송하지 않고 출력만
```

실제로 전송하려면 환경 변수를 설정합니다. 토큰은 입력받아서 셸 기록에 남기지 않습니다.

```bash
read -rs TELEGRAM_TOKEN && export TELEGRAM_TOKEN
export TELEGRAM_CHAT_ID=-1001234567890      # 자신의 채팅 ID로 변경

python src/lambda_function.py --test        # 테스트 메시지 하나만 전송
python src/lambda_function.py               # 뉴스 전송
```

## 설정

토큰과 채팅 ID는 위에서부터 차례로 찾습니다.

| 이름 | 설명 |
| --- | --- |
| `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID` | 환경 변수. 둘 다 있을 때만 사용 |
| `BOT_INFO` | [위 형식](#2-시크릿-등록)의 JSON. 형식이 잘못되면 다음으로 넘어가지 않고 실패 |
| SSM 파라미터 | [AWS Lambda](docs/lambda.md)에서만 사용 |

동작을 바꾸려면 파일을 직접 수정합니다.

| 항목 | 위치 | 기본값 |
| --- | --- | --- |
| 실행 시각 | [`daily.yml`](.github/workflows/daily.yml)의 `cron` (UTC 기준) | 07:03 KST |
| 최대 기사 수 | [`crawler.py`](src/crawler.py)의 `MAX_ARTICLES` | 10건 |
| 뉴스 섹션 | [`crawler.py`](src/crawler.py)의 `SECTION_URL`, `BREAKING_URL` | IT/과학, IT 일반 속보 |

`main`에 `src/`나 `daily.yml`을 바꿔 push하면 전송 없이 "확인만"으로 한 번 실행됩니다.

## 프로젝트 구조

```text
.
├── .github/workflows/
│   ├── daily.yml            매일 실행, 수동 실행
│   └── deploy.yml           테스트, Lambda 배포 (선택)
├── src/
│   ├── lambda_function.py   실행 진입점, 설정 읽기
│   ├── crawler.py           네이버 뉴스 수집
│   └── bot.py               텔레그램 전송
├── tests/                   테스트
├── docs/                    Lambda 문서, README 이미지
├── setup/bootstrap.yaml     AWS 최초 설정 (선택)
└── template.yaml            Lambda 구성 (선택)
```

AWS Lambda로도 실행할 수 있도록 구성해 두었지만 지금은 사용하지 않으며, 실제 AWS 계정에서는 아직 테스트하지 않았습니다. 설정 방법은 [AWS Lambda로 실행](docs/lambda.md)에 있습니다.

## 문제 해결

실패 원인은 Actions의 실행 로그에서 볼 수 있습니다.

| 증상 | 확인할 것 |
| --- | --- |
| `저장소 시크릿 BOT_INFO가 없습니다` | 시크릿 이름과 등록 위치. Variables가 아니라 **Secrets**에 등록해야 합니다. |
| `BOT_INFO 형식이 올바르지 않습니다` | JSON의 따옴표와 괄호, `naverItNewsCrawlBot`, `token`, `chatId` 이름 |
| `텔레그램 전송 실패 (HTTP 401)` 또는 `404` | 봇 토큰 |
| `텔레그램 전송 실패 (HTTP 400)` 또는 `403` | 채팅 ID, 봇이 채팅방에 있는지와 메시지를 보낼 권한이 있는지 |
| `네이버 뉴스 접근이 차단되었습니다` | 네이버가 요청을 거부한 것입니다. 반복해서 실행하지 말고 시간을 두고 확인하세요. |
| `사이트 파싱 구조가 변경되었습니다` | 네이버 뉴스 화면이 바뀐 것입니다. `crawler.py`를 수정해야 합니다. |
| 예약 시각에 실행되지 않음 | 워크플로가 켜져 있는지, 기본 브랜치가 `main`인지 |

## 알려진 제약

- **실행 지연:** GitHub 사정에 따라 예약 실행이 늦어지거나 드물게 건너뛰어질 수 있습니다.
- **60일 제한:** 공개 저장소는 60일 동안 활동이 없으면 예약 실행이 자동으로 꺼집니다. Actions 화면에서 다시 켤 수 있습니다.
- **같은 기사:** 보낸 기사를 기록하지 않으므로 다음 날 같은 기사가 다시 전송될 수 있습니다.
- **자동 수집:** 네이버 뉴스의 `robots.txt`는 자동 수집을 허용하지 않습니다(`User-agent: *`, `Disallow: /`). 이 봇을 운영할지는 각자 판단해야 합니다.
