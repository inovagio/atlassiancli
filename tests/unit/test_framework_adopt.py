"""Unit tests for ``application/framework_adopt.py``."""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from atlassiancli.application.framework_adopt import (
    AdoptError,
    AdoptOptions,
    adopt_product,
)


def _seed_prose(repo: Path, product: str, files: dict[str, str]) -> None:
    docs = repo / "docs" / product
    docs.mkdir(parents=True, exist_ok=True)
    for relpath, body in files.items():
        target = docs / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")


class HappyPathTests(unittest.TestCase):
    def test_emits_manifest_and_six_wrappers(self) -> None:
        with TemporaryDirectory() as td:
            _seed_prose(
                Path(td),
                "mnemos",
                {
                    "ARCHITECTURE.md": "# Architecture\n\nLayer discipline rules.\n",
                    "SECURITY.md": "# Security\n\nAuth + encryption.\n",
                    "TESTING.md": "# Testing\n\nCoverage targets.\n",
                },
            )
            result = adopt_product(AdoptOptions(product_id="mnemos", repo_root=Path(td)))

            sops = Path(td) / "docs" / "mnemos" / "sops"
            self.assertTrue((sops / "sop-manifest.yaml").is_file())
            for code, slug in (
                ("01", "architecture"),
                ("02", "security"),
                ("03", "code-quality"),
                ("04", "testing"),
                ("05", "logging"),
                ("06", "monitoring"),
            ):
                self.assertTrue(
                    (sops / f"{code}-{slug}.sop.md").is_file(),
                    f"missing wrapper: {code}-{slug}.sop.md",
                )
            self.assertEqual(result.created_count, 7)  # 1 manifest + 6 wrappers
            self.assertFalse(result.dry_run)

    def test_manifest_references_discovered_prose_files(self) -> None:
        with TemporaryDirectory() as td:
            _seed_prose(
                Path(td),
                "widgets",
                {"ARCHITECTURE.md": "# Architecture & Layers\n\nText.\n"},
            )
            adopt_product(AdoptOptions(product_id="widgets", repo_root=Path(td)))
            manifest = (Path(td) / "docs" / "widgets" / "sops" / "sop-manifest.yaml").read_text(
                encoding="utf-8"
            )
            # The manifest's fix_hint should name the prose file the
            # operator actually authored, not a placeholder.
            self.assertIn("docs/widgets/ARCHITECTURE.md", manifest)
            # Architecture rule must reference SOP 01.
            self.assertIn('sop: "01"', manifest)

    def test_wrapper_lists_discovered_headings_with_anchors(self) -> None:
        with TemporaryDirectory() as td:
            _seed_prose(
                Path(td),
                "widgets",
                {
                    "ARCHITECTURE.md": (
                        "# Architecture\n\n"
                        "## Layer Discipline\n\nstuff\n"
                        "## Module Boundaries\n\nstuff\n"
                    ),
                },
            )
            adopt_product(AdoptOptions(product_id="widgets", repo_root=Path(td)))
            wrapper = (Path(td) / "docs" / "widgets" / "sops" / "01-architecture.sop.md").read_text(
                encoding="utf-8"
            )
            self.assertIn("Architecture", wrapper)
            self.assertIn("Layer Discipline", wrapper)
            self.assertIn("layer-discipline", wrapper)  # anchor form
            self.assertIn("Module Boundaries", wrapper)
            self.assertIn("module-boundaries", wrapper)
            # Wrapper sits at sops/, links to siblings need ../ prefix.
            self.assertIn("../ARCHITECTURE.md", wrapper)


class CategoryMatchingTests(unittest.TestCase):
    def test_security_keywords_match_only_security_category(self) -> None:
        with TemporaryDirectory() as td:
            _seed_prose(
                Path(td),
                "widgets",
                {
                    "SECURITY.md": "# Security\n\n## Auth & Encryption\n",
                    "ARCHITECTURE.md": "# Architecture\n",
                },
            )
            result = adopt_product(AdoptOptions(product_id="widgets", repo_root=Path(td)))
            sec_refs = result.matches_by_category["02"]
            self.assertTrue(any("SECURITY.md" in r.file_relpath for r in sec_refs))
            # The architecture file should NOT show up under security.
            self.assertFalse(any("ARCHITECTURE.md" in r.file_relpath for r in sec_refs))

    def test_one_level_deep_files_are_scanned(self) -> None:
        with TemporaryDirectory() as td:
            _seed_prose(
                Path(td),
                "widgets",
                {
                    "ARCHITECTURE.md": "# Architecture\n",
                    "adrs/0001-monitoring.md": "# Monitoring SLOs\n\n## Alerts\n",
                },
            )
            result = adopt_product(AdoptOptions(product_id="widgets", repo_root=Path(td)))
            mon_refs = result.matches_by_category["06"]
            self.assertTrue(
                any("0001-monitoring.md" in r.file_relpath for r in mon_refs),
                "one-level-deep ADR file should be scanned",
            )

    def test_sops_subdir_is_excluded_from_scan(self) -> None:
        # Wrappers we generate must not feed back into the next adopt
        # run as if they were authoritative prose.
        with TemporaryDirectory() as td:
            _seed_prose(
                Path(td),
                "widgets",
                {
                    "ARCHITECTURE.md": "# Architecture\n",
                    "sops/01-architecture.sop.md": "# Architecture\n\nStale wrapper.\n",
                },
            )
            result = adopt_product(AdoptOptions(product_id="widgets", repo_root=Path(td)))
            arch_refs = result.matches_by_category["01"]
            self.assertFalse(
                any("sops/" in r.file_relpath for r in arch_refs),
                "sops/ subdirectory must not be scanned",
            )


class IdempotencyTests(unittest.TestCase):
    def test_second_run_skips_existing_files(self) -> None:
        with TemporaryDirectory() as td:
            _seed_prose(Path(td), "widgets", {"ARCHITECTURE.md": "# Architecture\n"})
            opts = AdoptOptions(product_id="widgets", repo_root=Path(td))
            adopt_product(opts)
            second = adopt_product(opts)
            self.assertEqual(second.created_count, 0)
            self.assertEqual(second.skipped_count, 7)  # manifest + 6 wrappers

    def test_force_overwrites(self) -> None:
        with TemporaryDirectory() as td:
            _seed_prose(Path(td), "widgets", {"ARCHITECTURE.md": "# Architecture\n"})
            opts = AdoptOptions(product_id="widgets", repo_root=Path(td))
            adopt_product(opts)
            target = Path(td) / "docs" / "widgets" / "sops" / "sop-manifest.yaml"
            target.write_text("LOCAL EDIT", encoding="utf-8")
            adopt_product(AdoptOptions(product_id="widgets", repo_root=Path(td), force=True))
            self.assertNotEqual(target.read_text(encoding="utf-8"), "LOCAL EDIT")

    def test_dry_run_writes_nothing(self) -> None:
        with TemporaryDirectory() as td:
            _seed_prose(Path(td), "widgets", {"ARCHITECTURE.md": "# Architecture\n"})
            result = adopt_product(
                AdoptOptions(product_id="widgets", repo_root=Path(td), dry_run=True)
            )
            self.assertTrue(result.dry_run)
            sops = Path(td) / "docs" / "widgets" / "sops"
            self.assertFalse(sops.exists())
            for outcome in result.file_outcomes:
                self.assertIn(outcome.action, ("would_create", "would_overwrite"))


class ErrorTests(unittest.TestCase):
    def test_missing_product_dir_raises(self) -> None:
        with TemporaryDirectory() as td, self.assertRaises(AdoptError) as ctx:
            adopt_product(AdoptOptions(product_id="ghost", repo_root=Path(td)))
        self.assertIn("does not exist", str(ctx.exception))

    def test_no_matching_prose_raises(self) -> None:
        # Product directory exists but its prose has no SOP-keyword
        # headings — the operator gets a clear error explaining what to
        # add or which command to use instead.
        with TemporaryDirectory() as td:
            _seed_prose(
                Path(td),
                "widgets",
                {"NOTES.md": "# Random Notes\n\n## Just thoughts\n"},
            )
            with self.assertRaises(AdoptError) as ctx:
                adopt_product(AdoptOptions(product_id="widgets", repo_root=Path(td)))
            self.assertIn("No SOP-relevant prose headings", str(ctx.exception))

    def test_empty_product_id_raises(self) -> None:
        with TemporaryDirectory() as td, self.assertRaises(AdoptError):
            adopt_product(AdoptOptions(product_id="", repo_root=Path(td)))


if __name__ == "__main__":
    unittest.main()
