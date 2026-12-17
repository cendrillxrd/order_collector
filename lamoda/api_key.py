import os
from datetime import datetime, timedelta
from typing import Optional, Literal

import requests
from dotenv import load_dotenv, set_key

from lamoda.lamoda_config import (
    CLIENT_ID, CLIENT_SECRET,
    CLIENT_ID_SMART_PREMIUM, CLIENT_SECRET_SMART_PREMIUM,
    LamodaUrlKey, BASE_URLS,
)


class ApiKeyManager:
    """Хранит и обновляет отдельный токен для каждого магазина Lamoda."""

    KEY_LIFETIME_HOURS = 24
    TOKEN_ENDPOINT = '/auth/token'

    def __init__(self, market_type: Literal['ufo', 'smart_premium'], env_file: str = '.env'):
        if market_type not in ('ufo', 'smart_premium'):
            raise ValueError("market_type должен быть 'ufo' или 'smart_premium'")

        self.market_type = market_type
        self.env_file = env_file
        self.api_key_name = 'API_KEY' if market_type == 'ufo' else 'API_KEY_SMART_PREMIUM'
        self.created_at_name = f'{self.api_key_name}_CREATED_AT'
        self.key: Optional[str] = None
        self.created_at: Optional[datetime] = None

        if not os.path.exists(self.env_file):
            open(self.env_file, 'a', encoding='utf-8').close()
        load_dotenv(self.env_file, override=False)
        self._initialize_key()

    def _initialize_key(self) -> None:
        if self._should_renew():
            self._renew_key()
        else:
            self._load_existing_key()

    def _should_renew(self) -> bool:
        existing_key = os.getenv(self.api_key_name)
        created_at_str = os.getenv(self.created_at_name)
        if not existing_key or not created_at_str:
            return True
        try:
            created_at = datetime.fromisoformat(created_at_str)
            return datetime.now() - created_at > timedelta(hours=self.KEY_LIFETIME_HOURS)
        except (ValueError, TypeError):
            return True

    def _load_existing_key(self) -> None:
        self.key = os.getenv(self.api_key_name)
        created_at_str = os.getenv(self.created_at_name)
        try:
            self.created_at = datetime.fromisoformat(created_at_str) if created_at_str else None
        except ValueError:
            self.key = None
            self.created_at = None

    def _fetch_token_from_api(self) -> str:
        if self.market_type == 'ufo':
            client_id, client_secret = CLIENT_ID, CLIENT_SECRET
        else:
            client_id, client_secret = CLIENT_ID_SMART_PREMIUM, CLIENT_SECRET_SMART_PREMIUM

        if not client_id or not client_secret:
            raise ValueError(f'Не заданы CLIENT_ID/CLIENT_SECRET для магазина {self.market_type}')

        url = f'{BASE_URLS[LamodaUrlKey.LIVE]}{self.TOKEN_ENDPOINT}'
        response = requests.get(
            url,
            params={
                'client_id': client_id,
                'client_secret': client_secret,
                'grant_type': 'client_credentials',
            },
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        token = data.get('access_token')
        if not token:
            raise RuntimeError(f'access_token отсутствует в ответе Lamoda: {data}')
        return token

    def _renew_key(self) -> None:
        self.key = self._fetch_token_from_api()
        self.created_at = datetime.now()
        self._save_to_environment()

    def _save_to_environment(self) -> None:
        set_key(self.env_file, self.api_key_name, self.key)
        set_key(self.env_file, self.created_at_name, self.created_at.isoformat())
        os.environ[self.api_key_name] = self.key
        os.environ[self.created_at_name] = self.created_at.isoformat()

    def get_key(self) -> str:
        if not self.key:
            raise ValueError(f'API ключ {self.api_key_name} не инициализирован')
        return self.key

    def force_renew(self) -> None:
        self._renew_key()
