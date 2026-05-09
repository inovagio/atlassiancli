"""Unit tests for ``application/profile_store.py``."""

from __future__ import annotations

import os
import stat
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from atlassiancli.application.profile_store import (
    DEFAULT_PROFILE_NAME,
    Profile,
    ProfileNotFoundError,
    ProfileStore,
    ProfileWriteError,
    resolve_profile_name,
)


# ---------------------------------------------------------------------------
# Profile dataclass
# ---------------------------------------------------------------------------


class ProfileMergeTests(unittest.TestCase):
    """Env vars layer on top of profile values."""

    def test_profile_only_no_env(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            p = Profile(
                name="acme",
                base_url="https://acme.atlassian.net",
                user_email="me@acme.com",
                api_token="t",
                project_key="ACME",
                confluence_space="ACMEDOCS",
            )
            merged = p.merged_with_env()
        self.assertEqual(merged["base_url"], "https://acme.atlassian.net")
        self.assertEqual(merged["api_token"], "t")
        self.assertEqual(merged["project_key"], "ACME")

    def test_env_overrides_profile_values(self) -> None:
        env = {
            "ATLASSIAN_TOKEN": "from-env",
            "ATLASSIAN_URL": "https://other.atlassian.net",
        }
        with patch.dict(os.environ, env, clear=True):
            p = Profile(
                name="acme",
                base_url="https://acme.atlassian.net",
                api_token="from-profile",
            )
            merged = p.merged_with_env()
        self.assertEqual(merged["api_token"], "from-env")
        self.assertEqual(merged["base_url"], "https://other.atlassian.net")

    def test_empty_env_value_does_not_override(self) -> None:
        env = {"ATLASSIAN_TOKEN": ""}
        with patch.dict(os.environ, env, clear=True):
            p = Profile(name="acme", api_token="from-profile")
            merged = p.merged_with_env()
        self.assertEqual(merged["api_token"], "from-profile")


# ---------------------------------------------------------------------------
# ProfileStore — load / save / list / delete
# ---------------------------------------------------------------------------


class ProfileStoreTests(unittest.TestCase):
    def test_load_missing_returns_empty_profile_when_optional(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            p = store.load("never-existed")
        self.assertEqual(p.name, "never-existed")
        self.assertEqual(p.api_token, "")

    def test_load_missing_raises_when_required(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            with self.assertRaises(ProfileNotFoundError):
                store.load("missing", required=True)

    def test_save_and_round_trip(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            original = Profile(
                name="alpha",
                base_url="https://alpha.atlassian.net",
                user_email="me@alpha.com",
                api_token="abc-123",
                project_key="ALPHA",
                confluence_space="ALPHADOCS",
            )
            saved_path = store.save(original)
            self.assertTrue(saved_path.is_file())
            loaded = store.load("alpha")
        self.assertEqual(loaded, original)

    def test_save_writes_mode_0600(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            store.save(Profile(name="alpha", api_token="t"))
            mode = stat.S_IMODE(store.path_for("alpha").stat().st_mode)
        # Owner read+write only.
        self.assertEqual(mode, 0o600)

    def test_save_round_trips_special_characters_in_token(self) -> None:
        # Tokens can contain ``=``, ``"``, and backslashes; the writer must
        # escape both backslash and double-quote so the file is readable
        # by tomllib.
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            tricky = 'sk-test\\with"quote=and-eq'
            store.save(Profile(name="x", api_token=tricky))
            loaded = store.load("x")
        self.assertEqual(loaded.api_token, tricky)

    def test_list_profiles_returns_sorted(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            store.save(Profile(name="zeta"))
            store.save(Profile(name="alpha"))
            store.save(Profile(name="mu"))
            self.assertEqual(store.list_profiles(), ["alpha", "mu", "zeta"])

    def test_list_profiles_empty_when_dir_absent(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(Path(td) / "not-there")
            self.assertEqual(store.list_profiles(), [])

    def test_delete_returns_false_when_missing(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            self.assertFalse(store.delete("ghost"))

    def test_delete_removes_existing(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            store.save(Profile(name="going"))
            self.assertTrue(store.delete("going"))
            self.assertFalse(store.path_for("going").exists())

    def test_atomic_replace_on_save(self) -> None:
        # Writing to an existing profile must replace atomically — the
        # final file must contain the new value, not be a partial mix.
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            store.save(Profile(name="x", api_token="old"))
            store.save(Profile(name="x", api_token="new"))
            self.assertEqual(store.load("x").api_token, "new")


# ---------------------------------------------------------------------------
# resolve_profile_name precedence
# ---------------------------------------------------------------------------


class ResolveProfileNameTests(unittest.TestCase):
    def test_cli_arg_wins(self) -> None:
        with patch.dict(os.environ, {"ATLASSIAN_PROFILE": "from-env"}, clear=True):
            self.assertEqual(resolve_profile_name("from-cli"), "from-cli")

    def test_env_wins_when_no_cli_arg(self) -> None:
        with patch.dict(os.environ, {"ATLASSIAN_PROFILE": "from-env"}, clear=True):
            self.assertEqual(resolve_profile_name(None), "from-env")

    def test_default_when_neither_set(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_profile_name(None), DEFAULT_PROFILE_NAME)


# ---------------------------------------------------------------------------
# ATLASSIANCLI_HOME override (used by all the tests above implicitly)
# ---------------------------------------------------------------------------


class HomeOverrideTests(unittest.TestCase):
    def test_atlassiancli_home_env_overrides_user_home(self) -> None:
        with TemporaryDirectory() as td:
            with patch.dict(os.environ, {"ATLASSIANCLI_HOME": td}, clear=True):
                store = ProfileStore()
            self.assertEqual(str(store.base_dir), td)
