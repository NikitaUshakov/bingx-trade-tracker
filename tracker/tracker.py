"""TradeTracker — склеивает клиента BingX, движок алертов, хранилище и нотификатор.

Бизнес-логика цикла отделена от конкретного BingX SDK/Sheets/Telegram —
это позволяет гонять ``poll_once`` в тестах и в demo.py на моках, а в
``run.py`` — на реальных компонентах, без изменения кода трекера.
"""
from __future__ import annotations

import logging
import time

from .alerts import AlertEngine
from .bingx_client import BingXClient, BingXError
from .config import TrackerConfig
from .models import Alert, PriceSnapshot
from .notify import Notifier
from .storage import TrackerStorage

logger = logging.getLogger("tracker")


class TradeTracker:
    """Один опрос = снапшот по каждой паре -> запись в хранилище -> проверка алерта."""

    def __init__(
        self,
        client: BingXClient,
        storage: TrackerStorage,
        notifier: Notifier,
        config: TrackerConfig,
        engine: AlertEngine | None = None,
    ):
        self.client = client
        self.storage = storage
        self.notifier = notifier
        self.config = config
        self.engine = engine or AlertEngine(config.build_rules())

    def poll_once(self) -> list[Alert]:
        """Опросить все пары конфига один раз. Вернуть список сработавших алертов.

        Ошибка по одной паре (сеть/лимит биржи) не прерывает опрос остальных.
        """
        fired: list[Alert] = []
        for symbol in self.config.symbols:
            try:
                snapshot = self.client.get_ticker(symbol)
            except (BingXError, Exception) as exc:  # noqa: BLE001 — не роняем весь опрос
                logger.warning("не удалось получить тикер %s: %s", symbol, exc)
                continue
            fired.extend(self.handle_snapshot(snapshot))
        return fired

    def handle_snapshot(self, snapshot: PriceSnapshot) -> list[Alert]:
        """Провести уже полученный снапшот через хранилище+алерты+нотификатор.

        Публичный метод — используется как внутри ``poll_once`` (снапшот с
        биржи), так и напрямую в demo.py (снапшот собран вручную/мокнут).
        """
        self.storage.append_snapshot(snapshot)
        alert = self.engine.check(snapshot)
        if alert is None:
            return []
        self.storage.append_alert(alert)
        self.notifier.notify_alert(alert)
        return [alert]

    def run_forever(self) -> None:
        """Бесконечный цикл опроса с интервалом из конфига. Ctrl+C — плавная остановка."""
        logger.info(
            "старт трекера: пары=%s интервал=%sс порог=%s%%",
            self.config.symbols, self.config.poll_interval_sec, self.config.alert_threshold_pct,
        )
        try:
            while True:
                self.poll_once()
                time.sleep(self.config.poll_interval_sec)
        except KeyboardInterrupt:
            logger.info("остановлено пользователем")


__all__ = ["TradeTracker", "TrackerConfig", "AlertEngine"]
