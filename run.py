#!/usr/bin/env python3
"""Продакшен-запуск: бесконечный цикл опроса BingX с алертами.

Работает без BingX-ключей (market data публичные). Google Sheets/Telegram —
опционально: без переменных окружения падает в CSV/консоль (см. README).

Запуск:
    pip install -r requirements.txt
    cp .env.example .env   # опционально: настроить пары/порог/Sheets/Telegram
    python3 run.py
"""
from __future__ import annotations

import logging
import os

from tracker.bingx_client import BingXClient
from tracker.config import TrackerConfig
from tracker.notify import notifier_from_env
from tracker.storage import storage_from_env
from tracker.tracker import TradeTracker


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass  # python-dotenv не установлен — читаем переменные окружения как есть

    config = TrackerConfig.from_env()
    # Ключи не обязательны для market-data цикла — передаются на будущее,
    # если понадобятся приватные account-методы клиента.
    client = BingXClient(
        api_key=os.getenv("BINGX_API_KEY") or None,
        api_secret=os.getenv("BINGX_API_SECRET") or None,
    )
    tracker = TradeTracker(client, storage_from_env(), notifier_from_env(), config)
    tracker.run_forever()


if __name__ == "__main__":
    main()
