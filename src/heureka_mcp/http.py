import re
from typing import Any, Literal

from curl_cffi import CurlError
from curl_cffi.requests import AsyncSession, Response
from curl_cffi.requests.exceptions import Timeout
from fastmcp.exceptions import ToolError

TIMEOUT_SECONDS = 30
# Finds <meta charset="..."> and the charset in <meta http-equiv="content-type">.
META_CHARSET = re.compile(
    rb"""<meta\s[^>]*?charset\s*=\s*["']?([\w-]+)""", re.IGNORECASE
)


def new_session() -> AsyncSession:
    # Some sites refuse an ordinary HTTP client, so the session looks like a browser.
    return AsyncSession(impersonate="chrome", timeout=TIMEOUT_SECONDS)


async def send(
    session: AsyncSession, method: Literal["GET", "POST"], url: str, **options: Any
) -> Response:
    """Send one request and return the response, whatever its status.

    The options go to session.request, for example params.
    """
    try:
        response = await session.request(method, url, **options)
    except Timeout as error:
        raise ToolError(f"No answer from {url} in time. Try again later.") from error
    except CurlError as error:
        # CurlError is the parent of RequestException. A malformed URL raises it bare.
        raise ToolError(
            f"The request to {url} failed ({type(error).__name__}: {error}). "
            "If you gave this URL, check it. Otherwise, try again later."
        ) from error
    response.encoding = _charset(response)
    return response


def check_status(response: Response) -> None:
    if not 200 <= response.status_code < 300:
        raise ToolError(
            f"{response.url} answered with HTTP {response.status_code}. "
            "Do not retry now."
        )


def _charset(response: Response) -> str:
    # curl_cffi reads only the header, but a page can declare its charset in <meta>
    # alone. The HTML Standard looks for it in the first 1024 bytes.
    label = response.charset_encoding
    if label is None:
        meta = META_CHARSET.search(response.content[:1024])
        label = meta[1].decode() if meta else "utf-8"
    try:
        # A decode, not codecs.lookup, also rejects codecs such as rot13.
        b"<".decode(label, "replace")
    except (LookupError, ValueError):
        return "utf-8"
    return label
