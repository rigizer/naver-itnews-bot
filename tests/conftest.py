import json
from pathlib import Path

import pytest
import requests

import bot
import crawler

TOKEN = "123456:SECRET-TOKEN"


def make_response(status=200, body=b"", url="https://example.test/"):
    response = requests.Response()
    response.status_code = status
    response.url = url
    if isinstance(body, dict):
        body = json.dumps(body)
    response._content = body.encode() if isinstance(body, str) else body
    return response


class FakeHttp:
    """requests.get/post를 대신한다. 준비된 응답이 없으면 실패한다."""

    def __init__(self):
        self.pages = []
        self.telegram = []
        self.gets = []
        self.posts = []

    def get(self, url, **kwargs):
        self.gets.append((url, kwargs))
        return self._next(self.pages, url)

    def post(self, url, **kwargs):
        self.posts.append((url, kwargs))
        if not self.telegram:
            return make_response(200, {"ok": True})
        return self._next(self.telegram, url)

    @property
    def messages(self):
        return [kwargs["json"]["text"] for _, kwargs in self.posts]

    @staticmethod
    def _next(queue, url):
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return make_response(*item, url=url)


class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture(autouse=True)
def http(monkeypatch):
    fake = FakeHttp()
    monkeypatch.setattr(requests, "get", fake.get)
    monkeypatch.setattr(requests, "post", fake.post)
    return fake


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    fake = FakeClock()
    monkeypatch.setattr(bot, "time", fake)
    monkeypatch.setattr(crawler, "time", fake)
    return fake


@pytest.fixture
def fixture_html():
    return lambda name: (Path(__file__).parent / "fixtures" / name).read_bytes()
