import json
import re
from datetime import datetime
from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError
from selectolax.lexbor import LexborHTMLParser

from heureka_mcp.parsing import (
    parse_details,
    parse_offers,
    parse_reviews,
    parse_search,
)

FIXTURES = Path(__file__).parent / "fixtures"
SEARCH = (FIXTURES / "search.json").read_bytes()
PRODUCT_PAGE = (FIXTURES / "product.html").read_text(encoding="utf-8")
PRODUCT_URL = "https://kettles.heureka.cz/example-kettle-1_7-l/"


def changed_page(change):
    """Return the product page after `change` has edited its productDetail."""
    script = LexborHTMLParser(PRODUCT_PAGE).css_first("script#__NEXT_DATA__")
    assert script is not None
    data = json.loads(script.text())
    change(data["props"]["pageProps"]["initialData"]["productDetail"])
    # "</script>" in a value would end the script element that holds the data.
    return PRODUCT_PAGE.replace(script.text(), json.dumps(data).replace("</", "<\\/"))


def details_of(**product):
    """Parse the product page with the given keys of its product replaced."""
    page = changed_page(lambda detail: detail["product"].update(product))
    return parse_details(page, PRODUCT_URL, "cz")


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
    def add_to_bidding(detail):
        lists = detail["offers"]
        listed = [lists["topOffer"], *lists["regular"]]
        lists["bidding"].append(next(o for o in listed if o["id"] == offer_id))

    page = changed_page(add_to_bidding)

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
        f"Cannot read {PRODUCT_URL}. It is not a product page, or Heureka changed the "
        f"page. Do not retry. The user can open the URL in a browser.{detail}"
    )

    with pytest.raises(ToolError, match=f"^{re.escape(message)}$"):
        parse_offers(html, PRODUCT_URL, "cz")


def test_product_facts():
    product = parse_details(PRODUCT_PAGE, PRODUCT_URL, "sk")

    assert (product.name, product.url) == ("Example Kettle 1.7 l", PRODUCT_URL)
    assert product.currency == "EUR"
    assert product.brands == ["Example Appliances", "Example Home"]
    assert product.categories == ["Home appliances", "Kettles"]
    assert product.has_offers
    assert (product.min_price, product.max_price) == (449, 649)
    assert product.energy_classes == ["A"]
    assert product.review_rating_percent == 83
    assert (product.review_count, product.rating_count) == (4, 12)
    assert product.review_pros == "Boils fast."
    assert product.review_cons == "Loud."
    assert product.review_recommendation == "Good for a small household."
    assert [(d.name, d.url) for d in product.documents] == [
        ("Manual.pdf", "https://example.com/manual.pdf")
    ]


def test_specifications_have_the_name_of_their_section():
    product = parse_details(PRODUCT_PAGE, PRODUCT_URL, "cz")

    assert [(s.section, s.name, s.value, s.unit) for s in product.specifications] == [
        ("Basic parameters", "Volume", "1.7", "l"),
        ("Basic parameters", "Material", "steel", None),
        ("Functions", "Auto shut-off", "Ano", None),
    ]


def test_variant_is_listed_once_with_all_its_options():
    variants = parse_details(PRODUCT_PAGE, PRODUCT_URL, "cz").variants

    assert [(v.name, v.options, v.status, v.min_price) for v in variants] == [
        ("Example Kettle 1.7 l", ["Colour: steel", "Volume: 1.7 l"], "ACTIVE", 449),
        ("Example Kettle 1 l", ["Colour: steel", "Volume: 1 l"], "NOT_FOR_SALE", None),
        (
            "Example Kettle 1.7 l black",
            ["Colour: black", "Volume: 1.7 l"],
            "ACTIVE",
            479.5,
        ),
    ]
    assert variants[0].url == PRODUCT_URL


def test_description_is_one_line_for_each_line_of_the_page():
    assert parse_details(PRODUCT_PAGE, PRODUCT_URL, "cz").description == [
        "About the kettle",
        "Boils water fast & quietly.",
        "Made of steel.",
        "Auto shut-off",
        "Removable filter",
    ]


@pytest.mark.parametrize(
    ("html", "lines"),
    [
        ("No <strong>tags</strong> around", ["No tags around"]),
        ("Before<p>inside</p>after", ["Before", "inside", "after"]),
        ("<ul><li>One<ul><li>Two</li></ul></li></ul>", ["One", "Two"]),
        ("<h4>Title</h4>Text<br/>more", ["Title", "Text", "more"]),
        ("W<b>or</b>d", ["Word"]),
        (
            "<style>p {color: red}</style><p>One</p><script>track()</script>Two",
            ["One", "Two"],
        ),
    ],
)
def test_description_lines(html, lines):
    assert details_of(description=html).description == lines


@pytest.mark.parametrize("description", ["", None, "<p>&nbsp;</p>"])
def test_empty_description_is_replaced_by_the_short_one(description):
    product = details_of(
        description=description, shortDescription="Holds <2 l.\n\nMade  up."
    )

    assert product.description == ["Holds <2 l.", "Made up."]


@pytest.mark.parametrize("empty", [None, []], ids=["null", "empty"])
def test_empty_blocks(empty):
    product = details_of(
        producers=empty, energyClasses=empty, documents=empty, productLine=None
    )

    assert (product.brands, product.energy_classes) == ([], [])
    assert (product.documents, product.variants) == ([], [])


def test_null_breadcrumbs_are_an_empty_category():
    page = changed_page(lambda detail: detail["category"].update(breadcrumbs=None))

    assert parse_details(page, PRODUCT_URL, "cz").categories == []


@pytest.mark.parametrize(
    "extra",
    [{}, {"extra": None}, {"extra": {}}, {"extra": {"label": None}}],
)
def test_document_without_label_keeps_its_link(extra):
    url = "https://example.com/manual.pdf"

    documents = details_of(documents=[{"url": url, **extra}]).documents

    assert [(d.name, d.url) for d in documents] == [("", url)]


@pytest.mark.parametrize("price", [0, 799])
def test_product_without_offers_has_no_prices(price):
    def change(detail):
        detail["offers"] = {
            "regularCount": 0,
            "topOffer": None,
            "highlighted": [],
            "regular": [],
            "bidding": [],
        }
        detail["product"].update(minPrice=price, maxPrice=price)

    page = changed_page(change)
    details = parse_details(page, PRODUCT_URL, "cz")
    offers = parse_offers(page, PRODUCT_URL, "cz")

    assert not details.has_offers
    assert offers.offers == []
    assert (details.min_price, details.max_price) == (None, None)
    assert (offers.min_price, offers.max_price) == (None, None)


@pytest.mark.parametrize("place", ["topOffer", "highlighted", "regular", "bidding"])
def test_one_listed_offer_keeps_the_prices(place):
    def change(detail):
        offer = detail["offers"]["topOffer"]
        detail["offers"] = {"regularCount": 0, "topOffer": None, "regular": []}
        detail["offers"][place] = offer if place == "topOffer" else [offer]

    page = changed_page(change)
    details = parse_details(page, PRODUCT_URL, "cz")
    offers = parse_offers(page, PRODUCT_URL, "cz")

    assert details.has_offers
    assert (details.min_price, details.max_price) == (449, 649)
    assert (offers.min_price, offers.max_price) == (449, 649)


@pytest.mark.parametrize("missing", [False, True], ids=["null", "missing"])
def test_review_summary_can_be_absent(missing):
    def change(detail):
        if missing:
            del detail["reviews"]["stats"]["summary"]
        else:
            detail["reviews"]["stats"]["summary"] = None

    product = parse_details(changed_page(change), PRODUCT_URL, "cz")

    assert product.review_rating_percent == 83
    assert (
        product.review_pros,
        product.review_cons,
        product.review_recommendation,
    ) == (None, None, None)


@pytest.mark.parametrize(
    "reviews", [{}, {"reviews": None}, {"reviews": {"stats": None}}]
)
def test_product_without_reviews(reviews):
    def change(detail):
        del detail["reviews"]
        detail.update(reviews)

    product = parse_details(changed_page(change), PRODUCT_URL, "cz")

    assert (
        product.review_rating_percent,
        product.review_count,
        product.rating_count,
        product.review_pros,
    ) == (None, None, None, None)


@pytest.mark.parametrize(
    ("html", "detail"),
    [
        ("<html><body>A category page</body></html>", ""),
        *(
            (PRODUCT_PAGE.replace(f'"{key}"', '"renamed"'), f" (KeyError: '{key}')")
            for key in (
                "minPrice",
                "maxPrice",
                "offers",
                "regular",
                "attributes",
                "sections",
                "category",
                "breadcrumbs",
                "description",
                "shortDescription",
                "producers",
                "energyClasses",
                "documents",
                "productLine",
            )
        ),
        (
            changed_page(lambda detail: detail["product"].pop("name")),
            " (KeyError: 'name')",
        ),
        (
            changed_page(lambda detail: detail["product"].update(attributes=[])),
            " (TypeError: list indices must be integers or slices, not str)",
        ),
    ],
)
def test_changed_page_has_no_details(html, detail):
    message = (
        f"Cannot read {PRODUCT_URL}. It is not a product page, or Heureka changed the "
        f"page. Do not retry. The user can open the URL in a browser.{detail}"
    )

    with pytest.raises(ToolError, match=f"^{re.escape(message)}$"):
        parse_details(html, PRODUCT_URL, "cz")


def reviews_of(**blocks):
    """Parse the product page with the given keys of its reviews replaced."""
    page = changed_page(lambda detail: detail["reviews"].update(blocks))
    return parse_reviews(page, PRODUCT_URL)


def test_reviews_are_listed_once_and_newest_first():
    product = parse_reviews(PRODUCT_PAGE, PRODUCT_URL)

    assert (product.name, product.url) == ("Example Kettle 1.7 l", PRODUCT_URL)
    assert product.review_rating_percent == 83
    assert (product.review_count, product.rating_count) == (4, 12)
    assert [review.written_at for review in product.reviews] == [
        datetime(2026, 6, 15, 8, 8, 29),
        datetime(2026, 5, 2, 19, 40),
        datetime(2025, 11, 20, 12, 0),
        datetime(2024, 2, 14, 8, 54, 11),
    ]


def test_review_ratings_of_both_types_are_percent():
    reviews = parse_reviews(PRODUCT_PAGE, PRODUCT_URL).reviews

    assert [(r.origin_language, r.rating_percent) for r in reviews] == [
        (None, 90),
        (None, 40),
        (None, 70),
        ("slovak", 80),
    ]


def test_review_details():
    reviews = parse_reviews(PRODUCT_PAGE, PRODUCT_URL).reviews

    assert [r.recommends for r in reviews] == [True, False, None, None]
    assert [r.is_verified for r in reviews] == [True, False, True, True]
    assert [r.text for r in reviews] == [
        "Works well.\nWould buy it again.",
        None,
        None,
        "A made-up foreign review.",
    ]
    assert reviews[1].variant == "Example Kettle 1.7 l black"
    assert (reviews[0].pros, reviews[0].cons) == (["Boils fast", "Light lid"], [])


def test_product_without_review_texts():
    product = reviews_of(stats=None, regular=[], mixed=[])

    assert product.reviews == []
    assert product.review_count == 0
    assert (product.review_rating_percent, product.rating_count) == (None, None)


@pytest.mark.parametrize("emptied", ["regular", "mixed"])
def test_listed_reviews_without_stats_are_a_changed_page(emptied):
    message = (
        r"Heureka changed the page\..*"
        r"\(ValueError: reviews are listed without statistics\)$"
    )

    with pytest.raises(ToolError, match=message):
        reviews_of(stats=None, **{emptied: []})


def test_review_of_an_unknown_type_is_skipped():
    product = reviews_of(regular=[{"id": 201, "type": "VIDEO"}])

    assert [r.written_at.year for r in product.reviews] == [2026, 2025, 2024]


def test_only_reviews_of_unknown_types_are_an_error():
    listed = [
        {"id": number, "type": review_type}
        for number, review_type in enumerate(("VIDEO", "EXPERT", "VIDEO"))
    ]
    message = (
        "This page has only reviews of types that this server does not know: "
        "EXPERT, VIDEO. Heureka may have changed the page. Do not retry. The user can "
        f"open the URL in a browser: {PRODUCT_URL}"
    )

    with pytest.raises(ToolError, match=f"^{re.escape(message)}$"):
        reviews_of(regular=listed, mixed=[])


@pytest.mark.parametrize(
    "key",
    [
        "reviews",
        "stats",
        "regular",
        "mixed",
        "id",
        "type",
        "filledAt",
        "createdAt",
        "rating",
        "recommendsType",
        "originLanguage",
        "verified",
        "product",
        "pros",
        "cons",
        "summary",
        "reviewCount",
        "ratingCount",
    ],
)
def test_changed_page_has_no_reviews(key):
    page = PRODUCT_PAGE.replace(f'"{key}"', '"renamed"')

    with pytest.raises(ToolError, match=re.escape(f"(KeyError: '{key}')")):
        parse_reviews(page, PRODUCT_URL)


def test_null_reviews_are_a_changed_page():
    page = changed_page(lambda detail: detail.update(reviews=None))

    with pytest.raises(ToolError, match=r"Heureka changed the page\..*TypeError"):
        parse_reviews(page, PRODUCT_URL)
