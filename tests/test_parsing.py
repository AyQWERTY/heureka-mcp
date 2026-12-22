import json
import re
from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError
from selectolax.lexbor import LexborHTMLParser

from heureka_mcp.parsing import parse_offers, parse_search

FIXTURES = Path(__file__).parent / "fixtures"
SEARCH = (FIXTURES / "search.json").read_bytes()
PRODUCT_PAGE = (FIXTURES / "product.html").read_text(encoding="utf-8")
PRODUCT_URL = "https://kettles.heureka.cz/example-kettle-1_7-l/"


def test_organic_result_replaces_its_ad_in_the_organic_position():
    results = parse_search(SEARCH, "cz", 1).results

    assert [(result.name, result.is_ad) for result in results] == [
        ("Example Toaster", True),
        ("Example Phone 5", False),
        ("Example Kettle 1.7 l", False),
        ("Example Kettle gasket", False),
    ]


def test_search_totals_and_currency():
    cz = parse_search(SEARCH, "cz", 2)
    sk = parse_search(SEARCH, "sk", 1)

    assert (cz.currency, cz.page, cz.total_pages, cz.total_results) == ("CZK", 2, 3, 50)
    assert sk.currency == "EUR"


def test_product_result():
    product = parse_search(SEARCH, "sk", 1).results[2]

    assert product.kind == "product"
    assert product.url == "https://kettles.heureka.sk/example-kettle-1_7-l/"
    assert (product.min_price, product.max_price, product.shop_count) == (499, 649, 12)
    assert product.price_drop is not None
    assert product.price_drop.shop_count == 2
    assert product.parameters == {"Volume": "1.7 l"}


def test_product_line_variants_link_only_where_heureka_gives_a_slug():
    line = parse_search(SEARCH, "cz", 1).results[1]

    assert line.kind == "product_line"
    assert [variant.url for variant in line.variants] == [
        "https://phones.heureka.cz/example-phone-5-128gb-black/",
        "https://phones.heureka.cz/example-phone-5-128gb-white/",
        "https://phones.heureka.cz/example-phone-5-256gb-black/",
        None,
    ]


def test_variant_selector_without_slug_only_loses_that_link():
    data = json.loads(SEARCH)
    line = next(i for i in data["items"]["result"] if i["type"] == "productLine")
    del line["thumbnailParams"][0]["slug"]

    variants = parse_search(json.dumps(data).encode(), "cz", 1).results[1].variants

    assert [variant.url is None for variant in variants] == [False, True, False, True]


@pytest.mark.parametrize("slug", [{}, {"slug": None}, {"slug": ""}])
def test_line_with_url_but_no_slug_has_no_main_variant_link(slug):
    data = json.loads(SEARCH)
    line = next(i for i in data["items"]["result"] if i["type"] == "productLine")
    del line["slug"]
    line.update(slug, url="https://phones.heureka.cz/example-phone-5/")

    result = parse_search(json.dumps(data).encode(), "cz", 1).results[1]

    assert result.url == "https://phones.heureka.cz/example-phone-5/"
    assert [variant.url is None for variant in result.variants] == [
        True,
        False,
        False,
        True,
    ]


@pytest.mark.parametrize(
    ("key", "variants_without_link"),
    [
        ("slug", [True, False, False, True]),
        ("categorySlug", [True, True, True, True]),
    ],
)
@pytest.mark.parametrize("broken", [{}, {"value": None}, {"value": ""}])
def test_result_without_url_and_slug_gets_no_link(key, variants_without_link, broken):
    data = json.loads(SEARCH)
    for item in data["items"]["result"]:
        if item["type"] in ("product", "productLine"):
            del item[key]
            if broken:
                item[key] = broken["value"]

    results = parse_search(json.dumps(data).encode(), "cz", 1).results

    assert [result.url is None for result in results] == [False, True, True, True]
    line = results[1]
    assert [v.url is None for v in line.variants] == variants_without_link


@pytest.mark.parametrize("shop_exit", [None, {}])
def test_shop_offer_without_exit_data_is_kept(shop_exit):
    data = json.loads(SEARCH)
    data["items"]["result"][-1]["preferredExit"] = shop_exit

    results = parse_search(json.dumps(data).encode(), "cz", 1).results

    assert len(results) == 4
    assert results[-1].shop_name is None


def test_single_shop_offer_has_shop_name_and_price_but_no_link():
    offer = parse_search(SEARCH, "cz", 1).results[3]

    assert offer.kind == "shop_offer"
    assert offer.shop_name == "Example Parts Shop"
    assert offer.min_price == offer.max_price == 59.9
    assert offer.url is None


@pytest.mark.parametrize("item_type", ["product", "productAd", "productLine"])
def test_shop_offer_that_a_listed_product_stands_for_is_dropped(item_type):
    data = json.loads(SEARCH)
    items = data["items"]["result"]
    # The toaster is listed only as an ad, so it can stand for any of the types.
    items[1].update(type=item_type, preferredExit={"offerId": "301"}, compareParams=[])

    results = parse_search(json.dumps(data).encode(), "cz", 1).results

    assert "Example Toaster" in [result.name for result in results]
    assert "shop_offer" not in [result.kind for result in results]


def test_shop_offer_of_another_offer_id_is_kept():
    data = json.loads(SEARCH)
    data["items"]["result"][1]["preferredExit"] = {"offerId": "999"}

    results = parse_search(json.dumps(data).encode(), "cz", 1).results

    assert results[-1].kind == "shop_offer"


def test_page_with_only_unknown_item_types_is_an_error():
    data = json.loads(SEARCH)
    data["items"]["result"] = [
        {"type": item_type}
        for item_type in ("renamedProduct", "productAdvisor", "renamedProduct")
    ]
    message = (
        "This page has only items of types that this server does not know: "
        "productAdvisor, renamedProduct. They can be articles, or Heureka may have "
        "changed its search response. Do not retry the same request. Try another query."
    )

    with pytest.raises(ToolError, match=f"^{re.escape(message)}$"):
        parse_search(json.dumps(data).encode(), "cz", 1)


def test_empty_item_list_is_an_empty_result():
    content = b'{"items": {"result": [], "total": {"value": 0}, "itemsPerPage": 24}}'

    search = parse_search(content, "cz", 1)

    assert (search.results, search.total_results, search.total_pages) == ([], 0, 0)


@pytest.mark.parametrize(
    "content",
    [
        b"<html>",
        b"{}",
        b'{"items": {"result": [{}]}}',
        b'{"items": {"result": [], "total": {"value": 1}, "itemsPerPage": 0}}',
    ],
)
def test_changed_search_response(content):
    message = r"changed its search response, .*\. Do not retry\. \(\w+Error: "

    with pytest.raises(ToolError, match=message):
        parse_search(content, "cz", 1)


def test_offers_are_deduplicated_and_unknown_delivery_comes_last():
    product = parse_offers(PRODUCT_PAGE, PRODUCT_URL, "cz")

    assert [(o.shop_name, o.total_price) for o in product.offers] == [
        ("Free Pickup Shop", 520),
        ("Small Shop", 559.9),
        ("Unknown Delivery Shop", None),
    ]
    assert product.regular_offers_reported == 21


def test_offer_details():
    product = parse_offers(PRODUCT_PAGE, PRODUCT_URL, "cz")
    free, small, unknown = product.offers

    assert (product.currency, product.url) == ("CZK", PRODUCT_URL)
    assert product.review_rating_percent == 83
    assert (product.review_count, product.rating_count) == (4, 12)
    assert free.delivery_price == 0
    assert free.shop_recommended_percent == 98
    assert small.offer_name == "Example Kettle 1 l"
    assert small.shop_recommended_percent is None
    assert small.availability is not None
    assert small.availability.days == 5
    assert unknown.delivery_price is None
    assert unknown.availability is None


def test_only_offers_in_the_bidding_list_are_promoted():
    offers = parse_offers(PRODUCT_PAGE, PRODUCT_URL, "cz").offers

    assert [(o.shop_name, o.is_promoted) for o in offers] == [
        ("Free Pickup Shop", False),
        ("Small Shop", True),
        ("Unknown Delivery Shop", False),
    ]


@pytest.mark.parametrize(
    ("offer_id", "promoted"),
    [("1", [True, True, False]), ("2", [False, True, True])],
    ids=["topOffer", "regular"],
)
def test_offer_listed_elsewhere_and_in_bidding_is_promoted(offer_id, promoted):
    script = LexborHTMLParser(PRODUCT_PAGE).css_first("script#__NEXT_DATA__")
    assert script is not None
    data = json.loads(script.text())
    lists = data["props"]["pageProps"]["initialData"]["productDetail"]["offers"]
    listed = [lists["topOffer"], *lists["regular"]]
    lists["bidding"].append(next(o for o in listed if o["id"] == offer_id))
    page = PRODUCT_PAGE.replace(script.text(), json.dumps(data))

    offers = parse_offers(page, PRODUCT_URL, "cz").offers

    assert [o.is_promoted for o in offers] == promoted


@pytest.mark.parametrize(
    ("html", "detail"),
    [
        ("<html><body>A category page</body></html>", ""),
        (
            '<script id="__NEXT_DATA__" type="application/json">{"props": {}}</script>',
            " (KeyError: 'pageProps')",
        ),
        (
            PRODUCT_PAGE.replace('"regularCount"', '"renamedCount"'),
            " (KeyError: 'regularCount')",
        ),
    ],
)
def test_changed_product_page(html, detail):
    message = (
        f"Cannot read offers from {PRODUCT_URL}. It is not a product page, or Heureka "
        "changed the page. Do not retry. The user can open the URL in a browser."
        f"{detail}"
    )

    with pytest.raises(ToolError, match=f"^{re.escape(message)}$"):
        parse_offers(html, PRODUCT_URL, "cz")
