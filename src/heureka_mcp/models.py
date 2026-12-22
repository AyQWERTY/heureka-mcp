from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Country = Literal["cz", "sk"]
Sort = Literal["relevance", "price_asc", "price_desc", "most_reviewed"]
Kind = Literal["product", "product_line", "shop_offer"]


class PriceDrop(BaseModel):
    percentage: float
    original_price: float
    shop_count: int | None


class Variant(BaseModel):
    name: str
    min_price: float | None
    url: str | None


class SearchResult(BaseModel):
    kind: Kind
    name: str
    # For a product_line it is the page of one main variant only.
    url: str | None
    is_ad: bool
    category: str | None = None
    min_price: float | None
    max_price: float | None
    shop_count: int | None = None
    shop_name: str | None = None
    review_rating_percent: float | None = None
    review_count: int | None = None
    price_drop: PriceDrop | None = None
    parameters: dict[str, str] = Field(default_factory=dict)
    variants: list[Variant] = Field(default_factory=list)


class SearchResults(BaseModel):
    currency: str
    page: int
    total_pages: int
    total_results: int
    results: list[SearchResult]


class Availability(BaseModel):
    type: str | None
    days: int | None
    delivery_date: str | None


class Offer(BaseModel):
    offer_name: str
    shop_name: str
    is_promoted: bool
    price: float
    # None means unknown, which is different from free delivery (0).
    delivery_price: float | None
    total_price: float | None
    home_delivery_price: float | None
    pickup_price: float | None
    availability: Availability | None
    shop_recommended_percent: float | None
    shop_review_count: int | None


class ProductOffers(BaseModel):
    name: str
    url: str
    currency: str
    min_price: float | None
    max_price: float | None
    review_rating_percent: float | None
    review_count: int | None
    rating_count: int | None
    regular_offers_reported: int
    offers: list[Offer]


class Specification(BaseModel):
    section: str | None
    name: str
    value: str
    unit: str | None


class LineVariant(BaseModel):
    name: str
    options: list[str]
    min_price: float | None
    status: str
    url: str


class Document(BaseModel):
    name: str
    url: str


class ProductDetails(BaseModel):
    name: str
    url: str
    currency: str
    brands: list[str]
    categories: list[str]
    has_offers: bool
    min_price: float | None
    max_price: float | None
    energy_classes: list[str]
    review_rating_percent: float | None
    review_count: int | None
    rating_count: int | None
    review_pros: str | None
    review_cons: str | None
    review_recommendation: str | None
    specifications: list[Specification]
    variants: list[LineVariant]
    documents: list[Document]
    description: list[str]


class Review(BaseModel):
    written_at: datetime
    rating_percent: float
    # None means unknown, which is different from not recommended (False).
    recommends: bool | None
    is_verified: bool
    variant: str
    origin_language: str | None
    pros: list[str]
    cons: list[str]
    text: str | None


class ProductReviews(BaseModel):
    name: str
    url: str
    review_rating_percent: float | None
    review_count: int
    rating_count: int | None
    reviews: list[Review]
