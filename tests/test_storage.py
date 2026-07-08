"""Тесты CsvFileStorage: запись снапшотов/алертов, счётчики, шапка файла."""
from __future__ import annotations

import csv

from tracker.models import Alert, PriceSnapshot
from tracker.storage import CsvFileStorage


def test_new_files_get_header_only(tmp_path):
    storage = CsvFileStorage(tmp_path / "snap.csv", tmp_path / "alerts.csv")

    assert storage.count_snapshots() == 0
    assert storage.count_alerts() == 0
    assert (tmp_path / "snap.csv").exists()
    assert (tmp_path / "alerts.csv").exists()


def test_append_snapshot_writes_row_and_increments_count(tmp_path):
    storage = CsvFileStorage(tmp_path / "snap.csv", tmp_path / "alerts.csv")
    snapshot = PriceSnapshot(symbol="BTC-USDT", price=61000.0, change_pct_24h=-1.2)

    storage.append_snapshot(snapshot)

    assert storage.count_snapshots() == 1
    with (tmp_path / "snap.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0][1] == "Пара"          # шапка
    assert rows[1][1] == "BTC-USDT"
    assert rows[1][2] == "61000.0"


def test_append_alert_writes_row_and_increments_count(tmp_path):
    storage = CsvFileStorage(tmp_path / "snap.csv", tmp_path / "alerts.csv")
    alert = Alert(symbol="BTC-USDT", from_price=100.0, to_price=103.0, change_pct=3.0, threshold_pct=1.0)

    storage.append_alert(alert)

    assert storage.count_alerts() == 1
    with (tmp_path / "alerts.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[1][1] == "BTC-USDT"
    assert rows[1][4] == "3.0"


def test_multiple_appends_accumulate(tmp_path):
    storage = CsvFileStorage(tmp_path / "snap.csv", tmp_path / "alerts.csv")
    for price in (100.0, 101.0, 102.5):
        storage.append_snapshot(PriceSnapshot(symbol="ETH-USDT", price=price))

    assert storage.count_snapshots() == 3


def test_reopening_existing_file_does_not_duplicate_header(tmp_path):
    snap_path, alerts_path = tmp_path / "snap.csv", tmp_path / "alerts.csv"
    CsvFileStorage(snap_path, alerts_path).append_snapshot(PriceSnapshot(symbol="BTC-USDT", price=1.0))

    reopened = CsvFileStorage(snap_path, alerts_path)

    assert reopened.count_snapshots() == 1  # не 0 и не задвоено
