"""Tool results as tab-separated text, which costs far fewer tokens than JSON."""

from .models import Offer, ProductOffers, SearchResult, SearchResults
from .text import Cell, fields, table


def format_search(search: SearchResults) -> str:
    summary = (
        f"{search.currency}, page {search.page} of {search.total_pages}, "
        f"{search.total_results} results"
    )
    lines = [summary]
    if not search.results:
        lines.append("No results on this page.")
    products = [r for r in search.results if r.kind != "shop_offer"]
    lines += table("Products", [_product_row(product) for product in products])
    lines += table(
        "Variants",
        [
            {
                "product_line": line.name,
                "name": variant.name,
                "min_price": variant.min_price,
                "url": variant.url,
            }
            for line in products
            for variant in line.variants
        ],
    )
    lines += table(
        "Single-shop offers",
        [
            {"name": r.name, "shop_name": r.shop_name, "price": r.min_price}
            for r in search.results
            if r.kind == "shop_offer"
        ],
    )
    return "\n".join(lines)


def format_offers(product: ProductOffers) -> str:
    lines = [f"{len(product.offers)} offers, prices in {product.currency}"]
    lines += fields(product.model_dump(exclude={"currency", "offers"}))
    if not product.offers:
        lines.append("No offers listed.")
    lines += table("Offers", [_offer_row(offer) for offer in product.offers])
    return "\n".join(lines)


def _product_row(product: SearchResult) -> dict[str, Cell]:
    drop = product.price_drop
    return {
        "kind": product.kind,
        "name": product.name,
        "url": product.url,
        "is_ad": product.is_ad,
        "category": product.category,
        "min_price": product.min_price,
        "max_price": product.max_price,
        "shop_count": product.shop_count,
        "review_rating_percent": product.review_rating_percent,
        "review_count": product.review_count,
        "price_drop_percent": drop.percentage if drop else None,
        "price_before_drop": drop.original_price if drop else None,
        "price_drop_shop_count": drop.shop_count if drop else None,
        # Heureka repeats the name as the value for a feature that the product has.
        "parameters": "; ".join(
            name if value == name else f"{name}: {value}"
            for name, value in product.parameters.items()
        ),
    }


def _offer_row(offer: Offer) -> dict[str, Cell]:
    availability = offer.availability
    return {
        "offer_name": offer.offer_name,
        "shop_name": offer.shop_name,
        "is_promoted": offer.is_promoted,
        "price": offer.price,
        "delivery_price": offer.delivery_price,
        "total_price": offer.total_price,
        "home_delivery_price": offer.home_delivery_price,
        "pickup_price": offer.pickup_price,
        "availability": availability.type if availability else None,
        "availability_days": availability.days if availability else None,
        "delivery_date": availability.delivery_date if availability else None,
        "shop_recommended_percent": offer.shop_recommended_percent,
        "shop_review_count": offer.shop_review_count,
    }
