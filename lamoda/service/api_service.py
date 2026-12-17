from typing import Union

import pandas as pd

from lamoda.api_key import ApiKeyManager
from lamoda.contexts.context import ContextLamodaApi, ContextLamodaConvert
from lamoda.strategies.convert_strategies import (
    ConvOrderInfoStrategy, ConvOrderStrategy, ConvAllNomenclaturesStrategy,
)
from lamoda.strategies.request_strategies import (
    ReqOrderInfoStrategy, ReqOrdersStrategy, ReqFullNomenclatureStrategy,
)
from logger import setup_logger

logger = setup_logger('my_app')


def with_strategies(api_strategy=None, convert_strategy=None):
    def decorator(method):
        def wrapper(self, *args, **kwargs):
            if api_strategy is not None:
                self.api_client.strategy = api_strategy()
            if convert_strategy is not None:
                self.converter.strategy = convert_strategy()
            return method(self, *args, **kwargs)
        wrapper.__name__ = method.__name__
        wrapper.__doc__ = method.__doc__
        return wrapper
    return decorator


class APIService:
    """Сервис Lamoda. Публичные методы и форматы результата сохранены от старой версии."""

    def __init__(self, api_key_manager: ApiKeyManager):
        self.api_client = ContextLamodaApi(api_key_manager=api_key_manager)
        self.converter = ContextLamodaConvert()

    @with_strategies(api_strategy=ReqFullNomenclatureStrategy,
                     convert_strategy=ConvAllNomenclaturesStrategy)
    def get_all_nomenclatures(self, skus: list) -> Union[pd.DataFrame, list]:
        nomenclatures = self.api_client.get_info(skus=skus)
        return self.converter.convert_info(nomenclatures)

    @with_strategies(api_strategy=ReqOrdersStrategy, convert_strategy=ConvOrderStrategy)
    def get_orders(self, start_date: str, end_date: str) -> Union[pd.DataFrame, list]:
        orders = self.api_client.get_info(start_date=start_date, end_date=end_date)
        return self.converter.convert_info(orders)

    @with_strategies(api_strategy=ReqOrderInfoStrategy, convert_strategy=ConvOrderInfoStrategy)
    def get_orders_info(self, order_ids: list) -> pd.DataFrame:
        orders_info = []
        logger.info('Всего заказов %s', len(order_ids))
        for index, order_id in enumerate(order_ids, start=1):
            logger.info('Запрос заказа %s/%s', index, len(order_ids))
            orders_info.append(self.api_client.get_info(order_id=order_id))
        return self.converter.convert_info(orders_info)

    def get_orders_info_by_products(self, start_date: str, end_date: str) -> pd.DataFrame:
        order_ids = self.get_orders(start_date, end_date)
        if not order_ids:
            # Возвращаем пустой DataFrame с колонками ожидаемого контракта.
            return pd.DataFrame(columns=list(self.converter_columns()))
        return self.get_orders_info(order_ids)

    @staticmethod
    def converter_columns():
        from dataclasses import asdict
        from lamoda.dto.columns_main_dto import ColumnsMainDTO
        return asdict(ColumnsMainDTO()).values()
