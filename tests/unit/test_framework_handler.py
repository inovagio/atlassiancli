"""Unit tests for ``cli.framework_handler.FrameworkCommandHandler``.

Validates the CLI/JSON adapter contract: each subcommand maps to a service
call, ``--json`` flips to AgentResponse, idempotency is preserved.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from atlassiancli.cli.framework_handler import (
    FrameworkClientFactory,
    FrameworkCommandHandler,
)
from atlassiancli.domain.framework.config import (
    ConfluenceConfig,
    JiraConfig,
    PathsConfig,
    ProductConfig,
)


def _config(docs_dir: Path) -> ProductConfig:
    return ProductConfig(
        id="hpkg",
        name="Handler Pkg",
        docs_dir=docs_dir,
        jira=JiraConfig(
            cloud_site="x.atlassian.net",
            project_key="HX",
            default_assignee_email="",
            label_namespace="hpkg-ga-v1",
            summary_prefix="[HX]",
            epics={"E-01": "HX-100"},
        ),
        confluence=ConfluenceConfig(
            cloud_site="x.atlassian.net",
            space_key="HX",
            hub_page_id="11",
            doc_pages={"ARCHITECTURE": "1001"},
        ),
        paths=PathsConfig(
            manifests_dir="stories/manifests",
            evidence_dir="evidence",
            epic_docs_dir="epics",
            adr_dir="adrs",
        ),
    )


class _FakeLoader:
    """In-memory stand-in for the framework_config module."""

    def __init__(self, cfg: ProductConfig, *, creds_ok: bool = True):
        self._cfg = cfg
        self._creds_ok = creds_ok
        self.creds_calls = 0

    def load_product_config(self, product: str) -> ProductConfig:
        return self._cfg

    def get_credentials(self) -> tuple[str, str]:
        self.creds_calls += 1
        if not self._creds_ok:
            sys.exit(2)
        return ("a@b", "tok")

    def list_configured_products(self) -> list[str]:
        return [self._cfg.id]


def _factory_from_mocks(
    jira_client: MagicMock, confluence_client: MagicMock
) -> FrameworkClientFactory:
    factory = FrameworkClientFactory(jira_api=MagicMock(), confluence_api=MagicMock())

    factory.jira = lambda: jira_client  # type: ignore[assignment, method-assign]
    factory.confluence = (  # type: ignore[assignment, method-assign]
        lambda: confluence_client
    )
    return factory


class HandlerVerifyTests(unittest.TestCase):
    def test_handle_verify_stories_returns_json_when_flag_set(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "hpkg"
            docs_dir.mkdir()
            (docs_dir / "stories" / "manifests").mkdir(parents=True)
            cfg = _config(docs_dir)
            jira = MagicMock()
            jira.approximate_count.return_value = 0
            handler = FrameworkCommandHandler(
                _factory_from_mocks(jira, MagicMock()),
                _FakeLoader(cfg),
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = handler.handle_verify_stories("hpkg", json_output=True)
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["command"], "framework.verify-stories")
            self.assertIn("rows", payload["metadata"])

    def test_handle_verify_stories_human_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "hpkg"
            docs_dir.mkdir()
            (docs_dir / "stories" / "manifests").mkdir(parents=True)
            cfg = _config(docs_dir)
            jira = MagicMock()
            jira.approximate_count.return_value = 0
            handler = FrameworkCommandHandler(
                _factory_from_mocks(jira, MagicMock()),
                _FakeLoader(cfg),
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                handler.handle_verify_stories("hpkg", json_output=False)
            self.assertIn("TOTAL", buf.getvalue())


class HandlerCreateStoriesTests(unittest.TestCase):
    def test_create_stories_dry_run_human(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "hpkg"
            docs_dir.mkdir()
            (docs_dir / "stories" / "manifests").mkdir(parents=True)
            (docs_dir / "stories" / "manifests" / "S1.1.yaml").write_text(
                "id: S1.1\nepic: E-01\ntitle: x\n", encoding="utf-8"
            )
            cfg = _config(docs_dir)
            jira = MagicMock()
            handler = FrameworkCommandHandler(
                _factory_from_mocks(jira, MagicMock()),
                _FakeLoader(cfg),
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = handler.handle_create_stories(
                    "hpkg",
                    filter_epic=None,
                    filter_id=None,
                    dry_run=True,
                    skip_link_pass=True,
                    no_transition=True,
                    json_output=False,
                )
            self.assertEqual(rc, 0)
            jira.create_issue.assert_not_called()


class HandlerSyncDocsTests(unittest.TestCase):
    def test_sync_docs_returns_failure_for_missing_repo_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "hpkg"
            docs_dir.mkdir()
            cfg = _config(docs_dir)
            confluence = MagicMock()
            handler = FrameworkCommandHandler(
                _factory_from_mocks(MagicMock(), confluence),
                _FakeLoader(cfg),
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = handler.handle_sync_docs("hpkg", doc=None, dry_run=True, json_output=True)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["verdict"], "FAIL")
            self.assertEqual(rc, 1)


class HandlerBootstrapTests(unittest.TestCase):
    def test_framework_bootstrap_validates_config_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "hpkg"
            docs_dir.mkdir()
            cfg = _config(docs_dir)
            handler = FrameworkCommandHandler(
                _factory_from_mocks(MagicMock(), MagicMock()),
                _FakeLoader(cfg),
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = handler.handle_bootstrap("hpkg", json_output=True)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["command"], "framework.bootstrap")
            self.assertIn("next_steps", payload["metadata"])
            self.assertEqual(rc, 0)


class HandlerBootstrapAutoSopsTests(unittest.TestCase):
    """Cover the PR 21 wiring: bootstrap --auto-sops and regenerate-sops."""

    def _isolated_handler(
        self, tmp: Path
    ) -> tuple[FrameworkCommandHandler, _FakeLoader]:
        cfg = _config(tmp / "docs" / "demo")
        loader = _FakeLoader(cfg)
        handler = FrameworkCommandHandler(
            _factory_from_mocks(MagicMock(), MagicMock()), loader
        )
        return handler, loader

    def test_bootstrap_with_auto_sops_emits_python_sop_set(self) -> None:
        import os

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "pyproject.toml").write_text("[tool.ruff]\n", encoding="utf-8")
            (tmp / "src").mkdir()
            (tmp / "src" / "main.py").write_text("", encoding="utf-8")
            handler, _ = self._isolated_handler(tmp)
            cwd = os.getcwd()
            try:
                os.chdir(td)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = handler.handle_bootstrap(
                        "demo",
                        json_output=True,
                        product_name="Demo",
                        auto_sops=True,
                    )
            finally:
                os.chdir(cwd)
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["metadata"]["mode"], "scaffold")
            autogen = payload["metadata"]["autogen"]
            self.assertTrue(autogen["ran"])
            self.assertEqual(autogen["primary_language"], "python")
            sops_dir = tmp / "docs" / "demo" / "sops"
            self.assertTrue((sops_dir / "sop-manifest.yaml").is_file())
            manifest_text = (sops_dir / "sop-manifest.yaml").read_text(
                encoding="utf-8"
            )
            self.assertIn('linter: "ruff"', manifest_text)

    def test_bootstrap_with_no_auto_sops_skips_sop_set(self) -> None:
        import os

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "pyproject.toml").write_text("", encoding="utf-8")
            handler, _ = self._isolated_handler(tmp)
            cwd = os.getcwd()
            try:
                os.chdir(td)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = handler.handle_bootstrap(
                        "demo",
                        json_output=True,
                        product_name="Demo",
                        auto_sops=False,
                    )
            finally:
                os.chdir(cwd)
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertNotIn("autogen", payload["metadata"])
            sops_dir = tmp / "docs" / "demo" / "sops"
            self.assertFalse(sops_dir.exists())

    def test_bootstrap_with_lang_override_pins_chosen_language(self) -> None:
        import os

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # Mark project as python on disk but force go via override.
            (tmp / "pyproject.toml").write_text("", encoding="utf-8")
            handler, _ = self._isolated_handler(tmp)
            cwd = os.getcwd()
            try:
                os.chdir(td)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    handler.handle_bootstrap(
                        "demo",
                        json_output=True,
                        product_name="Demo",
                        auto_sops=True,
                        lang_override="go",
                    )
            finally:
                os.chdir(cwd)
            sops_dir = tmp / "docs" / "demo" / "sops"
            manifest_text = (sops_dir / "sop-manifest.yaml").read_text(
                encoding="utf-8"
            )
            self.assertIn('linter: "golangci-lint"', manifest_text)


class HandlerRegenerateSopsTests(unittest.TestCase):
    def test_regenerate_fails_when_docs_dir_missing(self) -> None:
        import os

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "pyproject.toml").write_text("", encoding="utf-8")
            handler = FrameworkCommandHandler(
                _factory_from_mocks(MagicMock(), MagicMock()),
                _FakeLoader(_config(tmp / "docs" / "demo")),
            )
            cwd = os.getcwd()
            try:
                os.chdir(td)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = handler.handle_regenerate_sops(
                        "demo", json_output=True
                    )
            finally:
                os.chdir(cwd)
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["verdict"], "FAIL")

    def test_regenerate_happy_path_writes_sops(self) -> None:
        import os

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "pyproject.toml").write_text("", encoding="utf-8")
            (tmp / "docs" / "demo").mkdir(parents=True)
            handler = FrameworkCommandHandler(
                _factory_from_mocks(MagicMock(), MagicMock()),
                _FakeLoader(_config(tmp / "docs" / "demo")),
            )
            cwd = os.getcwd()
            try:
                os.chdir(td)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = handler.handle_regenerate_sops(
                        "demo", json_output=True
                    )
            finally:
                os.chdir(cwd)
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["metadata"]["primary_language"], "python")
            self.assertTrue(
                (tmp / "docs" / "demo" / "sops" / "sop-manifest.yaml").is_file()
            )

    def test_regenerate_unknown_stack_without_override_fails(self) -> None:
        import os

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # No marker files at all.
            (tmp / "docs" / "demo").mkdir(parents=True)
            handler = FrameworkCommandHandler(
                _factory_from_mocks(MagicMock(), MagicMock()),
                _FakeLoader(_config(tmp / "docs" / "demo")),
            )
            cwd = os.getcwd()
            try:
                os.chdir(td)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = handler.handle_regenerate_sops(
                        "demo", json_output=True
                    )
            finally:
                os.chdir(cwd)
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["verdict"], "FAIL")
            self.assertIn("could not detect", payload["findings"][0]["message"])

    def test_regenerate_with_unknown_lang_override_fails(self) -> None:
        import os

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "docs" / "demo").mkdir(parents=True)
            handler = FrameworkCommandHandler(
                _factory_from_mocks(MagicMock(), MagicMock()),
                _FakeLoader(_config(tmp / "docs" / "demo")),
            )
            cwd = os.getcwd()
            try:
                os.chdir(td)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = handler.handle_regenerate_sops(
                        "demo",
                        json_output=True,
                        lang_override="cobol",
                    )
            finally:
                os.chdir(cwd)
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertIn("unknown --lang", payload["findings"][0]["message"])


class HandlerErrorPathTests(unittest.TestCase):
    def test_reverse_sync_unknown_epic_emits_failure_envelope(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "hpkg"
            docs_dir.mkdir()
            (docs_dir / "stories" / "manifests").mkdir(parents=True)
            cfg = _config(docs_dir)
            handler = FrameworkCommandHandler(
                _factory_from_mocks(MagicMock(), MagicMock()),
                _FakeLoader(cfg),
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = handler.handle_reverse_sync(
                    "hpkg",
                    filter_epic="E-99",
                    dry_run=False,
                    strict=False,
                    json_output=True,
                )
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["verdict"], "FAIL")
            self.assertEqual(rc, 1)


# Helper for assert: the handler's argparse namespace shape.
def _ns(**kwargs: object) -> SimpleNamespace:  # pragma: no cover - helper
    return SimpleNamespace(**kwargs)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
