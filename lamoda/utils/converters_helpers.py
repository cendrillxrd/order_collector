from datetime import datetime
from zoneinfo import ZoneInfo

MSK = ZoneInfo('Europe/Moscow')


def money(value):
    """{'amount': 1059000, 'currency': 'RUB'} -> 10590.0 (рубли)."""
    if isinstance(value, dict) and value.get('amount') is not None:
        return round(value['amount'] / 100, 2)
    return None


def dt_msk(value):
    """'2022-10-26T10:32:45Z' (UTC) -> '2022-10-26 13:32:45' (МСК)."""
    if not value:
        return None
    return datetime.fromisoformat(value).astimezone(MSK).strftime('%Y-%m-%d %H:%M:%S')


def category_name(levels, level, lang):
    return next((c['name'] for c in levels
                 if c.get('level') == level and c.get('language') == lang), None)
