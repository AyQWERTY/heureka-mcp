"""Tool results as tab-separated text, which costs far fewer tokens than JSON."""

from .models import (
    Offer,
    ProductDetails,
    ProductOffers,
    ProductReviews,
    Review,
    SearchResult,
    SearchResults,
)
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


def format_details(product: ProductDetails) -> str:
    lines = [f"Product details, prices in {product.currency}"]
    lines += fields(
        {
            "name": product.name,
            "url": product.url,
            "brand": "; ".join(product.brands),
            "category": " > ".join(product.categories),
            "has_offers": product.has_offers,
            "min_price": product.min_price,
            "max_price": product.max_price,
            "energy_class": "; ".join(product.energy_classes),
            "review_rating_percent": product.review_rating_percent,
            "review_count": product.review_count,
            "rating_count": product.rating_count,
            "review_pros": product.review_pros,
            "review_cons": product.review_cons,
            "review_recommendation": product.review_recommendation,
        }
    )
    lines += table(
        "Specifications", [spec.model_dump() for spec in product.specifications]
    )
    lines += table(
        "Variants",
        [
            variant.model_dump() | {"options": "; ".join(variant.options)}
            for variant in product.variants
        ],
    )
    lines += table("Documents", [doc.model_dump() for doc in product.documents])
    lines += table("Description", [{"text": line} for line in product.description])
    return "\n".join(lines)


def format_reviews(product: ProductReviews) -> str:
    # The two numbers are not "N of M", because it is not confirmed that review_count
    # counts every review that the page can list.
    summary = (
        f"{len(product.reviews)} reviews shown, "
        f"{product.review_count} reported by Heureka"
    )
    lines = [summary]
    lines += fields(product.model_dump(exclude={"review_count", "reviews"}))
    if not product.reviews:
        lines.append("No review texts on this page.")
    lines += table("Reviews", [_review_row(review) for review in product.reviews])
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


def _review_row(review: Review) -> dict[str, Cell]:
    return {
        "date": review.written_at.date().isoformat(),
        "rating_percent": review.rating_percent,
        "recommends": review.recommends,
        "is_verified": review.is_verified,
        "variant": review.variant,
        "origin_language": review.origin_language,
        "pros": "; ".join(review.pros),
        "cons": "; ".join(review.cons),
        "text": review.text,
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
