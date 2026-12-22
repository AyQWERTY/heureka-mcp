import json
import math
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from urllib.parse import urljoin

from fastmcp.exceptions import ToolError
from selectolax.lexbor import LexborHTMLParser

from .models import (
    Availability,
    Country,
    Document,
    Kind,
    LineVariant,
    Offer,
    PriceDrop,
    ProductDetails,
    ProductOffers,
    ProductReviews,
    Review,
    SearchResult,
    SearchResults,
    Specification,
    Variant,
)

CURRENCY: dict[Country, str] = {"cz": "CZK", "sk": "EUR"}
# Other item types, such as advice articles, are not things to buy.
KINDS: dict[str, Kind] = {
    "product": "product",
    "productAd": "product",
    "productLine": "product_line",
    "offer": "shop_offer",
}
# A foreign review comes from the Heureka site of another country.
REVIEW_TYPES = ("REGULAR", "FOREIGN")
# Any other code, such as UNKNOWN, means that it is not known.
RECOMMENDS = {"RECOMMENDS": True, "NOT_RECOMMENDS": False}
# The HTML elements that start a new line of text.
BLOCK_TAGS = (
    "address, article, aside, blockquote, br, caption, dd, div, dl, dt, figcaption, "
    "figure, footer, h1, h2, h3, h4, h5, h6, header, hr, li, main, nav, ol, p, pre, "
    "section, table, td, th, tr, ul"
)


@contextmanager
def _expected_structure(failure: str) -> Generator[None]:
    try:
        yield
    except (
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
        ZeroDivisionError,
    ) as error:
        raise ToolError(f"{failure} ({type(error).__name__}: {error})") from error


def parse_search(content: bytes, country: Country, page: int) -> SearchResults:
    with _expected_structure(
        "Heureka changed its search response, so this server cannot read it. "
        "Do not retry."
    ):
        items = json.loads(content)["items"]
        listed = [item for item in items["result"] if item["type"] in KINDS]
        if items["result"] and not listed:
            types = ", ".join(sorted({item["type"] for item in items["result"]}))
            raise ToolError(
                "This page has only items of types that this server does not know: "
                f"{types}. They can be articles, or Heureka may have changed its "
                "search response. Do not retry the same request. Try another query."
            )
        organic_ids = {
            item["id"] for item in listed if item["type"] in ("product", "productLine")
        }
        # A shop that alone sells a product is listed again as a single-shop offer.
        product_offer_ids = {
            (item.get("preferredExit") or {}).get("offerId")
            for item in listed
            if KINDS[item["type"]] != "shop_offer"
        }
        total = items["total"]["value"]
        return SearchResults(
            currency=CURRENCY[country],
            page=page,
            total_pages=math.ceil(total / items["itemsPerPage"]),
            total_results=total,
            results=[
                _search_result(item, country)
                for item in listed
                if not (item["type"] == "productAd" and item["id"] in organic_ids)
                and not (item["type"] == "offer" and item["id"] in product_offer_ids)
            ],
        )


def _product_url(
    category_slug: str | None, slug: str | None, country: Country
) -> str | None:
    if not category_slug or not slug:
        return None
    return f"https://{category_slug}.heureka.{country}/{slug}/"


def _search_result(item: dict, country: Country) -> SearchResult:
    kind = KINDS[item["type"]]
    if kind == "shop_offer":
        # Its only link is a click-tracking redirect to the shop, so it gets none.
        return SearchResult(
            kind=kind,
            name=item["name"],
            url=None,
            is_ad=False,
            shop_name=(item.get("preferredExit") or {}).get("shopName"),
            min_price=item["price"],
            max_price=item["price"],
        )

    drop = item.get("priceDrop")
    url = item.get("url") or _product_url(
        item.get("categorySlug"), item.get("slug"), country
    )
    return SearchResult(
        kind=kind,
        name=item["name"],
        url=urljoin(f"https://www.heureka.{country}/", url) if url else None,
        is_ad=item["type"] == "productAd",
        category=item.get("categoryName"),
        min_price=item["minPrice"],
        max_price=item["maxPrice"],
        shop_count=item["shopCount"],
        review_rating_percent=item.get("reviewRating"),
        review_count=item.get("reviewCount"),
        price_drop=PriceDrop(
            percentage=drop["percentage"],
            original_price=drop["originalPrice"],
            shop_count=drop.get("shopCount"),
        )
        if drop
        else None,
        parameters={
            param["description"]: param["text"]
            for param in item.get("paramsForPreview") or []
        },
        variants=_variants(item, country) if kind == "product_line" else [],
    )


def _variants(line: dict, country: Country) -> list[Variant]:
    # compareParams lists all variants but has no slugs. The slugs are in the
    # variant selectors of the line, which cover only some of the variants.
    # The line itself carries the slug of its main variant.
    entries = [
        *(line.get("thumbnailParams") or []),
        *((line.get("buttonParams") or {}).get("list") or []),
        line,
    ]
    slugs = {entry["id"]: entry["slug"] for entry in entries if entry.get("slug")}
    return [
        Variant(
            name=variant["name"],
            min_price=variant["minPrice"],
            url=_product_url(
                line.get("categorySlug"), slugs.get(variant["id"]), country
            ),
        )
        for variant in line["compareParams"]
    ]


@contextmanager
def _product_detail(html: str, url: str) -> Generator[dict]:
    """Yield the product data of a product page.

    A KeyError or a similar error inside the block also becomes a ToolError, because
    it means that the page has changed.
    """
    failure = (
        f"Cannot read {url}. It is not a product page, or Heureka changed the page. "
        "Do not retry. The user can open the URL in a browser."
    )
    script = LexborHTMLParser(html).css_first("script#__NEXT_DATA__")
    if script is None:
        raise ToolError(failure)
    with _expected_structure(failure):
        page_props = json.loads(script.text())["props"]["pageProps"]
        yield page_props["initialData"]["productDetail"]


def _review_stats(detail: dict) -> dict:
    # Heureka gives null for a product without reviews.
    return (detail.get("reviews") or {}).get("stats") or {}


def _listed_offers(lists: dict) -> list[dict]:
    """Return the offers from every list on the page.

    The same offer can appear more than once.
    """
    listed = [
        lists.get("topOffer"),
        *(lists.get("highlighted") or []),
        *lists["regular"],
        *(lists.get("bidding") or []),
    ]
    return [offer for offer in listed if offer]


def _prices(product: dict, has_offers: bool) -> tuple[float | None, float | None]:
    """Return min_price and max_price, both None for a product without offers."""
    # Without offers, the page still gives prices, such as 0 or an old price. The
    # keys are read in all cases, so that a renamed key is always an error.
    prices = product["minPrice"], product["maxPrice"]
    return prices if has_offers else (None, None)


def parse_offers(html: str, url: str, country: Country) -> ProductOffers:
    with _product_detail(html, url) as detail:
        product = detail["product"]
        lists = detail["offers"]
        unique = {offer["id"]: offer for offer in _listed_offers(lists)}
        promoted = {offer["id"] for offer in lists.get("bidding") or [] if offer}
        offers = sorted(
            (_offer(offer, key in promoted) for key, offer in unique.items()),
            key=_cheapest_first,
        )
        stats = _review_stats(detail)
        min_price, max_price = _prices(product, bool(unique))
        return ProductOffers(
            name=product["name"],
            url=url,
            currency=CURRENCY[country],
            min_price=min_price,
            max_price=max_price,
            review_rating_percent=stats.get("rating"),
            review_count=stats.get("reviewCount"),
            rating_count=stats.get("ratingCount"),
            regular_offers_reported=lists["regularCount"],
            offers=offers,
        )


def _offer(offer: dict, is_promoted: bool) -> Offer:
    price = offer["price"]
    delivery = offer["minDeliveryPrice"]
    availability = offer.get("availability")
    shop = offer["shop"]
    rating = shop.get("rating") or {}
    recommendations = rating.get("recommendations") or {}
    return Offer(
        offer_name=offer["name"],
        shop_name=shop["name"],
        is_promoted=is_promoted,
        price=price,
        delivery_price=delivery,
        total_price=None if delivery is None else round(price + delivery, 2),
        home_delivery_price=offer["minHomeDeliveryPrice"],
        pickup_price=offer["minPersonalPickupPrice"],
        availability=Availability(
            type=availability.get("type"),
            days=availability.get("days"),
            delivery_date=availability.get("deliveryDate"),
        )
        if availability
        else None,
        shop_recommended_percent=recommendations.get("percentage")
        if recommendations.get("hasEnoughRatings")
        else None,
        shop_review_count=rating.get("reviewCount"),
    )


def _cheapest_first(offer: Offer) -> tuple[bool, float]:
    if offer.total_price is None:
        return True, offer.price
    return False, offer.total_price


def parse_details(html: str, url: str, country: Country) -> ProductDetails:
    with _product_detail(html, url) as detail:
        product = detail["product"]
        stats = _review_stats(detail)
        summary = stats.get("summary") or {}
        producers = product["producers"] or []
        has_offers = bool(_listed_offers(detail["offers"]))
        min_price, max_price = _prices(product, has_offers)
        short_description = product["shortDescription"] or ""
        return ProductDetails(
            name=product["name"],
            url=url,
            currency=CURRENCY[country],
            brands=list(dict.fromkeys(producer["name"] for producer in producers)),
            categories=[
                crumb["name"] for crumb in detail["category"]["breadcrumbs"] or []
            ],
            has_offers=has_offers,
            min_price=min_price,
            max_price=max_price,
            energy_classes=[
                energy["value"] for energy in product["energyClasses"] or []
            ],
            review_rating_percent=stats.get("rating"),
            review_count=stats.get("reviewCount"),
            rating_count=stats.get("ratingCount"),
            review_pros=summary.get("pros"),
            review_cons=summary.get("cons"),
            review_recommendation=summary.get("recommendation"),
            specifications=_specifications(product["attributes"]),
            variants=_line_variants(product["productLine"]),
            documents=[
                Document(
                    name=(document.get("extra") or {}).get("label") or "",
                    url=document["url"],
                )
                for document in product["documents"] or []
            ],
            description=_html_lines(product["description"] or "")
            or _text_lines(short_description.splitlines()),
        )


def parse_reviews(html: str, url: str) -> ProductReviews:
    with _product_detail(html, url) as detail:
        block = detail["reviews"]
        # The latest reviews and Heureka's selection can hold the same review.
        listed = {
            review["id"]: review for review in [*block["regular"], *block["mixed"]]
        }
        reviews = [
            _review(review)
            for review in listed.values()
            if review["type"] in REVIEW_TYPES
        ]
        if listed and not reviews:
            types = ", ".join(sorted({review["type"] for review in listed.values()}))
            raise ToolError(
                "This page has only reviews of types that this server does not know: "
                f"{types}. Heureka may have changed the page. Do not retry. The user "
                f"can open the URL in a browser: {url}"
            )
        stats = block["stats"]
        if listed and not stats:
            raise ValueError("reviews are listed without statistics")
        return ProductReviews(
            name=detail["product"]["name"],
            url=url,
            review_rating_percent=stats["rating"] if stats else None,
            review_count=stats["reviewCount"] if stats else 0,
            rating_count=stats["ratingCount"] if stats else None,
            reviews=sorted(reviews, key=lambda r: r.written_at, reverse=True),
        )


def _review(review: dict) -> Review:
    # The two types name the date differently and rate on different scales.
    if review["type"] == "FOREIGN":
        written_at = review["createdAt"]
        rating_percent = review["rating"]
        recommends = None
        origin_language = review["originLanguage"].lower()
    else:
        written_at = review["filledAt"]
        rating_percent = review["rating"] * 10
        recommends = RECOMMENDS.get(review["recommendsType"])
        origin_language = None
    return Review(
        written_at=written_at,
        rating_percent=rating_percent,
        recommends=recommends,
        is_verified=review["verified"],
        variant=review["product"]["name"],
        origin_language=origin_language,
        pros=review["pros"],
        cons=review["cons"],
        text=review["summary"] or None,
    )


def _specifications(attributes: dict) -> list[Specification]:
    # An attribute refers to its section by a number, but the section id is a string.
    sections = {section["id"]: section["name"] for section in attributes["sections"]}
    return [
        Specification(
            section=sections.get(str(attribute["sectionId"])),
            name=attribute["name"],
            value=attribute["value"],
            unit=attribute["unit"],
        )
        for attribute in attributes["attributes"]
    ]


def _line_variants(line: dict | None) -> list[LineVariant]:
    # Heureka lists a variant once under each parameter of the line.
    variants: dict[str, LineVariant] = {}
    for parameter in line["legacy"]["parameters"] if line else []:
        for value in parameter["values"]:
            text = f"{value['value']} {parameter['unit'] or ''}".rstrip()
            for item in value["products"]:
                url = item["url"]
                if url not in variants:
                    variants[url] = LineVariant(
                        name=item["name"],
                        options=[],
                        # A variant that is not for sale has 0 or an old price.
                        min_price=item["selectedMinPrice"]
                        if item["opStatus"] == "ACTIVE"
                        else None,
                        status=item["opStatus"],
                        url=url,
                    )
                variants[url].options.append(f"{parameter['name']}: {text}")
    return list(variants.values())


def _html_lines(html: str) -> list[str]:
    tree = LexborHTMLParser(html)
    tree.strip_tags(["script", "style"])
    # A newline cannot mark the breaks, because the source has newlines that do not
    # end a line of the page.
    line_break = "\u2028"
    for node in tree.css(BLOCK_TAGS):
        node.insert_before(line_break)
        node.insert_after(line_break)
    return _text_lines(tree.text().split(line_break))


def _text_lines(parts: Iterable[str]) -> list[str]:
    return [line for part in parts if (line := " ".join(part.split()))]
