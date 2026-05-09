"""Unit tests for ``application/sop_autogen.py``.

Each test drives :func:`generate_sops` against a synthetic
:class:`ProjectStack`, then inspects the generated output for the
toolchain values + regex patterns the corresponding
:class:`LanguageProfile` should pin.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from atlassiancli.application.data.language_profiles import (
    get_profile,
    known_languages,
)
from atlassiancli.application.sop_autogen import (
    AUTOGEN_MARKER,
    AutogenError,
    AutogenOptions,
    generate_sops,
)
from atlassiancli.application.sop_manifest import (
    load_manifest,
    validate_manifest,
)
from atlassiancli.application.stack_detector import ProjectStack


def _stack_for(language: str, frameworks: tuple[str, ...] = ()) -> ProjectStack:
    profile = get_profile(language)
    return ProjectStack(
        primary_language=profile.language,
        languages=(profile.language,),
        frameworks=frameworks,
        profile=profile,
    )


class AutogenOutputShapeTests(unittest.TestCase):
    def test_emits_seven_files(self) -> None:
        with TemporaryDirectory() as td:
            out = Path(td) / "sops"
            result = generate_sops(
                AutogenOptions(stack=_stack_for("python"), output_dir=out)
            )
            self.assertEqual(
                {o.relpath for o in result.file_outcomes},
                {
                    "sop-manifest.yaml",
                    "01-architecture.sop.md",
                    "02-security.sop.md",
                    "03-code-quality.sop.md",
                    "04-testing.sop.md",
                    "05-logging.sop.md",
                    "06-monitoring.sop.md",
                },
            )
            for relpath in (
                "sop-manifest.yaml",
                "01-architecture.sop.md",
                "06-monitoring.sop.md",
            ):
                self.assertTrue((out / relpath).is_file())

    def test_every_file_carries_autogen_header(self) -> None:
        with TemporaryDirectory() as td:
            out = Path(td) / "sops"
            generate_sops(
                AutogenOptions(stack=_stack_for("go"), output_dir=out)
            )
            for path in out.iterdir():
                head = path.read_text(encoding="utf-8").splitlines()[0]
                self.assertIn(AUTOGEN_MARKER, head, f"{path.name} missing header")


class AutogenManifestContentTests(unittest.TestCase):
    def _generated_manifest(self, language: str) -> str:
        with TemporaryDirectory() as td:
            out = Path(td) / "sops"
            generate_sops(
                AutogenOptions(stack=_stack_for(language), output_dir=out)
            )
            return (out / "sop-manifest.yaml").read_text(encoding="utf-8")

    def test_python_manifest_pins_ruff_and_pytest(self) -> None:
        body = self._generated_manifest("python")
        self.assertIn('linter: "ruff"', body)
        self.assertIn('test_runner: "pytest"', body)
        self.assertIn('coverage_tool: "coverage.py"', body)
        # Print rule pins the python idiom.
        self.assertIn(r"\bprint\s*\(", body)

    def test_go_manifest_pins_golangci_and_govulncheck(self) -> None:
        body = self._generated_manifest("go")
        self.assertIn('linter: "golangci-lint"', body)
        self.assertIn('sca_tool: "govulncheck"', body)
        self.assertIn(r"\bfmt\.(Println|Printf|Print)\s*\(", body)

    def test_cpp_manifest_pins_clang_tidy_and_ctest(self) -> None:
        body = self._generated_manifest("cpp")
        self.assertIn('linter: "clang-tidy"', body)
        self.assertIn("ctest", body)
        self.assertIn(r"std::cout\s*<<", body)

    def test_rust_manifest_pins_clippy_and_cargo_audit(self) -> None:
        body = self._generated_manifest("rust")
        self.assertIn('linter: "cargo clippy"', body)
        self.assertIn('sca_tool: "cargo audit"', body)


class AutogenManifestValidatesTests(unittest.TestCase):
    def test_every_language_produces_a_valid_manifest(self) -> None:
        for language in known_languages():
            with self.subTest(language=language):
                with TemporaryDirectory() as td:
                    out = Path(td) / "sops"
                    generate_sops(
                        AutogenOptions(
                            stack=_stack_for(language), output_dir=out
                        )
                    )
                    manifest = load_manifest(out / "sop-manifest.yaml")
                    errors = validate_manifest(manifest)
                    self.assertEqual(
                        errors,
                        [],
                        f"{language} manifest validation failed: {errors}",
                    )

    def test_universal_security_rules_present(self) -> None:
        with TemporaryDirectory() as td:
            out = Path(td) / "sops"
            generate_sops(
                AutogenOptions(stack=_stack_for("python"), output_dir=out)
            )
            manifest = load_manifest(out / "sop-manifest.yaml")
            ids = {rule.id for rule in manifest.rules}
            for required in (
                "sec.commit.no_secrets_in_diff",
                "sec.commit.no_password_literals",
                "sec.commit.no_md5_for_security",
                "sec.commit.no_logged_tokens",
                "sec.commit.https_only_outbound",
                "sec.commit.no_pii_in_telemetry",
                "sec.commit.sca_clean",
            ):
                self.assertIn(required, ids)


class AutogenIdempotencyTests(unittest.TestCase):
    def test_double_run_produces_byte_identical_output(self) -> None:
        with TemporaryDirectory() as td:
            out = Path(td) / "sops"
            opts = AutogenOptions(stack=_stack_for("python"), output_dir=out)
            generate_sops(opts)
            first = {p.name: p.read_bytes() for p in out.iterdir()}
            generate_sops(opts)
            second = {p.name: p.read_bytes() for p in out.iterdir()}
            self.assertEqual(first.keys(), second.keys())
            for name in first:
                self.assertEqual(
                    first[name],
                    second[name],
                    f"{name} differs across regenerate runs",
                )

    def test_regeneration_rewrites_files_with_header(self) -> None:
        with TemporaryDirectory() as td:
            out = Path(td) / "sops"
            opts = AutogenOptions(stack=_stack_for("python"), output_dir=out)
            generate_sops(opts)
            target = out / "01-architecture.sop.md"
            target.write_text(
                target.read_text(encoding="utf-8") + "\nMUTATED\n",
                encoding="utf-8",
            )
            self.assertIn("MUTATED", target.read_text(encoding="utf-8"))
            result = generate_sops(opts)
            actions = {o.relpath: o.action for o in result.file_outcomes}
            self.assertEqual(actions["01-architecture.sop.md"], "regenerated")
            # Mutation gone — full body rewritten.
            self.assertNotIn("MUTATED", target.read_text(encoding="utf-8"))


class AutogenUserEditGuardTests(unittest.TestCase):
    def test_user_edited_file_is_skipped(self) -> None:
        with TemporaryDirectory() as td:
            out = Path(td) / "sops"
            opts = AutogenOptions(stack=_stack_for("python"), output_dir=out)
            generate_sops(opts)
            target = out / "02-security.sop.md"
            # Strip the auto-gen header — user took ownership.
            body = target.read_text(encoding="utf-8")
            stripped = "\n".join(body.splitlines()[1:])
            target.write_text(stripped, encoding="utf-8")
            self.assertNotIn(AUTOGEN_MARKER, target.read_text(encoding="utf-8"))

            result = generate_sops(opts)
            actions = {o.relpath: o.action for o in result.file_outcomes}
            self.assertEqual(actions["02-security.sop.md"], "skipped")
            # And the file itself is preserved verbatim.
            self.assertEqual(
                target.read_text(encoding="utf-8"),
                stripped,
                "user-edited file was overwritten",
            )

    def test_force_overrides_user_edit_guard(self) -> None:
        with TemporaryDirectory() as td:
            out = Path(td) / "sops"
            opts = AutogenOptions(stack=_stack_for("python"), output_dir=out)
            generate_sops(opts)
            target = out / "02-security.sop.md"
            target.write_text("USER OWNED CONTENT\n", encoding="utf-8")

            forced = AutogenOptions(
                stack=_stack_for("python"), output_dir=out, force=True
            )
            result = generate_sops(forced)
            actions = {o.relpath: o.action for o in result.file_outcomes}
            self.assertEqual(actions["02-security.sop.md"], "regenerated")
            self.assertIn(
                AUTOGEN_MARKER,
                target.read_text(encoding="utf-8").splitlines()[0],
            )


class AutogenDryRunTests(unittest.TestCase):
    def test_dry_run_writes_no_files(self) -> None:
        with TemporaryDirectory() as td:
            out = Path(td) / "sops"
            result = generate_sops(
                AutogenOptions(
                    stack=_stack_for("python"), output_dir=out, dry_run=True
                )
            )
            self.assertFalse(out.exists())
            for outcome in result.file_outcomes:
                self.assertEqual(outcome.action, "would_create")


class AutogenUnknownStackTests(unittest.TestCase):
    def test_unknown_stack_raises(self) -> None:
        unknown = ProjectStack(
            primary_language="unknown",
            languages=(),
            frameworks=(),
            profile=get_profile("unknown"),
        )
        with TemporaryDirectory() as td:
            with self.assertRaises(AutogenError):
                generate_sops(
                    AutogenOptions(stack=unknown, output_dir=Path(td) / "sops")
                )


if __name__ == "__main__":
    unittest.main()
