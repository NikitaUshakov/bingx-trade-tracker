"""AlertEngine — чистая логика "когда движение цены считать алертом".

Не знает ни про BingX, ни про Sheets/Telegram: на вход снапшот, на выход
либо ``None``, либо готовый ``Alert``. Поэтому тестируется без сети.

Схема: держим последний увиденный снапшот по каждой паре. Новый опрос
сравнивается с предыдущим (poll-to-poll, не 24-часовое окно биржи) — так
демо и тесты не зависят от реальной волатильности рынка в момент запуска.
"""
from __future__ import annotations

from .models import Alert, AlertRule, PriceSnapshot


class AlertEngine:
    """Отслеживает пары по правилам и решает, когда выпустить алерт."""

    def __init__(self, rules: list[AlertRule]):
        self.rules: dict[str, AlertRule] = {r.symbol: r for r in rules}
        self._last: dict[str, PriceSnapshot] = {}

    def check(self, snapshot: PriceSnapshot) -> Alert | None:
        """Обновить состояние парой snapshot; вернуть Alert, если условие сработало.

        Первый опрос по паре всегда только запоминается (не с чем сравнивать).
        """
        rule = self.rules.get(snapshot.symbol)
        previous = self._last.get(snapshot.symbol)
        self._last[snapshot.symbol] = snapshot

        if rule is None or previous is None or previous.price <= 0:
            return None

        change_pct = (snapshot.price - previous.price) / previous.price * 100
        if not rule.matches(change_pct):
            return None

        return Alert(
            symbol=snapshot.symbol,
            from_price=previous.price,
            to_price=snapshot.price,
            change_pct=change_pct,
            threshold_pct=rule.threshold_pct,
        )

    def reset(self, symbol: str | None = None) -> None:
        """Сбросить память по паре (или по всем), напр. после алерта —
        чтобы не спамить на каждом последующем опросе тем же движением.
        """
        if symbol is None:
            self._last.clear()
        else:
            self._last.pop(symbol, None)
