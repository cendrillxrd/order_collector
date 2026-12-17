import time
from abc import ABC, abstractmethod
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from lamoda.dto.request_lamoda_config import RequestLamodaConfig
from lamoda.dto.order_dto import OrderDTO
from lamoda.dto.nomenclature_dto import NomenclatureDTO
from lamoda.lamoda_config import (
    TIME_SLEEP_ORDER, TIME_SLEEP_ORDER_INFO, TIME_SLEEP_NOMENCLATURES,
    LamodaUrlKey, get_seller_id,
)
from lamoda.workers.api_client import APIClient, Client
from logger import setup_logger

logger = setup_logger('my_app')
MSK = ZoneInfo('Europe/Moscow')


class RequestStrategy(ABC):
    @abstractmethod
    def get_info(self, client: Client, **kwargs):
        raise NotImplementedError


def _utc_iso(date_value: datetime) -> str:
    return date_value.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _get_api_date_range(start_date: str, end_date: str) -> tuple[str, str]:
    """Переводит старый включительный диапазон дат (МСК) в UTC [from, to)."""
    start = datetime.strptime(start_date, '%Y-%m-%d').replace(tzinfo=MSK)
    end_exclusive = datetime.strptime(end_date, '%Y-%m-%d').replace(tzinfo=MSK) + timedelta(days=1)
    return _utc_iso(start), _utc_iso(end_exclusive)


class ReqOrdersStrategy(RequestStrategy):
    """Получение заказов через GET /v2/orders с пагинацией и окнами до 30 дней."""

    endpoint = '/v2/orders'
    url_key = LamodaUrlKey.PUBLIC
    MAX_RANGE_DAYS = 30

    def _fetch_chunk(self, client: APIClient, seller_id: int,
                     chunk_start: datetime, chunk_end: datetime) -> list[dict]:
        # chunk_end включителен; API получает полуоткрытый интервал [from, to).
        created_from = _utc_iso(chunk_start.replace(tzinfo=MSK))
        created_to = _utc_iso((chunk_end + timedelta(days=1)).replace(tzinfo=MSK))
        params = asdict(OrderDTO(
            sellerId=seller_id,
            createdAtFrom=created_from,
            createdAtTo=created_to,
        ))
        config = RequestLamodaConfig(
            method='GET', url_key=self.url_key, endpoint=self.endpoint, params=params,
        )
        response = client.make_request(config)
        result = list(response.get('orders', []))
        total_pages = int(response.get('meta', {}).get('totalPages', 1) or 1)
        logger.info('Заказы %s—%s: страниц %s', chunk_start.date(), chunk_end.date(), total_pages)

        for page in range(2, total_pages + 1):
            time.sleep(TIME_SLEEP_ORDER)
            config.params['page'] = page
            page_response = client.make_request(config)
            result.extend(page_response.get('orders', []))
            logger.info('Загружено страниц заказов: %s/%s', page, total_pages)
        return result

    def get_info(
        self,
        client: APIClient,
        start_date: str | None = None,
        end_date: str | None = None,
        date_str: str | None = None,
        period: Literal['day', 'month'] = 'day',
        **kwargs,
    ) -> list[dict]:
        market_type = client.api_key_manager.market_type
        seller_id = get_seller_id(market_type)

        if start_date and end_date:
            first_day = datetime.strptime(start_date, '%Y-%m-%d').date()
            last_day = datetime.strptime(end_date, '%Y-%m-%d').date()
        elif date_str:
            last_day = datetime.strptime(date_str, '%Y-%m-%d').date()
            days = 1 if period == 'day' else self.MAX_RANGE_DAYS
            first_day = last_day - timedelta(days=days - 1)
        else:
            last_day = datetime.now(MSK).date()
            first_day = last_day

        if first_day > last_day:
            raise ValueError(f'Начальная дата {first_day} позже конечной {last_day}')

        logger.info('Запрос заказов Lamoda v2: %s — %s, sellerId=%s', first_day, last_day, seller_id)
        result = []
        chunk_start = first_day
        while chunk_start <= last_day:
            chunk_end = min(chunk_start + timedelta(days=self.MAX_RANGE_DAYS - 1), last_day)
            result.extend(self._fetch_chunk(
                client,
                seller_id,
                datetime.combine(chunk_start, datetime.min.time()),
                datetime.combine(chunk_end, datetime.min.time()),
            ))
            chunk_start = chunk_end + timedelta(days=1)
        return result


class ReqOrderInfoStrategy(RequestStrategy):
    """Получение подробной информации о заказе через GET /v2/orders/{id}."""

    endpoint = '/v2/orders'
    url_key = LamodaUrlKey.PUBLIC

    def get_info(self, client: APIClient, **kwargs):
        order_id = kwargs.get('order_id')
        if order_id is None:
            raise ValueError('order_id обязателен')
        seller_id = get_seller_id(client.api_key_manager.market_type)
        logger.info('Запрос подробной информации о заказе %s', order_id)
        time.sleep(TIME_SLEEP_ORDER_INFO)
        config = RequestLamodaConfig(
            method='GET',
            url_key=self.url_key,
            endpoint=f'{self.endpoint}/{order_id}',
            params={'sellerId': seller_id},
        )
        return client.make_request(config)




class ReqFullNomenclatureStrategy(RequestStrategy):
    """Получает номенклатуру v2 только по указанным SKU."""

    endpoint = '/v2/nomenclatures'
    url_key = LamodaUrlKey.PUBLIC

    BATCH_SIZE = 50

    def get_info(self, client: APIClient, **kwargs) -> list[dict]:
        requested_skus = sorted({
            str(sku).strip()
            for sku in (kwargs.get('skus') or [])
            if sku is not None and str(sku).strip()
        })

        if not requested_skus:
            return []

        seller_id = get_seller_id(
            client.api_key_manager.market_type
        )

        result = []

        total_batches = (
            len(requested_skus) + self.BATCH_SIZE - 1
        ) // self.BATCH_SIZE

        for batch_index, start in enumerate(
            range(0, len(requested_skus), self.BATCH_SIZE),
            start=1,
        ):
            batch_skus = requested_skus[
                start:start + self.BATCH_SIZE
            ]

            logger.info(
                'Запрос номенклатуры: пакет %s/%s, SKU=%s',
                batch_index,
                total_batches,
                len(batch_skus),
            )

            params = asdict(
                NomenclatureDTO(
                    sellerId=seller_id,
                    externalSku=batch_skus,
                )
            )

            config = RequestLamodaConfig(
                method='GET',
                url_key=self.url_key,
                endpoint=self.endpoint,
                params=params,
            )

            # Первая страница
            response = client.make_request(config)

            batch_result = list(
                response.get('nomenclatures', [])
            )

            total_pages = int(
                response.get('meta', {}).get('totalPages', 1) or 1
            )

            logger.info(
                'Пакет %s/%s: страниц %s',
                batch_index,
                total_batches,
                total_pages,
            )

            # Остальные страницы
            for page in range(2, total_pages + 1):
                time.sleep(TIME_SLEEP_NOMENCLATURES)

                config.params['page'] = page

                page_response = client.make_request(config)

                batch_result.extend(
                    page_response.get('nomenclatures', [])
                )

                logger.info(
                    'Пакет %s/%s: загружена страница %s/%s',
                    batch_index,
                    total_batches,
                    page,
                    total_pages,
                )

            result.extend(batch_result)

            logger.info(
                'Пакет %s/%s завершён: получено позиций %s',
                batch_index,
                total_batches,
                len(batch_result),
            )

            # Пауза между пакетами
            if batch_index < total_batches:
                time.sleep(TIME_SLEEP_NOMENCLATURES)

        # Оставляем только запрошенные SKU
        requested_sku_set = set(requested_skus)

        result = [
            item for item in result
            if str(item.get('externalSku', '')).strip()
            in requested_sku_set
        ]

        logger.info(
            'Загрузка номенклатуры завершена: '
            'запрошено SKU=%s, получено позиций=%s',
            len(requested_skus),
            len(result),
        )

        return result

