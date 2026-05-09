"""Unit tests for ``cli/configure_handler.py``."""

from __future__ import annotations

import unittest
from tempfile import TemporaryDirectory

from atlassiancli.application.profile_store import (
    DEFAULT_PROFILE_NAME,
    Profile,
    ProfileStore,
)
from atlassiancli.cli.configure_handler import (
    CredentialVerificationError,
    VerifyResult,
    deps_from_inputs,
    run_wizard,
)


class WizardHappyPathTests(unittest.TestCase):
    def test_creates_profile_with_supplied_values(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            inputs = [
                "https://acme.atlassian.net",  # base_url
                "me@acme.com",                  # user_email
                "ACME",                         # project_key
                "ACMEDOCS",                    # confluence_space
            ]
            secret_inputs = ["sk-token-abc"]
            deps = deps_from_inputs(inputs, secret_inputs=secret_inputs, store=store)

            result = run_wizard(profile_name="acme", deps=deps)

            self.assertEqual(result.profile_name, "acme")
            self.assertTrue(result.verified)
            saved = store.load("acme")
            self.assertEqual(saved.base_url, "https://acme.atlassian.net")
            self.assertEqual(saved.user_email, "me@acme.com")
            self.assertEqual(saved.api_token, "sk-token-abc")
            self.assertEqual(saved.project_key, "ACME")
            self.assertEqual(saved.confluence_space, "ACMEDOCS")

    def test_default_profile_name_used_when_unspecified(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            deps = deps_from_inputs(
                ["", "", "", ""], secret_inputs=["t"], store=store
            )
            result = run_wizard(deps=deps)
        self.assertEqual(result.profile_name, DEFAULT_PROFILE_NAME)


class VerificationTests(unittest.TestCase):
    def test_failed_verification_raises_and_does_not_save(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)

            def bad_verify(_url: str, _email: str, _token: str) -> VerifyResult:
                return VerifyResult(ok=False, error_message="HTTP 401")

            deps = deps_from_inputs(
                ["https://x", "me@x", "", ""],
                secret_inputs=["bad-token"],
                store=store,
                verify=bad_verify,
            )
            with self.assertRaises(CredentialVerificationError):
                run_wizard(profile_name="bad", deps=deps)
            # Profile must NOT have been written.
            self.assertEqual(store.list_profiles(), [])

    def test_no_verify_skips_round_trip_and_saves_anyway(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)

            def explode_verify(*_a) -> VerifyResult:  # pragma: no cover
                raise AssertionError("verify must not be called when --no-verify")

            deps = deps_from_inputs(
                ["https://x", "me@x", "", ""],
                secret_inputs=["any-token"],
                store=store,
                verify=explode_verify,
            )
            result = run_wizard(profile_name="ng", no_verify=True, deps=deps)
        self.assertFalse(result.verified)
        self.assertEqual(len(result.warnings), 1)
        self.assertIn("skipped credential verification", result.warnings[0])


class IdempotencyTests(unittest.TestCase):
    def test_existing_profile_default_kept_when_user_hits_enter(self) -> None:
        with TemporaryDirectory() as td:
            store = ProfileStore(td)
            store.save(
                Profile(
                    name="acme",
                    base_url="https://acme.atlassian.net",
                    user_email="me@acme.com",
                    api_token="existing-token",
                    project_key="ACME",
                )
            )
            # All blank inputs — wizard must keep the existing values.
            deps = deps_from_inputs(
                ["", "", "", ""], secret_inputs=[""], store=store
            )
            run_wizard(profile_name="acme", deps=deps)
            after = store.load("acme")
        self.assertEqual(after.base_url, "https://acme.atlassian.net")
        self.assertEqual(after.user_email, "me@acme.com")
        self.assertEqual(after.api_token, "existing-token")
        self.assertEqual(after.project_key, "ACME")
