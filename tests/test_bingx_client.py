"""Тесты BingXClient: парсинг реальных ответов API + обработка ошибок.

Сеть не используется — HTTP-сессия подменяется фейком, возвращающим ЗАПИСАННЫЕ
реальные ответы BingX (см. комментарии — сняты curl-запросом к
open-api.bingx.com при разработке, см. README).
"""
from __future__ import annotations

import pytest

from tracker.bingx_client import BingXAuthError, BingXClient, BingXError
from tracker.models import PriceSnapshot

# Реальный ответ GET /openApi/swap/v2/quote/price?symbol=BTC-USDT
REAL_PRICE_RESPONSE = {
    "code": 0, "msg": "",
    "data": {"symbol": "BTC-USDT", "price": "61568.5", "time": 1783523805913},
}

# Реальный ответ GET /openApi/swap/v2/quote/ticker?symbol=BTC-USDT
REAL_TICKER_RESPONSE = {
    "code": 0, "msg": "",
    "data": {
        "symbol": "BTC-USDT", "priceChange": "-2012.2", "priceChangePercent": "-3.16",
        "lastPrice": "61568.6", "lastQty": "0.1000", "highPrice": "64224.7",
        "lowPrice": "61550.1", "volume": "18882.4400", "quoteVolume": "1184982807.87",
        "openPrice": "63580.8", "openTime": 1783523694940, "closeTime": 1783523806035,
        "askPrice": "61569.3", "askQty": "1.5857", "bidPrice": "61568.5", "bidQty": "0.7288",
    },
}

# Реальный ответ GET /openApi/swap/v2/quote/klines?symbol=BTC-USDT&interval=1h&limit=3
REAL_KLINES_RESPONSE = {
    "code": 0, "msg": "",
    "data": [
        {"open": "61935.3", "close": "61924.2", "high": "62062.9", "low": "61616.0", "volume": "1618.4196", "time": 1783515600000},
        {"open": "61922.0", "close": "61868.1", "high": "62150.0", "low": "61678.9", "volume": "1496.9441", "time": 1783519200000},
        {"open": "61868.0", "close": "61568.6", "high": "61899.0", "low": "61550.1", "volume": "625.7805", "time": 1783522800000},
    ],
}

# Реальный ответ приватного эндпоинта без валидного ключа (проверено live —
# код 100413 подтверждает, что путь /openApi/swap/v2/user/balance существует
# и требует подписи, а не 404).
REAL_AUTH_ERROR_RESPONSE = {
    "code": 100413,
    "msg": "Incorrect apiKey, please check your valid api key in https://bingx.com/en/account/api",
    "timestamp": 1783523927234,
}


class _FakeResponse:
    def __init__(self, payload: dict, status: int = 200):
        self._payload = payload
        self.status_code = status

    def json(self) -> dict:
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _FakeSession:
    """Подменяет requests.Session.get, отдаёт заранее заданный payload."""

    def __init__(self, payload: dict, status: int = 200):
        self.payload = payload
        self.status = status
        self.calls: list[tuple[str, dict, dict | None]] = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, params or {}, headers))
        return _FakeResponse(self.payload, self.status)


# ---------------------------------------------------------------------------
# Публичные методы
# ---------------------------------------------------------------------------

def test_get_price_parses_real_response():
    session = _FakeSession(REAL_PRICE_RESPONSE)
    client = BingXClient(session=session)

    price = client.get_price("BTC-USDT")

    assert price == pytest.approx(61568.5)
    assert session.calls[0][1]["symbol"] == "BTC-USDT"


def test_get_ticker_parses_real_response_into_snapshot():
    session = _FakeSession(REAL_TICKER_RESPONSE)
    client = BingXClient(session=session)

    snapshot = client.get_ticker("BTC-USDT")

    assert isinstance(snapshot, PriceSnapshot)
    assert snapshot.symbol == "BTC-USDT"
    assert snapshot.price == pytest.approx(61568.6)
    assert snapshot.change_pct_24h == pytest.approx(-3.16)
    assert snapshot.high_24h == pytest.approx(64224.7)
    assert snapshot.low_24h == pytest.approx(61550.1)
    assert snapshot.volume_24h == pytest.approx(18882.44)
    assert snapshot.source == "bingx"


def test_get_klines_parses_real_response():
    session = _FakeSession(REAL_KLINES_RESPONSE)
    client = BingXClient(session=session)

    klines = client.get_klines("BTC-USDT", interval="1h", limit=3)

    assert len(klines) == 3
    assert klines[0]["open"] == "61935.3"
    assert klines[-1]["close"] == "61568.6"


def test_public_get_raises_on_nonzero_code():
    session = _FakeSession({"code": 80014, "msg": "Invalid parameters"})
    client = BingXClient(session=session)

    with pytest.raises(BingXError):
        client.get_price("NOT-A-SYMBOL")


# ---------------------------------------------------------------------------
# Приватные методы
# ---------------------------------------------------------------------------

def test_private_method_without_keys_raises_auth_error():
    client = BingXClient(session=_FakeSession(REAL_AUTH_ERROR_RESPONSE))

    with pytest.raises(BingXAuthError):
        client.get_account_balance()


def test_private_method_with_bad_key_surfaces_bingx_error():
    """С ключом запрос уходит подписанным; сервер (тут — фейк с реальным телом
    ответа BingX на неверный ключ) возвращает code=100413 -> BingXError."""
    session = _FakeSession(REAL_AUTH_ERROR_RESPONSE)
    client = BingXClient(api_key="bad", api_secret="bad", session=session)

    with pytest.raises(BingXError):
        client.get_account_balance()

    # запрос был подписан: signature/timestamp/заголовок X-BX-APIKEY присутствуют
    url, params, headers = session.calls[0]
    assert "signature" in params
    assert "timestamp" in params
    assert headers["X-BX-APIKEY"] == "bad"


def test_sign_is_deterministic_for_fixed_timestamp(monkeypatch):
    client = BingXClient(api_key="k", api_secret="s")
    monkeypatch.setattr("tracker.bingx_client.time.time", lambda: 1000.0)

    signed = client._sign({"symbol": "BTC-USDT"})

    assert signed["timestamp"] == 1000000
    assert isinstance(signed["signature"], str) and len(signed["signature"]) == 64  # hex sha256
