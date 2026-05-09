"""Unit tests for ``infrastructure/config.AtlassianConfig.from_environment``."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from atlassiancli.infrastructure.config import AtlassianConfig

# ---------------------------------------------------------------------------
# All Atlassian credential / endpoint env-var names the loader recognises,
# in priority order. Every test patches ``os.environ`` so it has full control
# over what the loader sees.
# ---------------------------------------------------------------------------

_TOKEN_NAMES = ("ATLASSIAN_TOKEN", "ATLASSIAN_API_TOKEN", "atlassian_API_key")
_URL_NAMES = ("Atlassian_ORGANIZATION_URL", "ATLASSIAN_URL")
_EMAIL_NAMES = ("ATLASSIAN_USER_EMAIL", "ATLASSIAN_EMAIL")


def _empty_atlassian_env() -> dict[str, str]:
    """Start each test from a clean slate — no ATLASSIAN_* vars set."""
    return {k: v for k, v in os.environ.items() if not _is_atlassian_var(k)}


def _is_atlassian_var(name: str) -> bool:
    return name in _TOKEN_NAMES + _URL_NAMES + _EMAIL_NAMES


class TokenAliasTests(unittest.TestCase):
    def test_atlassian_token_is_preferred_over_api_token(self) -> None:
        env = _empty_atlassian_env() | {
            "ATLASSIAN_TOKEN": "newer-name",
            "ATLASSIAN_API_TOKEN": "older-name",
        }
        with patch.dict(os.environ, env, clear=True):
            cfg = AtlassianConfig.from_environment()
        self.assertEqual(cfg.api_token, "newer-name")

    def test_atlassian_api_token_used_when_atlassian_token_missing(self) -> None:
        env = _empty_atlassian_env() | {"ATLASSIAN_API_TOKEN": "fallback"}
        with patch.dict(os.environ, env, clear=True):
            cfg = AtlassianConfig.from_environment()
        self.assertEqual(cfg.api_token, "fallback")

    def test_legacy_lowercase_name_used_as_last_resort(self) -> None:
        env = _empty_atlassian_env() | {"atlassian_API_key": "legacy"}
        with patch.dict(os.environ, env, clear=True):
            cfg = AtlassianConfig.from_environment()
        self.assertEqual(cfg.api_token, "legacy")

    def test_no_token_env_yields_empty_string(self) -> None:
        env = _empty_atlassian_env()
        with patch.dict(os.environ, env, clear=True):
            cfg = AtlassianConfig.from_environment()
        self.assertEqual(cfg.api_token, "")

    def test_empty_atlassian_token_falls_back_to_api_token(self) -> None:
        # Empty string must NOT win — the operator clearly didn't set the
        # newer name, and the older name is what's actually populated.
        env = _empty_atlassian_env() | {
            "ATLASSIAN_TOKEN": "",
            "ATLASSIAN_API_TOKEN": "the-real-token",
        }
        with patch.dict(os.environ, env, clear=True):
            cfg = AtlassianConfig.from_environment()
        self.assertEqual(cfg.api_token, "the-real-token")


class EmailAliasTests(unittest.TestCase):
    def test_user_email_is_preferred(self) -> None:
        env = _empty_atlassian_env() | {
            "ATLASSIAN_USER_EMAIL": "user@example.com",
            "ATLASSIAN_EMAIL": "other@example.com",
        }
        with patch.dict(os.environ, env, clear=True):
            cfg = AtlassianConfig.from_environment()
        self.assertEqual(cfg.user_email, "user@example.com")

    def test_atlassian_email_used_when_user_email_missing(self) -> None:
        env = _empty_atlassian_env() | {"ATLASSIAN_EMAIL": "fallback@example.com"}
        with patch.dict(os.environ, env, clear=True):
            cfg = AtlassianConfig.from_environment()
        self.assertEqual(cfg.user_email, "fallback@example.com")


class UrlAliasTests(unittest.TestCase):
    def test_explicit_url_is_used(self) -> None:
        env = _empty_atlassian_env() | {"ATLASSIAN_URL": "https://acme.atlassian.net"}
        with patch.dict(os.environ, env, clear=True):
            cfg = AtlassianConfig.from_environment()
        self.assertEqual(cfg.base_url, "https://acme.atlassian.net")

    def test_legacy_capitalised_name_takes_precedence(self) -> None:
        env = _empty_atlassian_env() | {
            "Atlassian_ORGANIZATION_URL": "https://legacy.atlassian.net",
            "ATLASSIAN_URL": "https://newer.atlassian.net",
        }
        with patch.dict(os.environ, env, clear=True):
            cfg = AtlassianConfig.from_environment()
        self.assertEqual(cfg.base_url, "https://legacy.atlassian.net")
