# naver-itnews-bot

네이버 뉴스 IT/과학 섹션의 상위 기사 10건을 텔레그램으로 보내는 봇입니다.
GitHub Actions에서 매일 07:03(한국 시간)에 실행합니다. AWS Lambda로 실행하는 구성도 남아 있지만 지금은 사용하지 않습니다.

네이버 뉴스의 `robots.txt`는 자동 수집을 허용하지 않으며(`User-agent: *`, `Disallow: /`), 이 봇을 운영할지는 저장소 소유자가 판단합니다.

> **아직 확인하지 못한 것**
> - `setup/bootstrap.yaml`과 `template.yaml`의 IAM 정책은 실제 AWS 계정에서 테스트하지 않았습니다. 첫 배포에서 권한 오류가 나면 CloudFormation 이벤트를 보고 보완해야 합니다.
> - GitHub Actions의 테스트 작업은 정상 동작하지만, 배포 작업은 아직 실행해 보지 않았습니다.
> - 크롤러는 2026년 12월 31일에 실제 네이버 뉴스 페이지에서 dry-run으로 확인했습니다. AWS IP에서도 접속되는지는 확인하지 않았습니다.
> - 실제 텔레그램 전송은 아직 실행해 보지 않았습니다.

## GitHub Actions로 실행 (기본)

`.github/workflows/daily.yml`이 실행을 맡습니다.

### 시크릿 등록

Settings → Secrets and variables → Actions → **Secrets**에 `BOT_INFO`라는 이름으로 아래 형식의 JSON을 등록합니다.

```json
{"naverItNewsCrawlBot": {"token": "봇 토큰", "chatId": "채팅 ID"}}
```

### 직접 실행

Actions → **Daily news** → **Run workflow**에서 실행 방식을 고릅니다.

| 실행 방식 | 동작 |
| --- | --- |
| 확인만 (기본값) | 기사를 가져와 로그에만 출력 |
| 테스트 메시지 1건 | "메세지 테스트"만 전송 |
| 기사 10건 발송 | 매일 실행과 똑같이 전송 |

`main`에 `src/`나 이 워크플로를 바꿔 push하면 "확인만"으로 실행됩니다.

### 알아둘 점

- 예약 실행과 Run workflow 버튼은 워크플로 파일이 **기본 브랜치**에 있어야 동작합니다. 기본 브랜치는 `main`이어야 합니다.
- GitHub 사정에 따라 예약 실행이 늦어지거나 드물게 건너뛰어질 수 있습니다.
- 공개 저장소는 60일 동안 활동이 없으면 예약 실행이 자동으로 꺼집니다. Actions 화면에서 다시 켤 수 있습니다.
- Lambda 스케줄과 함께 켜면 기사가 두 번 전송되므로 하나만 사용하세요.

## 로컬 실행

```bash
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

pytest                                      # 테스트
python src/lambda_function.py --dry-run     # 전송하지 않고 출력만
```

실제로 전송하려면 환경 변수를 설정합니다. 토큰은 입력받아서 셸 기록에 남기지 않습니다.

```bash
read -rs TELEGRAM_TOKEN && export TELEGRAM_TOKEN
export TELEGRAM_CHAT_ID=-1001234567890

python src/lambda_function.py --test        # 테스트 메시지 하나만 전송
python src/lambda_function.py               # 뉴스 전송
```

설정은 다음 순서로 찾습니다.

1. `TELEGRAM_TOKEN`과 `TELEGRAM_CHAT_ID` (둘 다 있을 때)
2. `BOT_INFO` (형식이 잘못되면 다음으로 넘어가지 않고 실패)
3. SSM 파라미터 (Lambda에서만)

## AWS Lambda로 실행 (선택)

`main`에 push하면 GitHub Actions가 테스트 후 배포합니다. 아래 설정을 마치기 전에는 배포를 건너뜁니다. 기본 실행 시각은 매일 07:00(한국 시간)이고 스케줄은 꺼진 상태로 배포됩니다.

### AWS 최초 설정 (한 번만)

관리자 권한의 AWS CLI v2가 필요합니다. 리전은 모두 `ap-northeast-2` 기준이며, 터미널을 새로 열면 `export AWS_REGION=ap-northeast-2`를 다시 실행하세요.

#### 1. 배포용 역할과 버킷

```bash
export AWS_REGION=ap-northeast-2

aws cloudformation deploy \
  --stack-name deploy-naver-itnews-bot \
  --template-file setup/bootstrap.yaml \
  --capabilities CAPABILITY_IAM

aws cloudformation describe-stacks --stack-name deploy-naver-itnews-bot \
  --query 'Stacks[0].Outputs[].[Description,OutputValue]' --output table
```

- 계정에 GitHub OIDC 공급자(`token.actions.githubusercontent.com`)가 이미 있으면 `--parameter-overrides CreateOidcProvider=false`를 붙입니다.
- 저장소 이름을 바꾸거나 이전하면 GitHub OIDC의 `sub` 형식이 `repo:소유자@ID/저장소@ID:...`로 바뀝니다. 이때는 `--parameter-overrides GitHubRepository=소유자@ID/저장소@ID`로 다시 배포하세요.
- 스택 이름은 `naver-itnews-bot-`으로 시작하지 않게 하세요. 배포 역할이 자기 권한을 바꿀 수 있게 됩니다.

만들어지는 리소스는 다음과 같습니다.

| 리소스 | 용도 |
| --- | --- |
| OIDC 공급자 | 액세스 키 없이 GitHub Actions에서 AWS에 로그인 |
| GitHub 역할 | `repo:rigizer/naver-itnews-bot:ref:refs/heads/main`에서만 사용 가능. 스택 배포와 버킷 업로드만 허용 |
| CloudFormation 역할 | `naver-itnews-bot-*` 이름의 Lambda, 스케줄, 로그, IAM 역할 관리 |
| S3 버킷 | 배포 파일 보관 |

CloudFormation 역할은 IAM 역할을 만들 수 있어 권한이 큽니다. `main`에 push할 수 있는 사람은 사실상 이 권한을 갖는 셈이니 브랜치 보호를 설정하는 것이 좋습니다.

#### 2. 텔레그램 토큰과 채팅 ID

기본 KMS 키(`aws/ssm`)로 암호화해 저장합니다. 값은 `read`로 입력받으므로 셸 기록에 남지 않습니다.

```bash
read -rs TOKEN      # 토큰 입력 후 Enter
read -r CHAT_ID     # 채팅 ID 입력 후 Enter

printf %s "$TOKEN" | aws ssm put-parameter --name /naver-itnews-bot/token \
  --type SecureString --overwrite --value file:///dev/stdin
aws ssm put-parameter --name /naver-itnews-bot/chat-id \
  --type SecureString --overwrite --value="$CHAT_ID"

unset TOKEN CHAT_ID
```

#### 3. GitHub 저장소 변수

Settings → Secrets and variables → Actions → **Variables**에 등록합니다. `AWS_ROLE_ARN`이 없으면 배포를 건너뛰므로 마지막에 등록하세요.

| 변수 | 값 |
| --- | --- |
| `CFN_ROLE_ARN` | 1번 출력값 |
| `SAM_BUCKET` | 1번 출력값 |
| `SCHEDULE_STATE` | `DISABLED` (기본값) 또는 `ENABLED` |
| `AWS_REGION` | 다른 리전을 쓸 때만 (기본값 `ap-northeast-2`) |
| `AWS_ROLE_ARN` | 1번 출력값 |

등록 후 `main`에 push하거나 Actions의 "Test and deploy"를 `main`에서 직접 실행하면 배포됩니다. 실행 시각은 `template.yaml`의 `ScheduleExpression`에서 바꿉니다.

첫 배포가 실패해 스택이 `ROLLBACK_COMPLETE` 상태로 남으면 다시 배포할 수 없습니다. 원인을 고친 뒤 `aws cloudformation delete-stack --stack-name naver-itnews-bot`으로 지우고 다시 배포하세요.

### 기존 Lambda에서 옮기기

중복 전송을 막기 위해 새 스케줄은 꺼진 상태로 배포됩니다. GitHub Actions의 예약 실행도 함께 꺼야 합니다.

1. `SCHEDULE_STATE`를 `DISABLED`로 두고 배포합니다.
2. 새 함수를 전송 없이 실행해 기사가 제대로 나오는지 확인합니다.

   ```bash
   FUNCTION=$(aws cloudformation describe-stacks --stack-name naver-itnews-bot \
     --query "Stacks[0].Outputs[?OutputKey=='FunctionName'].OutputValue" --output text)

   aws lambda invoke --function-name "$FUNCTION" --cli-read-timeout 200 \
     --cli-binary-format raw-in-base64-out --payload '{"dry_run": true}' \
     --log-type Tail --query LogResult --output text /dev/null | base64 --decode
   ```

3. `--payload '{}'`로 바꿔 실제 전송을 확인합니다. dry-run은 SSM 설정을 읽지 않으므로 이 단계도 꼭 필요합니다.
4. 기존 함수의 스케줄(EventBridge 규칙 등)을 끕니다.
5. `SCHEDULE_STATE`를 `ENABLED`로 바꾸고 Actions에서 다시 배포합니다.
6. 며칠 문제없이 동작하면 기존 함수를 삭제합니다.

### 되돌리기

- **코드만**: 문제가 된 커밋을 `git revert`해서 `main`에 push합니다.
- **기존 함수로**: `SCHEDULE_STATE`를 `DISABLED`로 바꿔 다시 배포한 뒤 기존 스케줄을 켭니다. 급하면 EventBridge Scheduler 콘솔에서 먼저 끄세요. 단, 저장소 변수도 함께 바꾸지 않으면 이후 배포에서 다시 켜질 수 있습니다.

## 오류 처리

- 크롤링에 실패하면 같은 채팅방에 오류를 보내고 실행도 실패로 처리합니다. 네이버가 차단(403, 429)하면 재시도하지 않습니다.
- 일부 기사만 전송에 실패하면 나머지는 계속 보내고, 마지막에 실행을 실패로 처리합니다.
- 중복 전송을 막기 위해 실패한 실행을 자동으로 재시도하지 않습니다.
- 이전에 보낸 기사는 기록하지 않으므로, 다음 실행 때 같은 기사가 다시 전송될 수 있습니다.
