from pathlib import Path

from heureka_mcp.formatting import (
    format_details,
    format_offers,
    format_reviews,
    format_search,
)
from heureka_mcp.parsing import (
    parse_details,
    parse_offers,
    parse_reviews,
    parse_search,
)

FIXTURES = Path(__file__).parent / "fixtures"
SEARCH = parse_search((FIXTURES / "search.json").read_bytes(), "cz", 1)
PRODUCT_PAGE = (FIXTURES / "product.html").read_text(encoding="utf-8")
PRODUCT_URL = "https://kettles.heureka.cz/example-kettle-1_7-l/"
PRODUCT = parse_offers(PRODUCT_PAGE, PRODUCT_URL, "cz")
DETAILS = parse_details(PRODUCT_PAGE, PRODUCT_URL, "cz")
REVIEWS = parse_reviews(PRODUCT_PAGE, PRODUCT_URL)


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
        "price_drop_percent": "17",
        "price_before_drop": "601.5",
        "price_drop_shop_count": "2",
        "parameters": "Volume: 1.7 l",
    }
    without_drop = rows(text, "Products")[0]
    assert (
        without_drop["price_drop_percent"],
        without_drop["price_before_drop"],
        without_drop["price_drop_shop_count"],
    ) == ("", "", "")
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

    assert text.split("\n")[:11] == [
        "3 offers, prices in CZK",
        f"name: {PRODUCT.name}",
        "url: https://kettles.heureka.cz/example-kettle-1_7-l/",
        f"min_price: {PRODUCT.min_price:.0f}",
        f"max_price: {PRODUCT.max_price:.0f}",
        "review_rating_percent: 83",
        "review_count: 4",
        "rating_count: 12",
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

    assert text.startswith("0 offers, prices in CZK\n")
    assert text.endswith("\nNo offers listed.")


def test_details_facts_and_tables():
    variants_url = "https://kettles.heureka.cz/example-kettle"

    assert format_details(DETAILS).split("\n") == [
        "Product details, prices in CZK",
        "name: Example Kettle 1.7 l",
        f"url: {PRODUCT_URL}",
        "brand: Example Appliances; Example Home",
        "category: Home appliances > Kettles",
        "has_offers: yes",
        "min_price: 449",
        "max_price: 649",
        "energy_class: A",
        "review_rating_percent: 83",
        "review_count: 4",
        "rating_count: 12",
        "review_pros: Boils fast.",
        "review_cons: Loud.",
        "review_recommendation: Good for a small household.",
        "",
        "Specifications",
        "section\tname\tvalue\tunit",
        "Basic parameters\tVolume\t1.7\tl",
        "Basic parameters\tMaterial\tsteel\t",
        "Functions\tAuto shut-off\tAno\t",
        "",
        "Variants",
        "name\toptions\tmin_price\tstatus\turl",
        f"Example Kettle 1.7 l\tColour: steel; Volume: 1.7 l\t449\tACTIVE\t{PRODUCT_URL}",
        (
            "Example Kettle 1 l\tColour: steel; Volume: 1 l\t\tNOT_FOR_SALE\t"
            f"{variants_url}-1-l/"
        ),
        (
            "Example Kettle 1.7 l black\tColour: black; Volume: 1.7 l\t479.5\tACTIVE\t"
            f"{variants_url}-1_7-l-black/"
        ),
        "",
        "Documents",
        "name\turl",
        "Manual.pdf\thttps://example.com/manual.pdf",
        "",
        "Description",
        "text",
        "About the kettle",
        "Boils water fast & quietly.",
        "Made of steel.",
        "Auto shut-off",
        "Removable filter",
    ]


def test_details_without_tables():
    bare = DETAILS.model_copy(
        update={
            "brands": [],
            "energy_classes": [],
            "has_offers": False,
            "min_price": None,
            "max_price": None,
            "review_pros": None,
            "specifications": [],
            "variants": [],
            "documents": [],
            "description": [],
        }
    )

    lines = format_details(bare).split("\n")

    assert {"brand:", "energy_class:", "review_pros:"} <= set(lines)
    assert {"has_offers: no", "min_price:", "max_price:"} <= set(lines)
    assert lines[-1] == "review_recommendation: Good for a small household."


def test_reviews_facts_and_table():
    assert format_reviews(REVIEWS).split("\n") == [
        "4 reviews shown, 4 reported by Heureka",
        "name: Example Kettle 1.7 l",
        f"url: {PRODUCT_URL}",
        "review_rating_percent: 83",
        "rating_count: 12",
        "",
        "Reviews",
        (
            "date\trating_percent\trecommends\tis_verified\tvariant\torigin_language\t"
            "pros\tcons\ttext"
        ),
        (
            "2026-06-15\t90\tyes\tyes\tExample Kettle 1.7 l\t\tBoils fast; Light lid\t\t"
            "Works well. Would buy it again."
        ),
        ("2026-05-02\t40\tno\tno\tExample Kettle 1.7 l black\t\t\tLoud; Short cord\t"),
        (
            "2025-11-20\t70\t\tyes\tExample Kettle 1.7 l\t\tEasy to fill\t"
            "Scale builds up\t"
        ),
        (
            "2024-02-14\t80\t\tyes\tExample Kettle 1 l\tslovak\tLooks good\tGets hot\t"
            "A made-up foreign review."
        ),
    ]


def test_no_reviews():
    empty = REVIEWS.model_copy(
        update={
            "reviews": [],
            "review_count": 0,
            "review_rating_percent": None,
            "rating_count": None,
        }
    )

    assert format_reviews(empty).split("\n") == [
        "0 reviews shown, 0 reported by Heureka",
        "name: Example Kettle 1.7 l",
        f"url: {PRODUCT_URL}",
        "review_rating_percent:",
        "rating_count:",
        "No review texts on this page.",
    ]
