import sys
import traceback
from types import SimpleNamespace

import pytest
import requests

import lambda_function
from conftest import TOKEN
from crawler import CrawlError

OK = (200, {"ok": True})


@pytest.fixture
def context():
    return SimpleNamespace(get_remaining_time_in_millis=lambda: 180_000)


@pytest.fixture(autouse=True)
def config(monkeypatch):
    monkeypatch.setenv("TELEGRAM_TOKEN", TOKEN)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "-100")


@pytest.fixture
def section(fixture_html):
    return 200, fixture_html("section.html")


def test_handler_sends_articles(http, context, section):
    http.pages = [section]
    assert lambda_function.lambda_handler({}, context) == {"count": 2}
    assert http.messages == [
        "헤드라인 하나\r\nhttps://n.news.naver.com/mnews/article/001/0000000001",
        "최신 기사 & 둘\r\nhttps://n.news.naver.com/mnews/article/002/0000000001",
    ]


def test_handler_can_be_invoked_repeatedly(http, context, section):
    http.pages = [section] * 3
    for _ in range(3):
        assert lambda_function.lambda_handler({}, context) == {"count": 2}
    assert len(http.posts) == 6


@pytest.mark.parametrize(
    "pages, message",
    [
        ([(200, ""), (200, "")], "Error: 사이트 파싱 구조가 변경되었습니다."),
        ([(403,)], "Error: 네이버 뉴스 접근이 차단되었습니다. (HTTP 403)"),
    ],
)
def test_crawl_failure_is_reported_and_raised(http, context, pages, message):
    http.pages = pages
    with pytest.raises(CrawlError):
        lambda_function.lambda_handler({}, context)
    assert http.messages == [message]


def test_crawl_error_is_raised_when_alert_fails(http, context):
    http.pages = [(403,)]
    http.telegram = [(400, {"ok": False})]
    with pytest.raises(CrawlError):
        lambda_function.lambda_handler({}, context)


def test_partial_send_failure(http, context, section, caplog):
    http.pages = [section]
    http.telegram = [requests.ConnectionError(f"/bot{TOKEN}/sendMessage"), OK]
    with pytest.raises(RuntimeError, match="2건 중 1건") as info:
        lambda_function.lambda_handler({}, context)
    assert len(http.posts) == 2
    assert TOKEN not in "".join(traceback.format_exception(info.value))
    assert TOKEN not in caplog.text


def test_time_budget_excludes_config_loading(http, clock, section, monkeypatch):
    start = clock.now
    context = SimpleNamespace(
        get_remaining_time_in_millis=lambda: (180 - (clock.now - start)) * 1000
    )

    def slow_config():
        clock.now += 100
        return TOKEN, "-100"

    monkeypatch.setattr(lambda_function, "load_config", slow_config)
    http.pages = [section]
    http.telegram = [(429, {"ok": False, "parameters": {"retry_after": 70}})]
    with pytest.raises(RuntimeError, match="2건 중 2건"):
        lambda_function.lambda_handler({}, context)
    assert clock.sleeps == []


def test_dry_run_event_does_not_send(http, section, capsys, monkeypatch):
    monkeypatch.setattr(lambda_function, "load_config", lambda: pytest.fail("설정을 읽으면 안 된다."))
    http.pages = [section]
    lambda_function.lambda_handler({"dry_run": True}, None)
    assert http.posts == []
    assert "헤드라인 하나" in capsys.readouterr().out


def test_cli_dry_run(http, section, capsys, monkeypatch):
    monkeypatch.delenv("TELEGRAM_TOKEN")
    monkeypatch.setattr(sys, "argv", ["lambda_function.py", "--dry-run"])
    http.pages = [section]
    lambda_function.main()
    assert http.posts == []
    assert "헤드라인 하나" in capsys.readouterr().out


def test_cli_test_message(http, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["lambda_function.py", "--test"])
    lambda_function.main()
    assert http.messages == ["메세지 테스트"]
    assert http.gets == []


def fake_ssm(monkeypatch, result):
    calls = []

    def get_parameters(**kwargs):
        calls.append(kwargs)
        return result

    client = SimpleNamespace(get_parameters=get_parameters)
    monkeypatch.setitem(sys.modules, "boto3", SimpleNamespace(client=lambda name: client))
    monkeypatch.delenv("TELEGRAM_TOKEN")
    monkeypatch.delenv("TELEGRAM_CHAT_ID")
    return calls


def test_load_config_from_ssm(monkeypatch):
    calls = fake_ssm(monkeypatch, {
        "Parameters": [
            {"Name": "/naver-itnews-bot/chat-id", "Value": "-100"},
            {"Name": "/naver-itnews-bot/token", "Value": TOKEN + "\n"},
        ],
        "InvalidParameters": [],
    })
    assert lambda_function.load_config() == (TOKEN, "-100")
    assert calls == [{
        "Names": ["/naver-itnews-bot/token", "/naver-itnews-bot/chat-id"],
        "WithDecryption": True,
    }]


def test_load_config_missing_parameter(monkeypatch):
    fake_ssm(monkeypatch, {"Parameters": [], "InvalidParameters": ["/naver-itnews-bot/token"]})
    with pytest.raises(RuntimeError, match="/naver-itnews-bot/token"):
        lambda_function.load_config()
