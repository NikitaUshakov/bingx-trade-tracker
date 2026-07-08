"""Уведомления об алертах. Абстракция + Telegram + консольный мок."""
from __future__ import annotations

import os
from abc import ABC, abstractmethod

from .models import Alert


class Notifier(ABC):
    @abstractmethod
    def notify_alert(self, alert: Alert) -> None: ...


class ConsoleNotifier(Notifier):
    """Мок для демо/тестов/офлайн-режима: печатает уведомление в консоль."""

    def notify_alert(self, alert: Alert) -> None:
        print(f"[ALERT] {alert.format_message()}")


class TelegramNotifier(Notifier):
    """Шлёт уведомление через Telegram Bot API (обычный HTTP, без aiogram —

    трекеру не нужен полноценный интерактивный бот, только исходящие
    сообщения).
    """

    API_URL = "https://api.telegram.org"

    def __init__(self, bot_token: str, chat_id: str | int, timeout: float = 10.0):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.timeout = timeout

    def notify_alert(self, alert: Alert) -> None:
        import requests  # ленивый импорт — тот же requests, что и у BingX-клиента

        url = f"{self.API_URL}/bot{self.bot_token}/sendMessage"
        resp = requests.post(
            url,
            json={"chat_id": self.chat_id, "text": alert.format_message()},
            timeout=self.timeout,
        )
        resp.raise_for_status()


def notifier_from_env() -> Notifier:
    """Выбор нотификатора по переменным окружения (Telegram в проде, консоль в демо)."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if token and chat_id:
        return TelegramNotifier(token, chat_id)
    return ConsoleNotifier()
