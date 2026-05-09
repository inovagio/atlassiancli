"""Unit tests for the doc framework application services (PR 5).

Covers the four bridge use cases plus the config loader.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from atlassiancli.application.framework_services.create_stories_service import (
    CreateStoriesService,
    build_create_payload,
    compute_labels,
    discover_manifests,
    render_description,
)
from atlassiancli.application.framework_services.reverse_sync_service import (
    ReverseSyncService,
    build_manifest,
    parse_dependencies,
    parse_sections,
)
from atlassiancli.application.framework_services.sync_docs_service import (
    CONFLUENCE_ONLY_HANDLES,
    DEFAULT_REPO_PATHS,
    SyncDocsService,
    prepare_body,
    render_markdown_to_storage,
    resolve_repo_path,
)
from atlassiancli.application.framework_services.verify_stories_service import (
    VerifyStoriesService,
    manifest_count_per_epic,
)
from atlassiancli.domain.framework.config import (
    ConfluenceConfig,
    JiraConfig,
    PathsConfig,
    ProductConfig,
)
from atlassiancli.infrastructure import framework_config

# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------


def _make_config(docs_dir: Path) -> ProductConfig:
    """Build a minimal valid ProductConfig pointed at a tmp dir."""
    return ProductConfig(
        id="testpkg",
        name="Test Pkg",
        docs_dir=docs_dir,
        jira=JiraConfig(
            cloud_site="testorg.atlassian.net",
            project_key="TEST",
            default_assignee_email="",
            label_namespace="testpkg-ga-v1",
            summary_prefix="[TEST]",
            epics={"E-01": "TEST-100", "E-02": "TEST-200"},
        ),
        confluence=ConfluenceConfig(
            cloud_site="testorg.atlassian.net",
            space_key="TEST",
            hub_page_id="999",
            doc_pages={"ARCHITECTURE": "1001", "README": "1002"},
        ),
        paths=PathsConfig(
            manifests_dir="stories/manifests",
            evidence_dir="evidence",
            epic_docs_dir="epics",
            adr_dir="adrs",
        ),
    )


def _write_manifest(
    manifests_dir: Path, s_id: str, epic: str, **extra: object
) -> None:
    manifests_dir.mkdir(parents=True, exist_ok=True)
    body_lines = [
        f"id: {s_id}",
        f"epic: {epic}",
        f"title: {extra.get('title', 'demo title')}",
        f"phase: {extra.get('phase', 1)}",
        f"priority: {extra.get('priority', 'P2')}",
        f"status: {extra.get('status', 'NOT_STARTED')}",
    ]
    if "depends_on" in extra:
        body_lines.append("depends_on:")
        for dep in extra["depends_on"]:  # type: ignore[union-attr]
            body_lines.append(f"  - {dep}")
    (manifests_dir / f"{s_id}.yaml").write_text(
        "\n".join(body_lines) + "\n", encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# framework_config loader
# ---------------------------------------------------------------------------


class LoadProductConfigTests(unittest.TestCase):
    def test_load_product_config_from_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_root = Path(tmp)
            (docs_root / "myprod").mkdir()
            (docs_root / "myprod" / ".docframework.yaml").write_text(
                "product:\n"
                "  id: myprod\n"
                "  name: My Product\n"
                "jira:\n"
                "  cloud_site: ex.atlassian.net\n"
                "  project_key: EX\n"
                "  default_assignee_email: a@b.com\n"
                "  label_namespace: myprod-ga-v1\n"
                "  summary_prefix: \"[MYPROD]\"\n"
                "  epics:\n"
                "    E-01: EX-100\n"
                "confluence:\n"
                "  cloud_site: ex.atlassian.net\n"
                "  space_key: EX\n"
                "  hub_page_id: 7\n"
                "  doc_pages:\n"
                "    ARCHITECTURE: 8\n",
                encoding="utf-8",
            )
            cfg = framework_config.load_product_config(
                "myprod", docs_root=docs_root
            )
            self.assertEqual(cfg.id, "myprod")
            self.assertEqual(cfg.name, "My Product")
            self.assertEqual(cfg.jira.project_key, "EX")
            self.assertEqual(cfg.jira.epics["E-01"], "EX-100")
            self.assertEqual(cfg.confluence.hub_page_id, "7")
            self.assertEqual(cfg.confluence.doc_pages["ARCHITECTURE"], "8")

    def test_load_product_config_missing_file_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as ctx:
                framework_config.load_product_config(
                    "nope", docs_root=Path(tmp)
                )
            self.assertEqual(ctx.exception.code, 2)

    def test_load_product_config_id_mismatch_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_root = Path(tmp)
            (docs_root / "alpha").mkdir()
            (docs_root / "alpha" / ".docframework.yaml").write_text(
                "product:\n  id: beta\n  name: Beta\n"
                "jira:\n  label_namespace: beta-ga-v1\n  summary_prefix: \"[BETA]\"\n"
                "confluence:\n  hub_page_id: 1\n",
                encoding="utf-8",
            )
            with self.assertRaises(SystemExit) as ctx:
                framework_config.load_product_config(
                    "alpha", docs_root=docs_root
                )
            self.assertEqual(ctx.exception.code, 2)

    def test_list_configured_products(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_root = Path(tmp)
            (docs_root / "alpha").mkdir()
            (docs_root / "alpha" / ".docframework.yaml").write_text(
                "x: 1", encoding="utf-8"
            )
            (docs_root / "_template").mkdir()
            (docs_root / "_template" / ".docframework.yaml").write_text(
                "x: 1", encoding="utf-8"
            )
            (docs_root / "no_config").mkdir()
            self.assertEqual(
                framework_config.list_configured_products(docs_root=docs_root),
                ["alpha"],
            )


# ---------------------------------------------------------------------------
# create-stories service
# ---------------------------------------------------------------------------


class CreateStoriesPayloadTests(unittest.TestCase):
    def test_compute_labels_includes_canonical_set(self) -> None:
        cfg = _make_config(Path("/tmp/x"))
        manifest = {
            "id": "S1.1",
            "epic": "E-01",
            "title": "demo",
            "phase": 2,
            "priority": "P1",
        }
        labels = compute_labels(manifest, cfg)
        self.assertIn("testpkg", labels)
        self.assertIn("testpkg-ga-v1", labels)
        self.assertIn("phase-2", labels)
        self.assertIn("priority-P1", labels)
        self.assertIn("epic-e01", labels)

    def test_compute_labels_adds_intake_label(self) -> None:
        cfg = _make_config(Path("/tmp/x"))
        manifest = {
            "id": "S1.1",
            "epic": "E-01",
            "title": "demo",
            "requires_human_intake_approval": True,
        }
        self.assertIn("requires-human-intake", compute_labels(manifest, cfg))

    def test_build_create_payload_resolves_epic(self) -> None:
        cfg = _make_config(Path("/tmp/x"))
        manifest = {"id": "S1.1", "epic": "E-01", "title": "demo"}
        payload = build_create_payload(manifest, cfg, None)
        self.assertEqual(payload["parent"]["key"], "TEST-100")
        self.assertEqual(payload["customfield_10014"], "TEST-100")
        self.assertEqual(payload["summary"], "[TEST] S1.1 demo")

    def test_build_create_payload_unknown_epic_raises(self) -> None:
        cfg = _make_config(Path("/tmp/x"))
        manifest = {"id": "S1.1", "epic": "E-99", "title": "demo"}
        with self.assertRaises(ValueError):
            build_create_payload(manifest, cfg, None)

    def test_render_description_emits_canonical_sections(self) -> None:
        cfg = _make_config(Path("/tmp/x"))
        manifest = {
            "id": "S1.1",
            "epic": "E-01",
            "title": "demo",
            "phase": 1,
            "priority": "P1",
            "acceptance": ["AC1", "AC2"],
        }
        text = render_description(manifest, cfg)
        for section in (
            "## Goal",
            "## Acceptance Criteria",
            "## Key Files",
            "## Dependencies",
            "## Code Quality Gates",
            "## Definition of Done",
            "## References",
        ):
            self.assertIn(section, text)
        self.assertIn("AC1", text)


class CreateStoriesServiceTests(unittest.TestCase):
    def test_create_stories_dry_run_no_api_calls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            _write_manifest(cfg.manifests_dir, "S1.1", "E-01")
            client = MagicMock()
            service = CreateStoriesService(cfg, client, log=lambda _m: None)
            result = service.create(dry_run=True)
            self.assertTrue(result.dry_run)
            self.assertEqual(result.discovered, 1)
            client.create_issue.assert_not_called()
            client.add_issue_link.assert_not_called()
            client.transition_issue.assert_not_called()

    def test_create_stories_skips_existing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            _write_manifest(cfg.manifests_dir, "S1.1", "E-01")
            client = MagicMock()
            client.search_jql.return_value = [
                {
                    "key": "TEST-555",
                    "fields": {"summary": "[TEST] S1.1 demo"},
                }
            ]
            service = CreateStoriesService(cfg, client, log=lambda _m: None)
            result = service.create(no_transition=True, skip_link_pass=True)
            self.assertEqual(result.skipped_existing, 1)
            self.assertEqual(result.created, 0)
            client.create_issue.assert_not_called()

    def test_create_stories_creates_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            _write_manifest(cfg.manifests_dir, "S1.1", "E-01")
            client = MagicMock()
            client.search_jql.return_value = []
            client.create_issue.return_value = {"key": "TEST-9001"}
            service = CreateStoriesService(cfg, client, log=lambda _m: None)
            result = service.create(no_transition=True, skip_link_pass=True)
            self.assertEqual(result.created, 1)
            client.create_issue.assert_called_once()
            payload = client.create_issue.call_args.args[0]
            self.assertEqual(payload["parent"]["key"], "TEST-100")
            self.assertEqual(payload["summary"], "[TEST] S1.1 demo title")

    def test_discover_manifests_filters_by_epic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            _write_manifest(cfg.manifests_dir, "S1.1", "E-01")
            _write_manifest(cfg.manifests_dir, "S2.1", "E-02")
            self.assertEqual(
                len(
                    discover_manifests(
                        cfg, filter_epic="E-01", filter_id=None
                    )
                ),
                1,
            )


# ---------------------------------------------------------------------------
# verify-stories service
# ---------------------------------------------------------------------------


class VerifyServiceTests(unittest.TestCase):
    def test_verify_stories_green_when_counts_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            _write_manifest(cfg.manifests_dir, "S1.1", "E-01")
            _write_manifest(cfg.manifests_dir, "S2.1", "E-02")
            client = MagicMock()
            client.approximate_count.side_effect = lambda jql: (
                1 if "= TEST-100" in jql else 1 if "= TEST-200" in jql else 0
            )
            service = VerifyStoriesService(cfg, client, log=lambda _m: None)
            result = service.verify()
            self.assertTrue(result.green)
            self.assertEqual(result.total_manifests, 2)
            self.assertEqual(result.total_jira, 2)

    def test_verify_stories_reports_delta_when_mismatched(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            _write_manifest(cfg.manifests_dir, "S1.1", "E-01")
            client = MagicMock()
            client.approximate_count.return_value = 5
            service = VerifyStoriesService(cfg, client, log=lambda _m: None)
            result = service.verify()
            self.assertFalse(result.green)
            self.assertTrue(result.mismatches)

    def test_manifest_count_per_epic_handles_missing_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            counts = manifest_count_per_epic(cfg)
            self.assertEqual(counts, {"E-01": 0, "E-02": 0})


# ---------------------------------------------------------------------------
# reverse-sync service
# ---------------------------------------------------------------------------


def _adf_doc(blocks: list[dict]) -> dict:
    return {"type": "doc", "version": 1, "content": blocks}


def _heading2(text: str) -> dict:
    return {
        "type": "heading",
        "attrs": {"level": 2},
        "content": [{"type": "text", "text": text}],
    }


def _bullet_list(items: list[str]) -> dict:
    return {
        "type": "bulletList",
        "content": [
            {
                "type": "listItem",
                "content": [
                    {
                        "type": "paragraph",
                        "content": [{"type": "text", "text": item}],
                    }
                ],
            }
            for item in items
        ],
    }


class ReverseSyncParserTests(unittest.TestCase):
    def test_parse_sections_groups_by_h2(self) -> None:
        adf = _adf_doc(
            [
                _heading2("Goal"),
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": "demo"}],
                },
                _heading2("Acceptance Criteria"),
                _bullet_list(["AC one"]),
            ]
        )
        sections = parse_sections(adf)
        self.assertIn("Goal", sections)
        self.assertIn("Acceptance Criteria", sections)

    def test_parse_dependencies_picks_apart_lists(self) -> None:
        depends, blocks = parse_dependencies(
            ["Blocked by: S1.1, S1.2", "Blocks: S2.0"]
        )
        self.assertEqual(depends, ["S1.1", "S1.2"])
        self.assertEqual(blocks, ["S2.0"])

    def test_build_manifest_round_trips(self) -> None:
        cfg = _make_config(Path("/tmp/x"))
        adf = _adf_doc(
            [
                _heading2("Goal"),
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": "do the thing"}],
                },
                _heading2("Acceptance Criteria"),
                _bullet_list(["AC1", "AC2"]),
                _heading2("Dependencies"),
                _bullet_list(["Blocked by: S0.1", "Blocks: —"]),
                _heading2("References"),
                _bullet_list(
                    [
                        "Manifest: `docs/testpkg/stories/manifests/S1.1.yaml`",
                        "Spec refs: `spec.md`",
                        "Requires human intake approval before merge: NO",
                    ]
                ),
            ]
        )
        issue = {
            "key": "TEST-9001",
            "fields": {
                "summary": "[TEST] S1.1 do the thing",
                "description": adf,
                "labels": ["phase-2", "priority-P1"],
                "priority": {"name": "High"},
                "parent": {"key": "TEST-100"},
            },
        }
        s_id, manifest, warnings = build_manifest(issue, cfg, strict=False)
        self.assertEqual(s_id, "S1.1")
        self.assertEqual(manifest["epic"], "E-01")
        self.assertEqual(manifest["phase"], 2)
        self.assertEqual(manifest["priority"], "P1")
        self.assertEqual(manifest["acceptance"], ["AC1", "AC2"])
        self.assertEqual(manifest["depends_on"], ["S0.1"])
        self.assertEqual(warnings, [])


class ReverseSyncServiceTests(unittest.TestCase):
    def _issue(self) -> dict:
        return {
            "key": "TEST-9001",
            "fields": {
                "summary": "[TEST] S1.1 demo",
                "description": _adf_doc(
                    [
                        _heading2("Acceptance Criteria"),
                        _bullet_list(["AC1"]),
                    ]
                ),
                "labels": ["phase-1", "priority-P2"],
                "priority": {"name": "Medium"},
                "parent": {"key": "TEST-100"},
            },
        }

    def test_reverse_sync_writes_yaml_for_jira_only_stories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            client = MagicMock()
            client.search_jql_paged.return_value = [self._issue()]
            service = ReverseSyncService(cfg, client, log=lambda _m: None)
            result = service.reverse_sync()
            self.assertEqual(result.materialised, 1)
            self.assertTrue((cfg.manifests_dir / "S1.1.yaml").exists())

    def test_reverse_sync_skips_existing_manifests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            _write_manifest(cfg.manifests_dir, "S1.1", "E-01")
            client = MagicMock()
            client.search_jql_paged.return_value = [self._issue()]
            service = ReverseSyncService(cfg, client, log=lambda _m: None)
            result = service.reverse_sync()
            self.assertEqual(result.materialised, 0)
            self.assertEqual(result.skipped_existing, 1)

    def test_reverse_sync_dry_run_writes_no_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            client = MagicMock()
            client.search_jql_paged.return_value = [self._issue()]
            service = ReverseSyncService(cfg, client, log=lambda _m: None)
            result = service.reverse_sync(dry_run=True)
            self.assertTrue(result.dry_run)
            self.assertEqual(result.materialised, 0)
            self.assertFalse((cfg.manifests_dir / "S1.1.yaml").exists())


# ---------------------------------------------------------------------------
# sync-docs service
# ---------------------------------------------------------------------------


class SyncDocsResolverTests(unittest.TestCase):
    def test_resolve_repo_path_for_default_handle(self) -> None:
        cfg = _make_config(Path("/tmp/x"))
        self.assertEqual(
            resolve_repo_path("ARCHITECTURE", cfg),
            DEFAULT_REPO_PATHS["ARCHITECTURE"],
        )

    def test_resolve_repo_path_skips_confluence_only(self) -> None:
        cfg = _make_config(Path("/tmp/x"))
        for handle in CONFLUENCE_ONLY_HANDLES:
            self.assertIsNone(resolve_repo_path(handle, cfg))

    def test_resolve_repo_path_for_epic_handle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            (cfg.epic_docs_dir).mkdir(parents=True)
            (cfg.epic_docs_dir / "E-01-foundation.md").write_text(
                "# epic", encoding="utf-8"
            )
            self.assertEqual(
                resolve_repo_path("EPIC_E-01", cfg),
                "epics/E-01-foundation.md",
            )

    def test_resolve_repo_path_for_adr_handle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            (cfg.adr_dir).mkdir(parents=True)
            (cfg.adr_dir / "0001-some-decision.md").write_text(
                "# adr", encoding="utf-8"
            )
            self.assertEqual(
                resolve_repo_path("ADR_0001", cfg),
                "adrs/0001-some-decision.md",
            )

    def test_render_markdown_to_storage_returns_xhtml(self) -> None:
        out = render_markdown_to_storage("# Hello\n\nbody.\n")
        self.assertIsInstance(out, str)
        self.assertIn("Hello", out)

    def test_prepare_body_appends_authoring_footer_once(self) -> None:
        cfg = _make_config(Path("/tmp/x"))
        body = prepare_body("# t\n\nbody", "ARCHITECTURE.md", cfg)
        self.assertIn("Authoring source", body)
        # Idempotent — second call leaves marker in place, no second footer.
        body2 = prepare_body(body, "ARCHITECTURE.md", cfg)
        self.assertEqual(body.count("Authoring source"), 1)
        self.assertEqual(body2.count("Authoring source"), 1)


class SyncDocsServiceTests(unittest.TestCase):
    def test_sync_docs_renders_and_calls_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            (docs_dir / "ARCHITECTURE.md").write_text(
                "# Arch\n\nBody.", encoding="utf-8"
            )
            (docs_dir / "README.md").write_text("# r", encoding="utf-8")
            client = MagicMock()
            client.get_page.return_value = {
                "title": "Architecture",
                "version": {"number": 4},
            }
            service = SyncDocsService(cfg, client, log=lambda _m: None)
            result = service.sync(handles=["ARCHITECTURE"])
            self.assertEqual(result.successes, 1)
            self.assertEqual(result.failures, 0)
            client.update_page.assert_called_once()
            kwargs = client.update_page.call_args.kwargs
            self.assertEqual(kwargs["next_version"], 5)
            self.assertEqual(kwargs["body_representation"], "storage")

    def test_sync_docs_dry_run_skips_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            (docs_dir / "ARCHITECTURE.md").write_text("# x", encoding="utf-8")
            client = MagicMock()
            client.get_page.return_value = {
                "title": "Architecture",
                "version": {"number": 1},
            }
            service = SyncDocsService(cfg, client, log=lambda _m: None)
            result = service.sync(handles=["ARCHITECTURE"], dry_run=True)
            self.assertEqual(result.successes, 1)
            client.update_page.assert_not_called()

    def test_sync_docs_reports_missing_repo_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            client = MagicMock()
            service = SyncDocsService(cfg, client, log=lambda _m: None)
            result = service.sync(handles=["ARCHITECTURE"])
            self.assertEqual(result.failures, 1)

    def test_sync_docs_raises_when_doc_pages_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "testpkg"
            docs_dir.mkdir()
            cfg = _make_config(docs_dir)
            cfg.confluence.doc_pages.clear()
            client = MagicMock()
            service = SyncDocsService(cfg, client, log=lambda _m: None)
            with self.assertRaises(ValueError):
                service.sync()


# ---------------------------------------------------------------------------
# Smoke: confirm `import yaml`/`import requests` did NOT leak in.
# ---------------------------------------------------------------------------


class ImportSurfaceTests(unittest.TestCase):
    def test_no_yaml_import(self) -> None:
        from atlassiancli.application.framework_services import (
            create_stories_service,
            reverse_sync_service,
            sync_docs_service,
            verify_stories_service,
        )
        for mod in (
            create_stories_service,
            reverse_sync_service,
            sync_docs_service,
            verify_stories_service,
        ):
            self.assertFalse(
                hasattr(mod, "yaml"),
                f"{mod.__name__} should not have a 'yaml' top-level binding",
            )

    def test_framework_config_uses_local_yaml_codec(self) -> None:
        # If we accidentally swapped yaml_codec for PyYAML, this would fail.
        with patch(
            "atlassiancli.infrastructure.framework_config._yaml_safe_load",
            wraps=framework_config._yaml_safe_load,
        ) as wrapped:
            with tempfile.TemporaryDirectory() as tmp:
                docs_root = Path(tmp)
                (docs_root / "p").mkdir()
                (docs_root / "p" / ".docframework.yaml").write_text(
                    "product:\n  id: p\n  name: P\n"
                    "jira:\n  label_namespace: p\n  summary_prefix: \"[P]\"\n"
                    "confluence:\n  hub_page_id: 1\n",
                    encoding="utf-8",
                )
                framework_config.load_product_config("p", docs_root=docs_root)
            self.assertGreaterEqual(wrapped.call_count, 1)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
