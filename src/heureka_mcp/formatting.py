"""Tool results as tab-separated text, which costs far fewer tokens than JSON."""

from .models import Offer, PriceDrop, ProductOffers, SearchResult, SearchResults

Cell = str | float | None


def format_search(search: SearchResults) -> str:
    summary = (
        f"{search.currency}, page {search.page} of {search.total_pages}, "
        f"{search.total_results} results"
    )
    lines = [summary]
    if not search.results:
        lines.append("No results on this page.")
    products = [r for r in search.results if r.kind != "shop_offer"]
    lines += _table("Products", [_product_row(product) for product in products])
    lines += _table(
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
    lines += _table(
        "Single-shop offers",
        [
            {"name": r.name, "shop_name": r.shop_name, "price": r.min_price}
            for r in search.results
            if r.kind == "shop_offer"
        ],
    )
    return "\n".join(lines)


def format_offers(product: ProductOffers) -> str:
    facts: dict[str, Cell] = product.model_dump(exclude={"offers"})
    lines = [f"{key}: {_cell(value)}" for key, value in facts.items()]
    if not product.offers:
        lines.append("No offers listed.")
    lines += _table("Offers", [_offer_row(offer) for offer in product.offers])
    return "\n".join(lines)


def _product_row(product: SearchResult) -> dict[str, Cell]:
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
        "price_drop": _price_drop(product.price_drop),
        # Heureka repeats the name as the value for a feature that the product has.
        "parameters": "; ".join(
            name if value == name else f"{name}: {value}"
            for name, value in product.parameters.items()
        ),
    }


def _price_drop(drop: PriceDrop | None) -> str | None:
    if drop is None:
        return None
    text = f"{_cell(drop.percentage)}% from {_cell(drop.original_price)}"
    if drop.shop_count is None:
        return text
    return f"{text}, shops: {drop.shop_count}"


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


def _table(title: str, rows: list[dict[str, Cell]]) -> list[str]:
    if not rows:
        return []
    return [
        "",
        title,
        "\t".join(rows[0]),
        *("\t".join(map(_cell, row.values())) for row in rows),
    ]


def _cell(value: Cell) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    # split() also removes tabs and every kind of line break, which would otherwise
    # break the table.
    return " ".join(str(value).split())
