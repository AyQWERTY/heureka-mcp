import re
from typing import get_args
from urllib.parse import unquote, urljoin, urlsplit

from fastmcp.exceptions import ToolError

from . import http
from .models import Country, Sort

MAX_REDIRECTS = 5
# Has no characters for credentials, a port or a backslash.
PLAIN_HOST = re.compile(r"[a-z0-9.-]+", re.IGNORECASE | re.ASCII)
# It does not repeat the URL, because a rejected URL can hold credentials.
REJECTED_URL = (
    "Only https URLs on heureka.cz or heureka.sk, without credentials or port, are "
    "allowed. The given URL or its redirect target is not one."
)
ORDER_BY: dict[Sort, str] = {
    "relevance": "rank:desc",
    "price_asc": "price:asc",
    "price_desc": "price:desc",
    "most_reviewed": "reviewCount:desc",
}


def _heureka_url(url: str, base: str = "") -> tuple[str, Country]:
    try:
        parts = urlsplit(urljoin(base, url))
    except ValueError as error:
        raise ToolError(REJECTED_URL) from error
    plain = parts.scheme == "https" and PLAIN_HOST.fullmatch(parts.netloc)
    host = parts.netloc.lower()
    # urlsplit drops tabs and line breaks. Request the rebuilt URL, not the given one,
    # so that curl gets exactly what is checked here.
    target = parts._replace(netloc=host).geturl()
    for country in get_args(Country):
        domain = f"heureka.{country}"
        on_domain = host == domain or host.endswith(f".{domain}")
        if plain and on_domain:
            # An exit link tracks a click and leads to a shop, so never request it.
            if "/exit-click" in unquote(parts.path):
                raise ToolError(
                    "This link goes to a shop and has no product page. "
                    f"Give it to the user to open: {target}"
                )
            return target, country
    raise ToolError(REJECTED_URL)


async def search(query: str, country: Country, sort: Sort, page: int) -> bytes:
    body = {
        "filterString": "",
        "filters": {},
        "page": page,
        "orderBy": ORDER_BY[sort],
        "includeOnly": ["offers"],
        "query": query,
        "ignoreQuRedirects": False,
    }
    async with http.new_session() as session:
        response = await http.send(
            session,
            "POST",
            f"https://category-gw-api.heureka.{country}/getProducts/",
            json=body,
            allow_redirects=False,
        )
    if response.status_code == 403:
        raise ToolError(
            "Heureka refused the automated search request (HTTP 403). Do not retry now."
        )
    http.check_status(response)
    return response.content


async def fetch_product_page(url: str) -> tuple[str, str, Country]:
    """Return the HTML, the URL after redirects and its country."""
    target, country = _heureka_url(url)
    async with http.new_session() as session:
        for _ in range(MAX_REDIRECTS + 1):
            # curl must not follow a redirect, because its target is not checked yet.
            response = await http.send(session, "GET", target, allow_redirects=False)
            if not response.is_redirect:
                break
            target, country = _heureka_url(
                response.headers["location"] or "", base=target
            )
        else:
            raise ToolError(
                "Heureka redirected too many times. Do not retry. The user can open the "
                f"page in a browser: {target}"
            )
    if response.status_code == 403:
        raise ToolError(
            "Heureka refused the automated request for this product page (HTTP 403, "
            "browser security check), so the offers are not available. Do not retry. "
            f"The user can open the page in a browser: {target}"
        )
    if response.status_code in (404, 410):
        raise ToolError(
            f"Heureka has no product page at {target}. Take a product URL from a "
            "search_products result."
        )
    http.check_status(response)
    return response.text, target, country
