from dataclasses import dataclass


@dataclass
class OrderDTO:
    """Query-параметры GET /v2/orders."""

    sellerId: int
    createdAtFrom: str
    createdAtTo: str
    limit: int = 100
    page: int = 1
    sort: str = 'createdAt'
