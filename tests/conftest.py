from collections.abc import Callable
from typing import NamedTuple

import pytest
from curl_cffi.requests import Headers, Response

from heureka_mcp import http


class Request(NamedTuple):
    method: str
    url: str
    options: dict


class FakeSession:
    """Stands in for the network. A test sets the handler and reads what was sent."""

    def __init__(self):
        self.handler: Callable[[Request], Response] = lambda request: self.response()
        self.requests: list[Request] = []
        self.options: dict = {}

    @staticmethod
    def response(
        content: str | bytes = b"",
        status: int = 200,
        headers: dict[str, str] | None = None,
    ) -> Response:
        response = Response()
        response.status_code = status
        response.content = content.encode() if isinstance(content, str) else content
        response.headers = Headers(headers)
        return response

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def request(self, method, url, **options):
        request = Request(method, url, options)
        self.requests.append(request)
        response = self.handler(request)
        response.url = response.url or url
        return response


# autouse, so that a test cannot reach the network when it does not ask for the fake.
@pytest.fixture(autouse=True)
def network(monkeypatch):
    session = FakeSession()

    def open_session(**options):
        session.options = options
        return session

    # The session class is replaced, so that the options of new_session are testable.
    monkeypatch.setattr(http, "AsyncSession", open_session)
    return session
