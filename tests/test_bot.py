import logging
import threading
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests

import bot
from bot import TelegramBot, TelegramError
from conftest import TOKEN

real_post = requests.post


def too_many(retry_after):
    return 429, {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": retry_after}}


def test_send(http):
    TelegramBot(TOKEN, "-100", 60).send("제목\r\nhttps://example.test/")
    url, kwargs = http.posts[0]
    assert url == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert kwargs["json"] == {
        "chat_id": "-100",
        "text": "제목\r\nhttps://example.test/",
        "link_preview_options": {"is_disabled": True},
    }


def test_send_waits_for_retry_after(http, clock):
    http.telegram = [too_many(7), (200, {"ok": True})]
    TelegramBot(TOKEN, "-100", 60).send("안녕")
    assert clock.sleeps == [7]
    assert len(http.posts) == 2


def test_send_does_not_wait_beyond_time_budget(http, clock):
    http.telegram = [too_many(300)]
    telegram = TelegramBot(TOKEN, "-100", 60)
    for _ in range(2):
        with pytest.raises(TelegramError, match="실행 시간"):
            telegram.send("안녕")
    # 대기 시간이 끝나기 전에는 다음 메시지도 요청하지 않는다.
    assert len(http.posts) == 1
    assert clock.sleeps == []


def test_send_gives_up_after_repeated_429(http):
    http.telegram = [too_many(1)] * 3
    with pytest.raises(TelegramError, match="429"):
        TelegramBot(TOKEN, "-100", 60).send("안녕")


@pytest.mark.parametrize(
    "response", [(400, {"ok": False, "description": "chat not found"}), (502, "<html>"), (200, "[]")]
)
def test_send_failure(http, response):
    http.telegram = [response]
    with pytest.raises(TelegramError, match=str(response[0])):
        TelegramBot(TOKEN, "-100", 60).send("안녕")
    assert len(http.posts) == 1


def test_token_is_not_leaked(monkeypatch, caplog):
    # 실제 requests 예외를 만들기 위해 닫힌 로컬 포트로 접속한다.
    monkeypatch.setattr(requests, "post", real_post)
    monkeypatch.setattr(bot, "API_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    caplog.set_level(logging.DEBUG)

    with pytest.raises(TelegramError, match="ConnectionError") as info:
        TelegramBot(TOKEN, "-100", 60).send("안녕")

    assert info.value.__context__ is None
    assert info.value.__cause__ is None
    assert TOKEN not in "".join(traceback.format_exception(info.value))
    assert TOKEN not in caplog.text


def test_token_is_not_logged_on_malformed_response_header(monkeypatch, caplog):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.wfile.write(b'HTTP/1.0 200 OK\r\nbad header\r\n\r\n{"ok": true}')

        def log_message(self, *args):
            pass

    monkeypatch.setattr(requests, "post", real_post)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    caplog.set_level(logging.DEBUG)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.handle_request)
        thread.start()
        monkeypatch.setattr(bot, "API_URL", f"http://127.0.0.1:{server.server_port}")
        try:
            TelegramBot(TOKEN, "-100", 60).send("안녕")
        except TelegramError:
            pass
        thread.join()

    assert TOKEN not in caplog.text
