"""Unit tests for ``application/framework_bootstrap.py``."""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from atlassiancli.application.framework_bootstrap import (
    ScaffoldError,
    ScaffoldOptions,
    scaffold_product,
)


class ScaffoldHappyPathTests(unittest.TestCase):
    def test_creates_full_doc_tree(self) -> None:
        with TemporaryDirectory() as td:
            opts = ScaffoldOptions(
                product_id="widgets",
                product_name="Widgets",
                project_key="WID",
                user_email="me@x.com",
                atlassian_site="acme.atlassian.net",
                confluence_space="WIDGETS",
                repo_root=Path(td),
            )
            result = scaffold_product(opts)

            docs = Path(td) / "docs" / "widgets"
            # Mandatory floor (per INOVAGIO_DOC_FRAMEWORK).
            for required in (
                ".docframework.yaml",
                "README.md",
                "product-identity.md",
                "ARCHITECTURE.md",
                "DESIGN_SPEC.md",
                "IMPLEMENTATION_PLAN.md",
                "ROADMAP.md",
                "PARITY_LEDGER.md",
                "adrs/README.md",
                "adrs/0001-example-decision.md",
                "epics/README.md",
                "epics/E-01-example-epic.md",
                "stories/README.md",
                "stories/manifests/S1.1-example.yaml",
                "evidence/S1.1-example.md",
            ):
                self.assertTrue(
                    (docs / required).is_file(),
                    f"missing scaffolded file: {required}",
                )
            self.assertGreater(result.created_count, 0)
            self.assertEqual(result.skipped_count, 0)

    def test_substitutions_applied_in_docframework_yaml(self) -> None:
        with TemporaryDirectory() as td:
            scaffold_product(
                ScaffoldOptions(
                    product_id="widgets",
                    product_name="Widgets",
                    project_key="WID",
                    user_email="me@x.com",
                    atlassian_site="acme.atlassian.net",
                    confluence_space="WIDGETS",
                    repo_root=Path(td),
                )
            )
            yaml = (Path(td) / "docs/widgets/.docframework.yaml").read_text()
        self.assertIn("id: widgets", yaml)
        self.assertIn("name: Widgets", yaml)
        self.assertIn("project_key: WID", yaml)
        self.assertIn("default_assignee_email: me@x.com", yaml)
        self.assertIn("cloud_site: acme.atlassian.net", yaml)
        self.assertIn("space_key: WIDGETS", yaml)
        # No raw template placeholders should leak through.
        self.assertNotIn("{{product_id}}", yaml)
        self.assertNotIn("{{generated_at}}", yaml)

    def test_optional_fields_render_safe_placeholders(self) -> None:
        # When no project_key / atlassian_site supplied, the rendered YAML
        # carries human-readable placeholders rather than empty values.
        with TemporaryDirectory() as td:
            scaffold_product(
                ScaffoldOptions(
                    product_id="widgets",
                    product_name="Widgets",
                    repo_root=Path(td),
                )
            )
            yaml = (Path(td) / "docs/widgets/.docframework.yaml").read_text()
        self.assertIn("<JIRA_PROJECT_KEY>", yaml)
        self.assertIn("<your-site>.atlassian.net", yaml)


class IdempotencyTests(unittest.TestCase):
    def test_re_run_skips_existing_files(self) -> None:
        with TemporaryDirectory() as td:
            opts = ScaffoldOptions(
                product_id="widgets", product_name="Widgets", repo_root=Path(td)
            )
            scaffold_product(opts)
            second = scaffold_product(opts)
        self.assertEqual(second.created_count, 0)
        self.assertGreater(second.skipped_count, 0)
        # Every outcome on the second run is "skipped".
        for o in second.file_outcomes:
            self.assertEqual(o.action, "skipped")

    def test_force_overwrites_existing_files(self) -> None:
        with TemporaryDirectory() as td:
            opts = ScaffoldOptions(
                product_id="widgets", product_name="Widgets", repo_root=Path(td)
            )
            scaffold_product(opts)
            (Path(td) / "docs/widgets/README.md").write_text("custom content")

            forced = scaffold_product(
                ScaffoldOptions(
                    product_id="widgets",
                    product_name="Widgets",
                    repo_root=Path(td),
                    force=True,
                )
            )
            after = (Path(td) / "docs/widgets/README.md").read_text()

        self.assertGreater(forced.created_count, 0)
        self.assertNotEqual(after, "custom content")

    def test_dry_run_writes_nothing(self) -> None:
        with TemporaryDirectory() as td:
            result = scaffold_product(
                ScaffoldOptions(
                    product_id="widgets",
                    product_name="Widgets",
                    repo_root=Path(td),
                    dry_run=True,
                )
            )
            docs = Path(td) / "docs" / "widgets"
        # No files created.
        self.assertFalse(docs.exists())
        # Outcomes report the would-be actions.
        for o in result.file_outcomes:
            self.assertEqual(o.action, "would_create")


class ValidationTests(unittest.TestCase):
    def test_empty_product_id_raises(self) -> None:
        with TemporaryDirectory() as td:
            with self.assertRaises(ScaffoldError):
                scaffold_product(
                    ScaffoldOptions(
                        product_id="", product_name="Widgets", repo_root=Path(td)
                    )
                )

    def test_invalid_chars_in_product_id_raises(self) -> None:
        with TemporaryDirectory() as td:
            with self.assertRaises(ScaffoldError):
                scaffold_product(
                    ScaffoldOptions(
                        product_id="Bad Name!",
                        product_name="Widgets",
                        repo_root=Path(td),
                    )
                )

    def test_empty_product_name_raises(self) -> None:
        with TemporaryDirectory() as td:
            with self.assertRaises(ScaffoldError):
                scaffold_product(
                    ScaffoldOptions(
                        product_id="widgets",
                        product_name="",
                        repo_root=Path(td),
                    )
                )

    def test_missing_repo_root_raises(self) -> None:
        with self.assertRaises(ScaffoldError):
            scaffold_product(
                ScaffoldOptions(
                    product_id="widgets",
                    product_name="Widgets",
                    repo_root=Path("/nonexistent/path/here"),
                )
            )
