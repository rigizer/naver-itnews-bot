import logging
import time

import requests

# urllib3의 DEBUG, WARNING 로그에는 토큰이 포함된 요청 주소가 남을 수 있다.
logging.getLogger("urllib3").setLevel(logging.ERROR)

API_URL = "https://api.telegram.org"
TIMEOUT = (5, 10)
MAX_ATTEMPTS = 3


class TelegramError(Exception):
    pass


class TelegramBot:
    def __init__(self, token, chat_id, time_budget):
        self.token = token
        self.chat_id = chat_id
        self.deadline = time.monotonic() + time_budget
        self.wait_until = 0

    def send(self, message):
        for _ in range(MAX_ATTEMPTS):
            self._wait()
            status, body = self._post(message)

            if status == 200 and body.get("ok"):
                return
            if status != 429:
                break

            # 다음 메시지도 이 시각 전에는 보내지 않는다.
            retry_after = (body.get("parameters") or {}).get("retry_after", 1)
            self.wait_until = time.monotonic() + retry_after

        raise TelegramError(f"텔레그램 전송 실패 (HTTP {status}): {body.get('description', '')}")

    def _wait(self):
        delay = max(0, self.wait_until - time.monotonic())
        if time.monotonic() + delay + sum(TIMEOUT) > self.deadline:
            raise TelegramError("텔레그램 전송 실패: 남은 실행 시간이 부족합니다.")
        if delay:
            time.sleep(delay)

    def _post(self, message):
        # requests 예외에는 토큰이 포함된 주소가 들어 있으므로 예외 이름만 남기고,
        # 원래 예외가 연결되지 않도록 except 블록 밖에서 새로 발생시킨다.
        # 이미 전송됐을 수 있으므로 재시도하지 않는다.
        try:
            response = requests.post(
                f"{API_URL}/bot{self.token}/sendMessage",
                json={
                    "chat_id": self.chat_id,
                    "text": message,
                    "link_preview_options": {"is_disabled": True},
                },
                timeout=TIMEOUT,
            )
        except (requests.RequestException, ValueError) as e:
            error = type(e).__name__
        else:
            try:
                body = response.json()
            except ValueError:
                body = None
            return response.status_code, body if isinstance(body, dict) else {}

        raise TelegramError(f"텔레그램 접속 실패 ({error})")
