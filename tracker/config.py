"""Конфиг трекера: список пар, интервал опроса, порог алерта — из окружения."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from .models import AlertRule

DEFAULT_SYMBOLS = ["BTC-USDT", "ETH-USDT", "SOL-USDT"]


@dataclass
class TrackerConfig:
    symbols: list[str] = field(default_factory=lambda: list(DEFAULT_SYMBOLS))
    poll_interval_sec: int = 60
    alert_threshold_pct: float = 1.0
    alert_direction: str = "both"   # "up" | "down" | "both"

    def build_rules(self) -> list[AlertRule]:
        return [
            AlertRule(symbol, self.alert_threshold_pct, self.alert_direction)
            for symbol in self.symbols
        ]

    @classmethod
    def from_env(cls) -> "TrackerConfig":
        symbols_raw = os.getenv("BINGX_SYMBOLS", "")
        symbols = [s.strip() for s in symbols_raw.split(",") if s.strip()] or list(DEFAULT_SYMBOLS)
        return cls(
            symbols=symbols,
            poll_interval_sec=int(os.getenv("POLL_INTERVAL_SEC", "60")),
            alert_threshold_pct=float(os.getenv("ALERT_THRESHOLD_PCT", "1.0")),
            alert_direction=os.getenv("ALERT_DIRECTION", "both"),
        )
