"""Хранилища снапшотов цен и алертов.

Абстракция + реальный Google Sheets + локальный CSV. Ядро не зависит от
``gspread``: импорт ленивый, поэтому demo/тесты идут на чистом stdlib.
"""
from __future__ import annotations

import csv
import os
from abc import ABC, abstractmethod
from pathlib import Path

from .models import ALERT_HEADER, SNAPSHOT_HEADER, Alert, PriceSnapshot


class TrackerStorage(ABC):
    """Куда пишем снапшоты цен и сработавшие алерты."""

    @abstractmethod
    def append_snapshot(self, snapshot: PriceSnapshot) -> None: ...

    @abstractmethod
    def append_alert(self, alert: Alert) -> None: ...

    @abstractmethod
    def count_snapshots(self) -> int: ...

    @abstractmethod
    def count_alerts(self) -> int: ...


class CsvFileStorage(TrackerStorage):
    """Локальный мок для демо/тестов/офлайн-режима: два CSV-файла рядом."""

    def __init__(self, snapshots_path: str | Path = "snapshots.csv", alerts_path: str | Path = "alerts.csv"):
        self.snapshots_path = Path(snapshots_path)
        self.alerts_path = Path(alerts_path)
        self._ensure_header(self.snapshots_path, SNAPSHOT_HEADER)
        self._ensure_header(self.alerts_path, ALERT_HEADER)

    @staticmethod
    def _ensure_header(path: Path, header: list[str]) -> None:
        if not path.exists() or path.stat().st_size == 0:
            with path.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(header)

    def append_snapshot(self, snapshot: PriceSnapshot) -> None:
        with self.snapshots_path.open("a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(snapshot.as_row())

    def append_alert(self, alert: Alert) -> None:
        with self.alerts_path.open("a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(alert.as_row())

    def _row_count(self, path: Path) -> int:
        with path.open("r", newline="", encoding="utf-8") as f:
            return max(0, sum(1 for _ in f) - 1)  # минус шапка

    def count_snapshots(self) -> int:
        return self._row_count(self.snapshots_path)

    def count_alerts(self) -> int:
        return self._row_count(self.alerts_path)


class GoogleSheetsStorage(TrackerStorage):
    """Реальное хранилище: дописывает строки в Google Sheet через сервис-аккаунт.

    Требует пакета ``gspread`` и JSON-ключа сервис-аккаунта (см. .env.example).
    Таблица должна быть расшарена на email сервис-аккаунта. Держит два листа:
    один для снапшотов цен, второй для алертов.
    """

    def __init__(
        self,
        creds_file: str,
        spreadsheet_id: str,
        snapshots_worksheet: str = "Снапшоты",
        alerts_worksheet: str = "Алерты",
    ):
        import gspread  # ленивый импорт — нужен только в проде

        gc = gspread.service_account(filename=creds_file)
        sh = gc.open_by_key(spreadsheet_id)
        self._snapshots_ws = self._open_or_create(sh, snapshots_worksheet, SNAPSHOT_HEADER)
        self._alerts_ws = self._open_or_create(sh, alerts_worksheet, ALERT_HEADER)

    @staticmethod
    def _open_or_create(sh, title: str, header: list[str]):
        import gspread

        try:
            ws = sh.worksheet(title)
        except gspread.WorksheetNotFound:
            ws = sh.add_worksheet(title=title, rows=1000, cols=len(header))
        if not ws.row_values(1):
            ws.append_row(header, value_input_option="USER_ENTERED")
        return ws

    def append_snapshot(self, snapshot: PriceSnapshot) -> None:
        self._snapshots_ws.append_row(snapshot.as_row(), value_input_option="USER_ENTERED")

    def append_alert(self, alert: Alert) -> None:
        self._alerts_ws.append_row(alert.as_row(), value_input_option="USER_ENTERED")

    def count_snapshots(self) -> int:
        return max(0, len(self._snapshots_ws.col_values(1)) - 1)

    def count_alerts(self) -> int:
        return max(0, len(self._alerts_ws.col_values(1)) - 1)


def storage_from_env() -> TrackerStorage:
    """Выбор хранилища по переменным окружения (Sheets в проде, CSV в демо/офлайне)."""
    creds = os.getenv("GOOGLE_CREDS_FILE")
    sheet = os.getenv("SPREADSHEET_ID")
    if creds and sheet:
        return GoogleSheetsStorage(
            creds,
            sheet,
            os.getenv("SNAPSHOTS_WORKSHEET", "Снапшоты"),
            os.getenv("ALERTS_WORKSHEET", "Алерты"),
        )
    return CsvFileStorage(
        os.getenv("SNAPSHOTS_FILE", "snapshots.csv"),
        os.getenv("ALERTS_FILE", "alerts.csv"),
    )
