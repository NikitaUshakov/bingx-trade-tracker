"""Доменные модели: снапшот цены, правило алерта, сработавший алерт.

Только stdlib — модуль не тянет ни ``requests``, ни ``gspread``, поэтому
логика алертов тестируется и импортируется без сети и без ключей.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class PriceSnapshot:
    """Один опрос цены по одной паре в один момент времени."""

    symbol: str                     # напр. "BTC-USDT"
    price: float                    # последняя цена
    change_pct_24h: float | None = None   # 24ч изменение с биржи (справочно)
    high_24h: float | None = None
    low_24h: float | None = None
    volume_24h: float | None = None
    source: str = "bingx"           # "bingx" | "mock" — откуда взяты данные
    taken_at: str = ""              # ISO-таймстамп опроса (UTC)

    def __post_init__(self) -> None:
        if not self.taken_at:
            self.taken_at = _utc_now_iso()

    def as_row(self) -> list:
        """Порядок колонок для CSV / Google Sheets."""
        return [
            self.taken_at, self.symbol, self.price,
            self.change_pct_24h, self.high_24h, self.low_24h,
            self.volume_24h, self.source,
        ]

    def as_dict(self) -> dict:
        return asdict(self)


SNAPSHOT_HEADER = [
    "Время (UTC)", "Пара", "Цена", "Изм. 24ч %", "Макс 24ч", "Мин 24ч",
    "Объём 24ч", "Источник",
]


@dataclass
class AlertRule:
    """Условие алерта: движение цены пары между двумя опросами >= порога."""

    symbol: str
    threshold_pct: float            # положительное число, напр. 1.5 == 1.5%
    direction: str = "both"         # "up" | "down" | "both"

    def matches(self, change_pct: float) -> bool:
        if self.direction == "up":
            return change_pct >= self.threshold_pct
        if self.direction == "down":
            return change_pct <= -self.threshold_pct
        return abs(change_pct) >= self.threshold_pct


@dataclass
class Alert:
    """Сработавший алерт: цена ушла на change_pct% с прошлого опроса."""

    symbol: str
    from_price: float
    to_price: float
    change_pct: float               # знак = направление движения
    threshold_pct: float
    triggered_at: str = ""

    def __post_init__(self) -> None:
        if not self.triggered_at:
            self.triggered_at = _utc_now_iso()

    def as_row(self) -> list:
        return [
            self.triggered_at, self.symbol, self.from_price, self.to_price,
            round(self.change_pct, 4), self.threshold_pct,
        ]

    def as_dict(self) -> dict:
        return asdict(self)

    def format_message(self) -> str:
        arrow = "↑" if self.change_pct >= 0 else "↓"
        sign = "+" if self.change_pct >= 0 else ""
        return (
            f"{arrow} Алерт {self.symbol}\n"
            f"{self.from_price} -> {self.to_price} ({sign}{self.change_pct:.2f}%)\n"
            f"Порог: {self.threshold_pct}% · {self.triggered_at}"
        )


ALERT_HEADER = [
    "Время (UTC)", "Пара", "С цены", "До цены", "Изм. %", "Порог %",
]
