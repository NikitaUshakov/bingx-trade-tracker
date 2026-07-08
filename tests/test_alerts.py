"""Тесты движка алертов: чистая логика, без сети."""
from __future__ import annotations

from tracker.alerts import AlertEngine
from tracker.models import AlertRule, PriceSnapshot


def _snap(symbol: str, price: float) -> PriceSnapshot:
    return PriceSnapshot(symbol=symbol, price=price)


def test_first_poll_never_fires_alert():
    engine = AlertEngine([AlertRule("BTC-USDT", threshold_pct=1.0)])

    result = engine.check(_snap("BTC-USDT", 100.0))

    assert result is None


def test_move_above_threshold_fires_alert():
    engine = AlertEngine([AlertRule("BTC-USDT", threshold_pct=1.0)])
    engine.check(_snap("BTC-USDT", 100.0))

    alert = engine.check(_snap("BTC-USDT", 102.0))

    assert alert is not None
    assert alert.symbol == "BTC-USDT"
    assert alert.from_price == 100.0
    assert alert.to_price == 102.0
    assert alert.change_pct == 2.0


def test_move_below_threshold_stays_silent():
    engine = AlertEngine([AlertRule("BTC-USDT", threshold_pct=1.0)])
    engine.check(_snap("BTC-USDT", 100.0))

    alert = engine.check(_snap("BTC-USDT", 100.5))

    assert alert is None


def test_direction_up_ignores_drop():
    engine = AlertEngine([AlertRule("BTC-USDT", threshold_pct=1.0, direction="up")])
    engine.check(_snap("BTC-USDT", 100.0))

    alert = engine.check(_snap("BTC-USDT", 95.0))  # -5%, но правило только "up"

    assert alert is None


def test_direction_down_fires_on_drop_only():
    engine = AlertEngine([AlertRule("BTC-USDT", threshold_pct=1.0, direction="down")])
    engine.check(_snap("BTC-USDT", 100.0))

    alert = engine.check(_snap("BTC-USDT", 95.0))

    assert alert is not None
    assert alert.change_pct == -5.0


def test_unknown_symbol_without_rule_never_fires():
    engine = AlertEngine([AlertRule("BTC-USDT", threshold_pct=1.0)])
    engine.check(_snap("DOGE-USDT", 1.0))

    alert = engine.check(_snap("DOGE-USDT", 100.0))  # +9900%, но нет правила

    assert alert is None


def test_reset_forgets_baseline_so_next_poll_is_first_again():
    engine = AlertEngine([AlertRule("BTC-USDT", threshold_pct=1.0)])
    engine.check(_snap("BTC-USDT", 100.0))
    engine.reset("BTC-USDT")

    alert = engine.check(_snap("BTC-USDT", 200.0))  # без баз для сравнения

    assert alert is None


def test_alert_message_contains_key_facts():
    engine = AlertEngine([AlertRule("BTC-USDT", threshold_pct=1.0)])
    engine.check(_snap("BTC-USDT", 100.0))
    alert = engine.check(_snap("BTC-USDT", 103.0))

    message = alert.format_message()

    assert "BTC-USDT" in message
    assert "100.0" in message
    assert "103.0" in message
