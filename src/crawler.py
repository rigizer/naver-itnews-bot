import logging
import re
import time
from typing import NamedTuple
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

SECTION_URL = "https://news.naver.com/section/105"
# 섹션 페이지를 쓸 수 없을 때 사용하는 IT 일반 속보 목록
BREAKING_URL = "https://news.naver.com/breakingnews/section/105/230"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36"
}

MAX_ARTICLES = 10

ARTICLE_URL = re.compile(
    r"^https?://n\.news\.naver\.com/(?:mnews/)?article/(\d{3})/(\d{10})/?(?:[?#]|$)",
    re.ASCII,
)


class Article(NamedTuple):
    title: str
    url: str


class CrawlError(Exception):
    pass


class BlockedError(CrawlError):
    pass


def fetch(url):
    # 일시적인 오류(접속 실패, 5xx)만 한 번 더 시도한다.
    for attempt in range(2):
        if attempt:
            time.sleep(1)

        try:
            response = requests.get(url, headers=HEADERS, timeout=10)
            response.raise_for_status()
            return response.content
        except requests.HTTPError as e:
            status = e.response.status_code
            if status in (403, 429):
                raise BlockedError(f"네이버 뉴스 접근이 차단되었습니다. (HTTP {status})") from e
            error = CrawlError(f"네이버 뉴스 요청에 실패했습니다. (HTTP {status})")
            if status < 500:
                break
        except requests.RequestException as e:
            error = CrawlError(f"네이버 뉴스 접속에 실패했습니다. ({type(e).__name__})")

    raise error


def visible_text(tag):
    # 화면에 보이지 않는 안내 문구(동영상 기사 등)는 제목으로 쓰지 않는다.
    texts = [s for s in tag.strings if not s.find_parent(class_="is_blind")]
    return " ".join("".join(texts).split())


def absolute_url(page_url, href):
    # 잘못된 주소는 ValueError가 난다. Python 3.16부터는 포트가 잘못된 주소도 해당한다.
    # 링크 하나 때문에 수집 전체가 실패하지 않도록 빈 주소로 바꿔 건너뛴다.
    try:
        return urljoin(page_url, href)
    except ValueError:
        return ""


def find_items(content, page_url):
    for item in content.select("li.sa_item:not(.is_blind)"):
        link = item.select_one("a.sa_text_title[href]")
        if link:
            title = link.select_one(".sa_text_strong") or link
            yield visible_text(title), absolute_url(page_url, link["href"])


def find_article_links(content, page_url):
    # 클래스 이름이 바뀐 경우를 대비해 기사 주소 형식만으로 찾는다.
    for link in content.select("a[href]"):
        url = absolute_url(page_url, link["href"])
        if ARTICLE_URL.match(url) and "comment" not in url:
            yield visible_text(link), url


def unique_articles(items):
    articles = {}
    for title, url in items:
        if not title or not url.startswith(("http://", "https://")):
            continue
        match = ARTICLE_URL.match(url)
        articles.setdefault(match.groups() if match else url, Article(title, url))
    return list(articles.values())[:MAX_ARTICLES]


def parse(html, page_url=SECTION_URL):
    content = BeautifulSoup(html, "html.parser")

    articles = unique_articles(find_items(content, page_url))
    if not articles:
        articles = unique_articles(find_article_links(content, page_url))
        if articles:
            logger.warning("기본 선택자로 기사를 찾지 못해 기사 주소로 찾았습니다: %s", page_url)

    return articles


def naver_itnews_crawl():
    first_error = None

    for url in (SECTION_URL, BREAKING_URL):
        try:
            articles = parse(fetch(url), url)
            if articles:
                return articles
            raise CrawlError("사이트 파싱 구조가 변경되었습니다.")
        except CrawlError as e:
            logger.warning("%s: %s", url, e)
            first_error = first_error or e
            if isinstance(e, BlockedError):
                break

    raise first_error
