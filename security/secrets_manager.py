"""Centralized secrets facade delegating to OS keyring / environment (never plaintext logs)."""
from __future__ import annotations

import logging
from typing import Optional

from app.config import config

logger = logging.getLogger(__name__)


class SecretsManager:
    """Secure secret lookup/storage facade for providers and integrations."""

    @staticmethod
    def get_secret(name: str) -> Optional[str]:
        return config.get_api_key(name)

    @staticmethod
    def set_secret(name: str, value: str) -> bool:
        try:
            config.set_api_key(name, value)
            return True
        except Exception as exc:
            logger.warning("Failed storing secret '%s': %s", name, exc)
            return False

    @staticmethod
    def redact(value: Optional[str]) -> str:
        if not value:
            return ""
        if len(value) <= 8:
            return "***"
        return f"{value[:3]}...{value[-3:]}"
