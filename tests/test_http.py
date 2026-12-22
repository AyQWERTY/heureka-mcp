import asyncio

import pytest
from curl_cffi import CurlError
from curl_cffi.requests.exceptions import DNSError, Timeout
from fastmcp.exceptions import ToolError

from heureka_mcp import http

URL = "https://site.invalid/"
CZECH = "žluťoučký kůň"


def send():
    async def run():
        async with http.new_session() as session:
            return await http.send(session, "GET", URL)

    return asyncio.run(run())


def test_session_looks_like_a_browser(network):
    send()

    assert network.options == {"impersonate": "chrome", "timeout": http.TIMEOUT_SECONDS}


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (Timeout("made-up timeout"), "No answer from https://site.invalid/"),
        (DNSError("made-up resolver failure"), "failed .*resolver failure"),
        (CurlError("made-up bad URL"), "failed .*bad URL"),
    ],
)
def test_failed_request(network, error, message):
    def handler(request):
        raise error

    network.handler = handler

    with pytest.raises(ToolError, match=message):
        send()


@pytest.mark.parametrize("status", [302, 404, 500])
def test_status_other_than_2xx(network, status):
    network.handler = lambda request: network.response(status=status)

    response = send()

    assert response.status_code == status
    with pytest.raises(ToolError, match=f"HTTP {status}"):
        http.check_status(response)


def test_status_2xx(network):
    network.handler = lambda request: network.response(status=204)

    http.check_status(send())


@pytest.mark.parametrize(
    ("content_type", "meta", "encoding"),
    [
        ("text/html", '<meta charset="windows-1250">', "windows-1250"),
        (
            "text/html",
            '<meta http-equiv="Content-Type" content="text/html; charset=iso-8859-2">',
            "iso-8859-2",
        ),
        ("text/html; charset=windows-1250", '<meta charset="utf-8">', "windows-1250"),
        ("text/html", "", "utf-8"),
    ],
)
def test_charset(network, content_type, meta, encoding):
    content = (meta + CZECH).encode(encoding)
    headers = {"content-type": content_type}
    network.handler = lambda request: network.response(content, headers=headers)

    assert send().text == meta + CZECH


@pytest.mark.parametrize(
    ("content_type", "meta"),
    [
        ("text/html; charset=unknown", ""),
        ("text/html", '<meta charset="unknown">'),
        ("text/html", '<meta charset="rot13">'),
    ],
)
def test_unusable_charset(network, content_type, meta):
    content = (meta + "kůň").encode("windows-1250")
    headers = {"content-type": content_type}
    network.handler = lambda request: network.response(content, headers=headers)

    assert send().text == meta + "k\ufffd\ufffd"
