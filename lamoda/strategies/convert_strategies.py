from abc import ABC, abstractmethod
from typing import Union
import re
from datetime import datetime
import pandas as pd

from lamoda.lamoda_config import BASE_COLUMNS_NAME
from lamoda.dto.columns_main_dto import ColumnsMainDTO
from lamoda.utils.converters_helpers import money


class ConvertStrategy(ABC):
    def __init__(self):
        self.columns_main = ColumnsMainDTO()

    @abstractmethod
    def do_convert(self, data) -> Union[pd.DataFrame, list]:
        raise NotImplementedError


def _flatten_money(value):
    """Преобразует денежный объект нового API в рубли, сохраняя прочие значения."""
    if isinstance(value, dict) and 'amount' in value:
        return money(value)
    return value

def _date_from_order_id(order_id):
    if not order_id:
        return None

    match = re.match(r'[A-Z]{2}(\d{6})-', str(order_id).strip().upper())
    if not match:
        return None

    try:
        return datetime.strptime(match.group(1), '%y%m%d').strftime('%Y-%m-%d')
    except ValueError:  # цифры не образуют реальную дату, например 261340
        return None

# def _format_date(value):
#     if not value:
#         return None
#     return pd.to_datetime(value).strftime('%Y-%m-%d')


def _format_datetime(value):
    if not value:
        return None
    return pd.to_datetime(value).strftime('%Y-%m-%d %H:%M:%S')


class ConvOrderStrategy(ConvertStrategy):
    def do_convert(self, data: list[dict]) -> list:
        return [order['id'] for order in data if order.get('id') is not None]


class ConvAllNomenclaturesStrategy(ConvertStrategy):
    """Приводит номенклатуру v2 к прежнему контракту: SKU продавца + бренд."""

    def do_convert(self, data: list[dict]) -> pd.DataFrame:
        rows = [
            {
                self.columns_main.sku: item.get('externalSku'),
                self.columns_main.brand: item.get('brand'),
            }
            for item in data
        ]
        return pd.DataFrame(rows, columns=[self.columns_main.sku, self.columns_main.brand])


class ConvOrderInfoStrategy(ConvertStrategy):
    """Преобразует заказ v2 в прежнюю плоскую таблицу для БД и агрегаций."""

    def do_convert(self, data: list[dict]) -> pd.DataFrame:
        rows = []
        for order in data:
            delivery = order.get('deliveryMethod') or {}
            shipping_name = delivery.get('shippingMethodName') or ''
            city_parts = shipping_name.split(' | ')
            city = city_parts[1] if len(city_parts) > 1 else None
            shipping_method_code = delivery.get('shippingMethodCode')

            partner = order.get('partner') or {}
            shop_name = order.get('shopName') or partner.get('shopName') or 'MARC CONY'

            for raw_item in order.get('items') or []:
                item = {key: _flatten_money(value) for key, value in raw_item.items()}

                # В v2 sku — внутренний артикул Lamoda, externalSku — артикул продавца.
                # В старом формате колонка «Артикул товара» содержала именно артикул продавца.
                lamoda_sku = item.pop('sku', None)
                seller_sku = item.pop('externalSku', None)
                item['sku'] = seller_sku
                if lamoda_sku is not None:
                    item['lamodaSku'] = lamoda_sku

                item['status_product'] = item.pop('status', None)
                item['id_item_order'] = item.pop('id', None)

                row = {
                    self.columns_main.shop_name: shop_name,
                    self.columns_main.id: order.get('id'),
                    self.columns_main.payment_method: order.get('paymentMethod'),
                    self.columns_main.status: order.get('status'),
                    self.columns_main.created_at: _date_from_order_id(order.get('id')),
                    self.columns_main.updated_at: _format_datetime(order.get('updatedAt')),
                    self.columns_main.shipping_method_code: shipping_method_code,
                    self.columns_main.city: city,
                }
                row.update(item)
                rows.append(row)

        df = pd.DataFrame(rows)
        rename = {source: target for source, target in BASE_COLUMNS_NAME.items() if source in df.columns}
        return df.rename(columns=rename)
