"""Клиент BingX: публичный market-data API (без ключа) + приватный account API
(с ключом, для реальных сделок аккаунта).

Публичная часть (``get_price``, ``get_ticker``, ``get_klines``) реально
проверена live-запросами к ``https://open-api.bingx.com`` (см. README,
раздел "Проверка публичного API"). Ключ не нужен вообще.

Приватная часть (``get_account_balance``, ``get_positions``,
``get_order_history``) реализована по официальной схеме подписи BingX
(HMAC-SHA256 над отсортированной query-строкой + заголовок
``X-BX-APIKEY``) и эндпоинты подтверждены как существующие: без ключа
BingX отвечает кодом 100413 "Incorrect apiKey" (а не 404), то есть роутинг
и формат запроса верные. Полный сценарий с реальным аккаунтом не
прогонялся — ключей клиента нет. Подключение своего ключа: см. README.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from urllib.parse import urlencode

import requests

from .models import PriceSnapshot

BASE_URL = "https://open-api.bingx.com"


class BingXError(RuntimeError):
    """Ошибка ответа BingX (сеть ok, но code != 0) или проблема запроса."""


class BingXAuthError(BingXError):
    """Приватный метод вызван без api_key/api_secret."""


class BingXClient:
    """Тонкая обёртка над REST API BingX.

    Публичные методы (``get_price``, ``get_ticker``, ``get_klines``) не
    требуют ключей — используют market-data эндпоинты BingX Perpetual
    Swap V2. Приватные методы требуют ``api_key``/``api_secret``
    (см. https://bingx.com/en/account/api) и поднимают ``BingXAuthError``,
    если их нет.
    """

    def __init__(
        self,
        api_key: str | None = None,
        api_secret: str | None = None,
        base_url: str = BASE_URL,
        timeout: float = 10.0,
        session: requests.Session | None = None,
    ):
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._session = session or requests.Session()

    # ------------------------------------------------------------------
    # Публичный market-data API — БЕЗ ключа
    # ------------------------------------------------------------------

    def get_price(self, symbol: str) -> float:
        """Последняя цена пары. GET /openApi/swap/v2/quote/price"""
        data = self._public_get("/openApi/swap/v2/quote/price", {"symbol": symbol})
        return float(data["price"])

    def get_ticker(self, symbol: str) -> PriceSnapshot:
        """24-часовой тикер пары -> PriceSnapshot.

        GET /openApi/swap/v2/quote/ticker
        """
        data = self._public_get("/openApi/swap/v2/quote/ticker", {"symbol": symbol})
        return self._parse_ticker(symbol, data)

    def get_klines(self, symbol: str, interval: str = "1h", limit: int = 50) -> list[dict]:
        """Свечи пары. GET /openApi/swap/v2/quote/klines

        Возвращает список словарей ``{open, close, high, low, volume, time}``
        в хронологическом порядке (как отдаёт биржа).
        """
        data = self._public_get(
            "/openApi/swap/v2/quote/klines",
            {"symbol": symbol, "interval": interval, "limit": limit},
        )
        return data if isinstance(data, list) else []

    @staticmethod
    def _parse_ticker(symbol: str, data: dict) -> PriceSnapshot:
        """Разобрать сырой ответ /quote/ticker в PriceSnapshot.

        Вынесено в staticmethod, чтобы тесты гоняли парсинг на записанном
        реальном JSON без сети.
        """
        return PriceSnapshot(
            symbol=symbol,
            price=float(data["lastPrice"]),
            change_pct_24h=float(data["priceChangePercent"]) if data.get("priceChangePercent") not in (None, "") else None,
            high_24h=float(data["highPrice"]) if data.get("highPrice") not in (None, "") else None,
            low_24h=float(data["lowPrice"]) if data.get("lowPrice") not in (None, "") else None,
            volume_24h=float(data["volume"]) if data.get("volume") not in (None, "") else None,
            source="bingx",
        )

    def _public_get(self, path: str, params: dict) -> dict | list:
        resp = self._session.get(f"{self.base_url}{path}", params=params, timeout=self.timeout)
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("code") != 0:
            raise BingXError(f"BingX {path}: code={payload.get('code')} msg={payload.get('msg')}")
        return payload["data"]

    # ------------------------------------------------------------------
    # Приватный account/trade API — ТРЕБУЕТ api_key/api_secret
    # ------------------------------------------------------------------

    def get_account_balance(self) -> dict:
        """Баланс фьючерсного аккаунта. GET /openApi/swap/v2/user/balance"""
        return self._private_get("/openApi/swap/v2/user/balance")

    def get_positions(self, symbol: str | None = None) -> list[dict]:
        """Открытые позиции. GET /openApi/swap/v2/user/positions"""
        params = {"symbol": symbol} if symbol else {}
        data = self._private_get("/openApi/swap/v2/user/positions", params)
        return data if isinstance(data, list) else []

    def get_order_history(self, symbol: str, limit: int = 50) -> list[dict]:
        """История ордеров по паре. GET /openApi/swap/v2/trade/allOrders"""
        data = self._private_get(
            "/openApi/swap/v2/trade/allOrders", {"symbol": symbol, "limit": limit}
        )
        if isinstance(data, dict):
            return data.get("orders", [])
        return data if isinstance(data, list) else []

    def _sign(self, params: dict) -> dict:
        signed = dict(params)
        signed["timestamp"] = int(time.time() * 1000)
        query = urlencode(sorted(signed.items()))
        signature = hmac.new(
            self.api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        signed["signature"] = signature
        return signed

    def _private_get(self, path: str, params: dict | None = None) -> dict | list:
        if not self.api_key or not self.api_secret:
            raise BingXAuthError(
                f"{path} — приватный эндпоинт, нужен api_key/api_secret. "
                "См. README, раздел 'Подключение реального BingX-ключа'."
            )
        signed_params = self._sign(params or {})
        headers = {"X-BX-APIKEY": self.api_key}
        resp = self._session.get(
            f"{self.base_url}{path}", params=signed_params, headers=headers, timeout=self.timeout
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("code") != 0:
            raise BingXError(f"BingX {path}: code={payload.get('code')} msg={payload.get('msg')}")
        return payload["data"]
