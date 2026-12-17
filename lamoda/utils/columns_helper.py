import pandas as pd

from lamoda.lamoda_config import BASE_COLUMNS_NAME

MONEY_DIVISOR = 100


def correct_columns_name(df: pd.DataFrame) -> pd.DataFrame:
    columns_name = [column for column in df.columns if column in BASE_COLUMNS_NAME]

    columns_rename = {k: BASE_COLUMNS_NAME.get(k) for k in columns_name}
    df.rename(columns_rename,
              inplace=True,
              axis=1)
    return df


def flatten_money(value):
    """{'amount': 1599000, 'currency': 'RUB'} -> 15990.0"""
    if isinstance(value, dict) and 'amount' in value:
        return round(value['amount'] / MONEY_DIVISOR, 2)
    return value


def extract_city(delivery: dict | None) -> str | None:
    name = (delivery or {}).get('shippingMethodName') or ''
    parts = name.split(' | ')
    return parts[1] if len(parts) > 1 else None


def fmt_date(value) -> str | None:
    """'2026-10-20T00:00:00Z' -> '2026-10-20'"""
    if not value:
        return None
    return pd.to_datetime(value).strftime('%Y-%m-%d')


def fmt_datetime(value) -> str | None:
    """'2026-10-20T21:14:43Z' -> '2026-10-20 21:14:43'"""
    if not value:
        return None
    return pd.to_datetime(value).strftime('%Y-%m-%d %H:%M:%S')
