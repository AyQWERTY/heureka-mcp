import json
import math
from collections.abc import Generator
from contextlib import contextmanager
from urllib.parse import urljoin

from fastmcp.exceptions import ToolError
from selectolax.lexbor import LexborHTMLParser

from .models import (
    Availability,
    Country,
    Kind,
    Offer,
    PriceDrop,
    ProductOffers,
    SearchResult,
    SearchResults,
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


def parse_offers(html: str, url: str, country: Country) -> ProductOffers:
    failure = (
        f"Cannot read offers from {url}. It is not a product page, or Heureka "
        "changed the page. Do not retry. The user can open the URL in a browser."
    )
    script = LexborHTMLParser(html).css_first("script#__NEXT_DATA__")
    if script is None:
        raise ToolError(failure)
    with _expected_structure(failure):
        page_props = json.loads(script.text())["props"]["pageProps"]
        detail = page_props["initialData"]["productDetail"]
        product = detail["product"]
        lists = detail["offers"]
        listed = [
            lists.get("topOffer"),
            *(lists.get("highlighted") or []),
            *lists["regular"],
            *(lists.get("bidding") or []),
        ]
        unique = {offer["id"]: offer for offer in listed if offer}
        promoted = {offer["id"] for offer in lists.get("bidding") or [] if offer}
        offers = sorted(
            (_offer(offer, key in promoted) for key, offer in unique.items()),
            key=_cheapest_first,
        )
        stats = (detail.get("reviews") or {}).get("stats") or {}
        return ProductOffers(
            name=product["name"],
            url=url,
            currency=CURRENCY[country],
            min_price=product["minPrice"],
            max_price=product["maxPrice"],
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
