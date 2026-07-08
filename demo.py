#!/usr/bin/env python3
"""Офлайн-совместимое демо: реальный публичный BingX API -> алерт -> CSV/консоль.

Запуск:
    python3 demo.py

Ключей не требует вообще (BingX/Sheets/Telegram). Логика:
  1. Пробует реальный публичный market-data эндпоинт BingX (без ключа).
     Если сеть недоступна — прозрачно падает на встроенный мок с точной
     структурой реального ответа BingX (проверено вручную, см. README).
  2. Строит "первый тик" по трём парам (реальный или мок).
  3. Добавляет синтетический "второй тик" с заданным сдвигом цены —
     чтобы алерт сработал детерминированно, а не зависел от того,
     насколько рынок дёрнется за секунды выполнения демо. Это явно
     помечено в выводе как смоделированный шаг.
  4. Прогоняет оба тика через тот же движок алертов/хранилище/нотификатор,
     что использует прод (tracker/alerts.py, tracker/storage.py, tracker/notify.py).
  5. Печатает алерты в консоль и пишет снапшоты/алерты в CSV во временной папке.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from tracker.bingx_client import BingXClient
from tracker.config import TrackerConfig
from tracker.models import PriceSnapshot
from tracker.notify import ConsoleNotifier
from tracker.storage import CsvFileStorage
from tracker.tracker import TradeTracker

DEMO_SYMBOLS = ["BTC-USDT", "ETH-USDT", "SOL-USDT"]

# Реальный ответ BingX GET /openApi/swap/v2/quote/ticker (структура проверена
# curl-запросом к open-api.bingx.com при разработке этого демо, см. README).
# Используется ТОЛЬКО если публичный API недоступен из текущей сети —
# демо всё равно должно отрабатывать одной командой без интернета.
MOCK_TICKERS = {
    "BTC-USDT": {
        "symbol": "BTC-USDT", "priceChange": "-2012.2", "priceChangePercent": "-3.16",
        "lastPrice": "61568.6", "lastQty": "0.1000", "highPrice": "64224.7",
        "lowPrice": "61550.1", "volume": "18882.4400", "quoteVolume": "1184982807.87",
        "openPrice": "63580.8", "askPrice": "61569.3", "askQty": "1.5857",
        "bidPrice": "61568.5", "bidQty": "0.7288",
    },
    "ETH-USDT": {
        "symbol": "ETH-USDT", "priceChange": "-58.3", "priceChangePercent": "-2.41",
        "lastPrice": "2364.12", "lastQty": "0.5000", "highPrice": "2440.90",
        "lowPrice": "2358.00", "volume": "154302.11", "quoteVolume": "365991422.10",
        "openPrice": "2422.42", "askPrice": "2364.40", "askQty": "3.2000",
        "bidPrice": "2364.10", "bidQty": "1.1000",
    },
    "SOL-USDT": {
        "symbol": "SOL-USDT", "priceChange": "1.84", "priceChangePercent": "1.29",
        "lastPrice": "144.37", "lastQty": "10.0000", "highPrice": "146.20",
        "lowPrice": "141.55", "volume": "980211.5", "quoteVolume": "140873310.4",
        "openPrice": "142.53", "askPrice": "144.40", "askQty": "50.0000",
        "bidPrice": "144.33", "bidQty": "22.0000",
    },
}

# Синтетический сдвиг для "второго тика" (демонстрация алерта). BTC и SOL
# пробивают порог 1.0%, ETH — нет (показываем, что не всё подряд алертит).
SIMULATED_SECOND_TICK_PCT = {
    "BTC-USDT": +2.4,
    "ETH-USDT": +0.3,
    "SOL-USDT": -1.8,
}


class _MockBingXClient:
    """Тот же интерфейс, что и BingXClient.get_ticker, но на встроенных данных.

    Использует ТОТ ЖЕ парсер (BingXClient._parse_ticker), что и live-режим —
    демо проверяет один и тот же код разбора ответа, а не только моковую ветку.
    """

    def get_ticker(self, symbol: str) -> PriceSnapshot:
        snapshot = BingXClient._parse_ticker(symbol, MOCK_TICKERS[symbol])
        snapshot.source = "mock"
        return snapshot


def _probe_live_api(timeout: float = 5.0) -> BingXClient | None:
    """Один быстрый реальный запрос к публичному BingX API. None, если недоступен."""
    client = BingXClient(timeout=timeout)
    try:
        client.get_price("BTC-USDT")
        return client
    except Exception as exc:  # noqa: BLE001 — любой сбой сети/API -> падаем в мок
        print(f"  (публичный API недоступен из этой сети: {exc!r} -> использую мок)")
        return None


def main() -> None:
    print("=" * 72)
    print("  BingX Trade Tracker — офлайн-совместимое демо")
    print("=" * 72)

    print("\n[1/4] Проверяю публичный BingX API (без ключа)...")
    live_client = _probe_live_api()
    if live_client is not None:
        client = live_client
        mode = "LIVE (реальный open-api.bingx.com)"
    else:
        client = _MockBingXClient()
        mode = "MOCK (реальная структура ответа BingX, без сети)"
    print(f"  Режим источника данных: {mode}")

    tmp_dir = Path(tempfile.mkdtemp(prefix="bingx-tracker-demo-"))
    storage = CsvFileStorage(tmp_dir / "snapshots.csv", tmp_dir / "alerts.csv")
    notifier = ConsoleNotifier()
    config = TrackerConfig(symbols=DEMO_SYMBOLS, alert_threshold_pct=1.0, alert_direction="both")
    tracker = TradeTracker(client, storage, notifier, config)

    print(f"\n[2/4] Первый тик — {'реальные' if live_client else 'мок'} цены по {DEMO_SYMBOLS}:")
    first_snapshots: dict[str, PriceSnapshot] = {}
    for symbol in DEMO_SYMBOLS:
        snapshot = client.get_ticker(symbol)
        first_snapshots[symbol] = snapshot
        tracker.handle_snapshot(snapshot)  # снапшот в CSV, алерта быть не может (первый тик)
        print(f"  {symbol:10s} price={snapshot.price:<12} 24ч={snapshot.change_pct_24h}% источник={snapshot.source}")

    print("\n[3/4] Второй тик — СМОДЕЛИРОВАННЫЙ сдвиг цены (демонстрация условия алерта,")
    print("       порог = 1.0%, не зависит от того, шевельнётся ли рынок за секунды демо):")
    total_alerts = 0
    for symbol in DEMO_SYMBOLS:
        base = first_snapshots[symbol]
        shift_pct = SIMULATED_SECOND_TICK_PCT[symbol]
        new_price = round(base.price * (1 + shift_pct / 100), 4)
        second = PriceSnapshot(
            symbol=symbol, price=new_price, change_pct_24h=base.change_pct_24h,
            high_24h=base.high_24h, low_24h=base.low_24h, volume_24h=base.volume_24h,
            source=f"{base.source}+simulated_shift",
        )
        alerts = tracker.handle_snapshot(second)
        total_alerts += len(alerts)
        status = "ALERT" if alerts else "тихо (внутри порога)"
        print(f"  {symbol:10s} {base.price} -> {new_price} ({shift_pct:+.2f}% заданный сдвиг) -> {status}")

    print("\n[4/4] Итог:")
    print(f"  Опрошено пар: {len(DEMO_SYMBOLS)} x 2 тика = {storage.count_snapshots()} снапшотов в CSV")
    print(f"  Сработало алертов: {storage.count_alerts()}")
    print(f"  Снапшоты: {storage.snapshots_path}")
    print(f"  Алерты:   {storage.alerts_path}")
    print("=" * 72)


if __name__ == "__main__":
    main()
