import argparse
import json
import logging
import os

from bot import TelegramBot, TelegramError
from crawler import naver_itnews_crawl

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

SSM_TOKEN = "/naver-itnews-bot/token"
SSM_CHAT_ID = "/naver-itnews-bot/chat-id"

LOCAL_TIME_BUDGET = 180
# 마지막 전송 후 결과를 정리할 여유 시간
TIME_MARGIN = 5


def parse_bot_info(text):
    # 값이 오류나 로그에 남지 않도록 원래 예외는 연결하지 않고 except 블록 밖에서 새로 발생시킨다.
    try:
        info = json.loads(text)["naverItNewsCrawlBot"]
        values = [info["token"], info["chatId"]]
    except (ValueError, KeyError, TypeError, RecursionError):
        values = []

    # chatId는 숫자로 적어도 된다.
    if values and type(values[1]) is int:
        values[1] = str(values[1])
    if values and all(isinstance(v, str) and v.strip() for v in values):
        return values[0].strip(), values[1].strip()

    raise RuntimeError(
        "BOT_INFO 형식이 올바르지 않습니다. naverItNewsCrawlBot의 token, chatId를 담은 JSON이어야 합니다."
    )


def mask_in_github_actions(*values):
    # JSON 시크릿은 전체 문자열만 가려지므로 토큰과 채팅 ID를 따로 등록한다.
    # 다른 로그보다 먼저 처리되도록 바로 flush한다.
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for value in values:
            value = value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            print(f"::add-mask::{value}", flush=True)


def config_from_env():
    """TELEGRAM_TOKEN과 TELEGRAM_CHAT_ID, BOT_INFO 순으로 찾고 없으면 None을 돌려준다."""
    config = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not all(config):
        bot_info = os.environ.get("BOT_INFO")
        if not bot_info:
            return None
        config = parse_bot_info(bot_info)

    mask_in_github_actions(*config)
    return config


def load_config():
    config = config_from_env()
    if config:
        return config

    import boto3  # Lambda 런타임에 포함되어 있다.

    result = boto3.client("ssm").get_parameters(
        Names=[SSM_TOKEN, SSM_CHAT_ID], WithDecryption=True
    )
    if result.get("InvalidParameters"):
        raise RuntimeError(f"SSM 파라미터가 없습니다: {', '.join(result['InvalidParameters'])}")

    values = {p["Name"]: p["Value"].strip() for p in result["Parameters"]}
    return values[SSM_TOKEN], values[SSM_CHAT_ID]


def run(send):
    try:
        articles = naver_itnews_crawl()
    except Exception as e:
        try:
            send(f"Error: {e}")
        except TelegramError as send_error:
            logger.error("오류 알림 전송 실패: %s", send_error)
        raise

    failed = 0
    for article in articles:
        try:
            send(article.title + "\r\n" + article.url)
        except TelegramError as e:
            logger.error("%s: %s", article.url, e)
            failed += 1

    if failed:
        raise RuntimeError(f"기사 {len(articles)}건 중 {failed}건을 전송하지 못했습니다.")

    logger.info("기사 %d건 처리 완료", len(articles))
    return {"count": len(articles)}


def lambda_handler(event, context):
    # {"dry_run": true}로 호출하면 전송하지 않고 로그에만 출력한다.
    if event and event.get("dry_run") is True:
        return run(print)

    # SSM 조회에 걸린 시간도 빠지도록 설정을 읽은 뒤에 남은 시간을 잰다.
    token, chat_id = load_config()
    time_budget = context.get_remaining_time_in_millis() / 1000 - TIME_MARGIN
    return run(TelegramBot(token, chat_id, time_budget).send)


def main():
    parser = argparse.ArgumentParser(description="네이버 IT/과학 뉴스를 텔레그램으로 전송합니다.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="전송하지 않고 출력만 합니다.")
    group.add_argument("--test", action="store_true", help="테스트 메시지 하나만 전송합니다.")
    args = parser.parse_args()
    logging.basicConfig()

    if args.dry_run:
        run(print)
        return

    try:
        config = config_from_env()
    except RuntimeError as e:
        parser.error(str(e))
    if not config:
        parser.error("TELEGRAM_TOKEN과 TELEGRAM_CHAT_ID 또는 BOT_INFO 환경 변수를 설정하세요.")

    bot = TelegramBot(*config, LOCAL_TIME_BUDGET)
    if args.test:
        bot.send("메세지 테스트")
    else:
        run(bot.send)


if __name__ == "__main__":
    main()
