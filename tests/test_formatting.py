from pathlib import Path

import pytest

from heureka_mcp.formatting import format_offers, format_search
from heureka_mcp.parsing import parse_offers, parse_search

FIXTURES = Path(__file__).parent / "fixtures"
SEARCH = parse_search((FIXTURES / "search.json").read_bytes(), "cz", 1)
PRODUCT = parse_offers(
    (FIXTURES / "product.html").read_text(encoding="utf-8"),
    "https://kettles.heureka.cz/example-kettle-1_7-l/",
    "cz",
)


def rows(text, title):
    """Return the rows of one table as dicts keyed by the header."""
    lines = text.split("\n")
    start = lines.index(title) + 1
    end = lines.index("", start) if "" in lines[start:] else len(lines)
    header, *body = [line.split("\t") for line in lines[start:end]]
    return [dict(zip(header, cells, strict=True)) for cells in body]


def test_search_tables():
    text = format_search(SEARCH)

    assert text.split("\n")[:3] == ["CZK, page 1 of 3, 50 results", "", "Products"]
    assert [(row["name"], row["is_ad"]) for row in rows(text, "Products")] == [
        ("Example Toaster", "yes"),
        ("Example Phone 5", "no"),
        ("Example Kettle 1.7 l", "no"),
    ]
    assert rows(text, "Products")[2] == {
        "kind": "product",
        "name": "Example Kettle 1.7 l",
        "url": "https://kettles.heureka.cz/example-kettle-1_7-l/",
        "is_ad": "no",
        "category": "Kettles",
        "min_price": "499",
        "max_price": "649",
        "shop_count": "12",
        "review_rating_percent": "91",
        "review_count": "40",
        "price_drop": "17% from 601.5, shops: 2",
        "parameters": "Volume: 1.7 l",
    }
    variants = rows(text, "Variants")
    assert {row["product_line"] for row in variants} == {"Example Phone 5"}
    assert variants[3] == {
        "product_line": "Example Phone 5",
        "name": "Example Phone 5 256GB White",
        "min_price": "12990",
        "url": "",
    }
    assert rows(text, "Single-shop offers") == [
        {
            "name": "Example Kettle gasket",
            "shop_name": "Example Parts Shop",
            "price": "59.9",
        }
    ]
    assert "exit-click" not in text


def test_parameter_whose_value_is_its_name_is_printed_once():
    product = SEARCH.results[2].model_copy(
        update={"parameters": {"Auto shut-off": "Auto shut-off", "Volume": "1.7 l"}}
    )

    text = format_search(SEARCH.model_copy(update={"results": [product]}))

    assert rows(text, "Products")[0]["parameters"] == "Auto shut-off; Volume: 1.7 l"


def test_table_without_rows_is_left_out():
    only_products = SEARCH.model_copy(
        update={"results": [SEARCH.results[0]]},
    )

    text = format_search(only_products)

    assert "Products" in text
    assert "Variants" not in text
    assert "Single-shop offers" not in text


def test_no_results():
    empty = SEARCH.model_copy(
        update={"results": [], "total_pages": 0, "total_results": 0}
    )

    assert format_search(empty) == (
        "CZK, page 1 of 0, 0 results\nNo results on this page."
    )


def test_offers_facts_and_table():
    text = format_offers(PRODUCT)

    assert text.split("\n")[:12] == [
        f"name: {PRODUCT.name}",
        "url: https://kettles.heureka.cz/example-kettle-1_7-l/",
        "currency: CZK",
        f"min_price: {PRODUCT.min_price:.0f}",
        f"max_price: {PRODUCT.max_price:.0f}",
        "review_rating_percent: 83",
        "review_count: 4",
        "rating_count: 12",
        "offers_returned: 3",
        "regular_offers_reported: 21",
        "",
        "Offers",
    ]
    free, small, unknown = rows(text, "Offers")
    assert (free["delivery_price"], free["total_price"]) == ("0", "520")
    assert (small["is_promoted"], small["total_price"]) == ("yes", "559.9")
    assert small["availability_days"] == "5"
    assert (unknown["delivery_price"], unknown["total_price"]) == ("", "")
    assert unknown["availability"] == ""


def test_no_offers():
    text = format_offers(PRODUCT.model_copy(update={"offers": []}))

    assert text.endswith("\nNo offers listed.")


@pytest.mark.parametrize(
    "separator",
    ["\t", "\n", "\r\n", "\r", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85"]
    + ["\u2028", "\u2029"],
)
def test_separators_inside_values_do_not_break_the_table(separator):
    offer = PRODUCT.offers[0].model_copy(update={"offer_name": f"Two{separator}words"})
    product = PRODUCT.model_copy(
        update={"name": f"Two{separator}words", "offers": [offer]}
    )

    text = format_offers(product)

    assert text.splitlines()[0] == "name: Two words"
    assert rows(text, "Offers")[0]["offer_name"] == "Two words"
    assert len(text.splitlines()) == len(format_offers(PRODUCT).splitlines()) - 2


def test_large_prices_keep_all_digits():
    product = PRODUCT.model_copy(
        update={"min_price": 12345678.0, "max_price": 123456789.55}
    )

    text = format_offers(product)

    assert "min_price: 12345678\n" in text
    assert "max_price: 123456789.55\n" in text
