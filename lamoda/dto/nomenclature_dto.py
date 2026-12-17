
from dataclasses import dataclass


@dataclass
class NomenclatureDTO:
    """Query-параметры GET /v2/nomenclatures."""

    sellerId: int
    country: str = 'RU'
    page: int = 1
    limit: int = 25
    externalSku: list[str] | None = None
