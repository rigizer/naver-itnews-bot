import pytest
import requests

from crawler import (
    BREAKING_URL,
    SECTION_URL,
    Article,
    BlockedError,
    CrawlError,
    naver_itnews_crawl,
    parse,
)

EMPTY = (200, "<html><body></body></html>")


def test_parse_section(fixture_html):
    assert parse(fixture_html("section.html")) == [
        Article("헤드라인 하나", "https://n.news.naver.com/mnews/article/001/0000000001"),
        Article("최신 기사 & 둘", "https://n.news.naver.com/mnews/article/002/0000000001"),
    ]


def test_parse_falls_back_to_article_links(fixture_html):
    assert parse(fixture_html("changed_layout.html")) == [
        Article("첫 번째 기사", "https://n.news.naver.com/mnews/article/001/0000000001"),
        Article("두 번째 기사", "https://n.news.naver.com/article/002/0000000002?sid=105"),
    ]


def test_parse_ignores_hidden_items_in_fallback():
    html = """<li class="sa_item is_blind"><a class="sa_text_title"
        href="https://n.news.naver.com/mnews/article/001/0000000001">숨은 기사</a></li>"""
    assert parse(html) == []


def test_parse_excludes_hidden_and_comment_text():
    url = "https://n.news.naver.com/mnews/article/001/000000000"
    item = f"""<li class="sa_item"><a class="sa_text_title" href="{url}1">
        <span class="is_blind">동영상 기사</span>제목</a></li>"""
    hidden = f"""<div class="is_blind"><li class="sa_item">
        <a class="sa_text_title" href="{url}2">숨은 기사</a></li></div>"""
    assert parse(item + hidden) == [Article("제목", url + "1")]
    assert parse(f'<a href="{url}1"><!-- 주석 -->제목</a>') == [Article("제목", url + "1")]


@pytest.mark.parametrize("href", ["http://[broken", "http://example.test:{port}/"])
def test_parse_skips_invalid_links(href):
    url = "https://n.news.naver.com/mnews/article/001/0000000001"
    assert parse(f'<a href="{href}">링크</a><a href="{url}">제목</a>') == [Article("제목", url)]


def test_parse_skips_items_with_invalid_links():
    url = "https://n.news.naver.com/mnews/article/001/0000000001"
    html = "".join(
        f'<li class="sa_item"><a class="sa_text_title" href="{href}">제목</a></li>'
        for href in ("http://[broken", url)
    )
    assert parse(html) == [Article("제목", url)]


def test_parse_returns_at_most_ten():
    html = "".join(
        f'<li class="sa_item"><a class="sa_text_title" '
        f'href="https://n.news.naver.com/mnews/article/001/{i:010}">기사 {i}</a></li>'
        for i in range(12)
    )
    assert [a.title for a in parse(html)] == [f"기사 {i}" for i in range(10)]


def test_crawl_uses_section_page(http, fixture_html):
    http.pages = [(200, fixture_html("section.html"))]
    assert len(naver_itnews_crawl()) == 2
    url, kwargs = http.gets[0]
    assert url == SECTION_URL
    assert kwargs["timeout"] == 10


@pytest.mark.parametrize("first", [EMPTY, (404,)])
def test_crawl_falls_back_to_breaking_news(http, fixture_html, first):
    http.pages = [first, (200, fixture_html("section.html"))]
    assert len(naver_itnews_crawl()) == 2
    assert [url for url, _ in http.gets] == [SECTION_URL, BREAKING_URL]


@pytest.mark.parametrize("first", [(503,), requests.Timeout()])
def test_crawl_retries_transient_error_once(http, fixture_html, first):
    http.pages = [first, (200, fixture_html("section.html"))]
    assert len(naver_itnews_crawl()) == 2
    assert [url for url, _ in http.gets] == [SECTION_URL, SECTION_URL]


@pytest.mark.parametrize("status", [403, 429])
def test_crawl_stops_when_blocked(http, status):
    http.pages = [(status,)]
    with pytest.raises(BlockedError, match=str(status)):
        naver_itnews_crawl()
    assert len(http.gets) == 1


def test_crawl_reports_changed_structure(http):
    http.pages = [EMPTY, EMPTY]
    with pytest.raises(CrawlError, match="사이트 파싱 구조가 변경되었습니다."):
        naver_itnews_crawl()


def test_crawl_reports_http_error(http):
    http.pages = [(500,)] * 4
    with pytest.raises(CrawlError, match="HTTP 500"):
        naver_itnews_crawl()
    assert len(http.gets) == 4
