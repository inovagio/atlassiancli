"""Tests for the PR-4 agent-callable layer.

Covers:
  * The global ``--json`` flag switches output format.
  * The exit-code contract from PLAN §6.4 (0 / 1 / 2 / 75 / 77).
  * The composite ``analyse ready`` gate (READY vs NOT_READY).
  * ``analyse fetch`` returns the full structured story.
  * ``enhance`` dry-run vs ``--apply`` writes / does not write.
  * ``template story`` emits the 11-section skeleton.
  * ``comment --idempotency-key`` skips duplicate posts.
  * ``sprint current`` and ``sprint stories`` happy paths.

All Jira / HTTP calls are mocked — no live network is required.
"""

from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

from atlassiancli.application.agent_response import (
    AgentFinding,
    AgentResponse,
)
from atlassiancli.cli import agent_adapter
from atlassiancli.cli.main import main
from atlassiancli.infrastructure.http_client import (
    HttpAuthError,
    HttpClientError,
    HttpRateLimitError,
    HttpTransientError,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


class _FakeApiResponse:
    def __init__(self, status_code: int, payload: object) -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = json.dumps(payload) if not isinstance(payload, str) else payload

    def json(self) -> object:
        return self._payload


def _make_story(**overrides: object) -> MagicMock:
    """Build a Story-like MagicMock with the attributes the adapter reads."""
    sp_obj = MagicMock()
    sp_obj.value = overrides.get("story_points", 3)
    key_obj = MagicMock()
    key_obj.key = overrides.get("issue_key", "PROJ-1")
    story = MagicMock()
    story.key = key_obj
    story.title = overrides.get("title", "Sample story")
    story.description = overrides.get("description", "Some description")
    story.status = overrides.get("status", "To Do")
    story.priority = overrides.get("priority", "medium")
    story.assignee = overrides.get("assignee")
    # MagicMock auto-creates attributes; explicitly null assignee_email so
    # the adapter's ``getattr(..., "assignee_email", None)`` fallback
    # doesn't return a Mock instance and accidentally satisfy a truthy check.
    story.assignee_email = overrides.get("assignee_email")
    story.story_points = sp_obj
    story.acceptance_criteria = overrides.get("acceptance_criteria", [])
    story.affected_modules = overrides.get("affected_modules", [])
    story.integration_points = overrides.get("integration_points", [])
    story.themes = overrides.get("themes", [])
    story.issue_type = "Story"
    story.update_description = MagicMock()
    return story


def _build_container() -> MagicMock:
    """Build a CompositionRoot-shaped mock with the adapter's surface."""
    container = MagicMock()
    container._issue_repo = MagicMock()
    container._config = MagicMock(board_id=42)
    container.jira_client = MagicMock(return_value=MagicMock())
    container.issue_analysis_service = MagicMock()
    container.prepare_story_service = MagicMock()
    container.standardize_story_service = MagicMock()
    return container


# ---------------------------------------------------------------------------
# AgentResponse envelope shape
# ---------------------------------------------------------------------------


class AgentResponseTests(unittest.TestCase):
    """The envelope dataclass round-trips to a stable JSON shape."""

    def test_to_dict_keys_are_in_documented_order(self) -> None:
        resp = AgentResponse(
            command="analyse.lint",
            issue_key="PROJ-1",
            verdict="PASS",
            score=87,
            threshold=80,
            findings=[
                AgentFinding(
                    severity="info",
                    rule="r",
                    section=None,
                    message="m",
                    fix_hint=None,
                )
            ],
            metadata={"x": 1},
        )
        d = resp.to_dict()
        self.assertEqual(
            list(d.keys()),
            ["issue_key", "command", "verdict", "score", "threshold", "findings", "metadata"],
        )

    def test_to_json_is_parseable(self) -> None:
        resp = AgentResponse.success(command="x")
        parsed = json.loads(resp.to_json())
        self.assertEqual(parsed["command"], "x")
        self.assertEqual(parsed["findings"], [])
        self.assertIn("fetched_at", parsed["metadata"])

    def test_failure_constructor_sets_verdict_fail(self) -> None:
        resp = AgentResponse.failure(
            command="analyse.lint",
            findings=[
                AgentFinding(
                    severity="critical",
                    rule="x",
                    section=None,
                    message="m",
                )
            ],
        )
        self.assertEqual(resp.verdict, "FAIL")
        self.assertEqual(len(resp.findings), 1)


# ---------------------------------------------------------------------------
# Global --json flag + exit-code contract
# ---------------------------------------------------------------------------


class CliJsonOutputTests(unittest.TestCase):
    """``--json`` switches every supported subcommand's output format."""

    def _run(self, argv: list[str]) -> tuple[int, str]:
        buf = io.StringIO()
        with patch.object(sys, "argv", argv), redirect_stdout(buf):
            try:
                code = main()
            except SystemExit as exc:
                code = int(exc.code or 0)
        return code, buf.getvalue()

    def test_global_json_flag_switches_output_format(self) -> None:
        code, out = self._run(["atlassiancli", "--json", "template", "story"])
        self.assertEqual(code, 0)
        parsed = json.loads(out)
        self.assertEqual(parsed["command"], "template.story")
        self.assertEqual(parsed["verdict"], "PASS")
        self.assertIn("template", parsed["metadata"])

    def test_template_story_emits_11_section_skeleton(self) -> None:
        # Human path emits raw markdown; section headers are present.
        code, out = self._run(["atlassiancli", "template", "story"])
        self.assertEqual(code, 0)
        for section in agent_adapter.REQUIRED_STORY_SECTIONS:
            self.assertIn(f"## {section}", out)

    def test_template_epic_emits_epic_skeleton(self) -> None:
        code, out = self._run(["atlassiancli", "template", "epic"])
        self.assertEqual(code, 0)
        self.assertIn("## Objective", out)
        self.assertIn("## KPIs", out)


class ExitCodeContractTests(unittest.TestCase):
    """Exit codes per PLAN §6.4: 0 / 1 / 2 / 75 / 77."""

    def _run_with_exception(self, exc: Exception) -> tuple[int, str]:
        buf = io.StringIO()
        with (
            patch("atlassiancli.cli.main.CompositionRoot.create") as create_mock,
            patch.object(
                sys,
                "argv",
                ["atlassiancli", "--json", "analyse", "lint", "PROJ-1"],
            ),
            redirect_stdout(buf),
        ):
            container = _build_container()
            create_mock.return_value = container
            container.issue_analysis_service.return_value.lint_issue.side_effect = exc
            try:
                code = main()
            except SystemExit as e:
                code = int(e.code or 0)
        return code, buf.getvalue()

    def test_exit_code_77_on_auth_error(self) -> None:
        code, _ = self._run_with_exception(HttpAuthError("auth fail", status=401))
        self.assertEqual(code, 77)

    def test_exit_code_75_on_rate_limit(self) -> None:
        code, _ = self._run_with_exception(
            HttpRateLimitError("rl", status=429, retry_after_seconds=1.0)
        )
        self.assertEqual(code, 75)

    def test_exit_code_75_on_transient(self) -> None:
        code, _ = self._run_with_exception(HttpTransientError("503", status=503))
        self.assertEqual(code, 75)

    def test_exit_code_1_on_client_error(self) -> None:
        code, _ = self._run_with_exception(HttpClientError("404", status=404))
        self.assertEqual(code, 1)

    def test_json_error_response_on_failure(self) -> None:
        code, out = self._run_with_exception(
            HttpAuthError("auth fail", status=401)
        )
        self.assertEqual(code, 77)
        parsed = json.loads(out)
        self.assertEqual(parsed["verdict"], "FAIL")
        self.assertEqual(parsed["metadata"]["exit_code"], 77)
        self.assertEqual(parsed["metadata"]["exception_type"], "HttpAuthError")
        self.assertEqual(len(parsed["findings"]), 1)
        self.assertEqual(parsed["findings"][0]["rule"], "execution.error")

    def test_argparse_bad_usage_exits_2(self) -> None:
        # Unknown subcommand triggers argparse's SystemExit(2).
        buf = io.StringIO()
        with (
            patch.object(sys, "argv", ["atlassiancli", "totally-not-a-command"]),
            redirect_stdout(buf),
        ):
            with self.assertRaises(SystemExit) as ctx:
                main()
            self.assertEqual(int(ctx.exception.code or 0), 2)


# ---------------------------------------------------------------------------
# analyse ready (composite gate) + analyse fetch
# ---------------------------------------------------------------------------


class AnalyseReadyTests(unittest.TestCase):
    """Composite gate combines lint + atomicity + section-completeness."""

    def _all_sections_description(self) -> str:
        # Build a description that contains every required section header.
        return "\n\n".join(
            f"## {section}\n\nbody" for section in agent_adapter.REQUIRED_STORY_SECTIONS
        )

    def test_analyse_ready_composite_pass(self) -> None:
        container = _build_container()
        story = _make_story(description=self._all_sections_description())
        container._issue_repo.find_by_key.return_value = story

        # High-quality lint result + atomic story.
        from atlassiancli.application.dtos import Result

        container.issue_analysis_service.return_value.lint_issue.return_value = Result.ok(
            {
                "issue_key": "PROJ-1",
                "readiness_level": "ready",
                "readiness_score": 95,
                "issues": [],
                "missing_fields": [],
                "suggestions": [],
            }
        )
        container.issue_analysis_service.return_value.analyze_atomicity.return_value = Result.ok(
            {
                "issue_key": "PROJ-1",
                "is_atomic": True,
                "atomicity_score": 90,
                "estimated_days": 1.0,
                "should_split": False,
                "issues": [],
                "split_suggestions": [],
            }
        )

        resp = agent_adapter.ready_to_json(container, "PROJ-1")
        self.assertEqual(resp.verdict, "READY")
        self.assertTrue(resp.metadata["lint_pass"])
        self.assertTrue(resp.metadata["atomic_pass"])
        self.assertTrue(resp.metadata["sections_pass"])
        self.assertEqual(resp.metadata["missing_sections"], [])

    def test_analyse_ready_composite_fail(self) -> None:
        container = _build_container()
        story = _make_story(description="too short")
        container._issue_repo.find_by_key.return_value = story

        from atlassiancli.application.dtos import Result

        container.issue_analysis_service.return_value.lint_issue.return_value = Result.ok(
            {
                "issue_key": "PROJ-1",
                "readiness_level": "needs_work",
                "readiness_score": 40,
                "issues": ["Description too brief"],
                "missing_fields": ["description"],
                "suggestions": ["Expand description"],
            }
        )
        container.issue_analysis_service.return_value.analyze_atomicity.return_value = Result.ok(
            {
                "issue_key": "PROJ-1",
                "is_atomic": False,
                "atomicity_score": 50,
                "estimated_days": 4.0,
                "should_split": True,
                "issues": ["sp too high"],
                "split_suggestions": ["split it"],
            }
        )

        resp = agent_adapter.ready_to_json(container, "PROJ-1")
        self.assertEqual(resp.verdict, "NOT_READY")
        self.assertFalse(resp.metadata["lint_pass"])
        self.assertFalse(resp.metadata["atomic_pass"])
        self.assertFalse(resp.metadata["sections_pass"])
        self.assertGreater(len(resp.metadata["missing_sections"]), 0)

    def test_analyse_fetch_returns_full_story(self) -> None:
        container = _build_container()
        story = _make_story(
            title="A real story",
            description="long body",
            acceptance_criteria=["AC1", "AC2"],
        )
        container._issue_repo.find_by_key.return_value = story

        resp = agent_adapter.fetch_to_json(container, "PROJ-1")
        self.assertIsNone(resp.verdict)
        self.assertEqual(resp.metadata["story"]["title"], "A real story")
        self.assertEqual(
            resp.metadata["story"]["acceptance_criteria"], ["AC1", "AC2"]
        )

    def test_analyse_fetch_not_found_returns_failure(self) -> None:
        container = _build_container()
        container._issue_repo.find_by_key.return_value = None

        resp = agent_adapter.fetch_to_json(container, "PROJ-999")
        self.assertEqual(resp.verdict, "FAIL")
        self.assertEqual(resp.findings[0].rule, "fetch.not_found")


# ---------------------------------------------------------------------------
# enhance dry-run / apply
# ---------------------------------------------------------------------------


class EnhanceTests(unittest.TestCase):
    """``enhance`` is read-only by default; ``--apply`` writes."""

    def _wire_prepare_ok(self, container: MagicMock) -> None:
        from atlassiancli.application.dtos import PrepareStoryResponse, Result

        container.prepare_story_service.return_value.prepare_story.return_value = Result.ok(
            PrepareStoryResponse(
                issue_key="PROJ-1",
                specification="# Proposed new description\nbody",
                updated=False,
            )
        )

    def test_enhance_dry_run_does_not_write(self) -> None:
        container = _build_container()
        self._wire_prepare_ok(container)
        story = _make_story()
        container._issue_repo.find_by_key.return_value = story

        resp = agent_adapter.enhance_to_json(container, "PROJ-1", apply=False)

        self.assertEqual(resp.verdict, "PASS")
        self.assertFalse(resp.metadata["applied"])
        self.assertIn("Proposed new description", resp.metadata["proposed_description"])
        # Critically: update_description was NOT called.
        story.update_description.assert_not_called()
        container._issue_repo.update.assert_not_called()

    def test_enhance_apply_does_write(self) -> None:
        container = _build_container()
        self._wire_prepare_ok(container)
        story = _make_story()
        container._issue_repo.find_by_key.return_value = story

        from atlassiancli.application.dtos import Result, StandardizeStoryResponse

        container.standardize_story_service.return_value.standardize_story.return_value = Result.ok(
            StandardizeStoryResponse(
                standardized=["PROJ-1"], skipped=[], failed=[]
            )
        )

        resp = agent_adapter.enhance_to_json(container, "PROJ-1", apply=True)

        self.assertEqual(resp.verdict, "PASS")
        self.assertTrue(resp.metadata["applied"])
        story.update_description.assert_called_once()
        container._issue_repo.update.assert_called_once()


# ---------------------------------------------------------------------------
# Idempotent comment / link-pr
# ---------------------------------------------------------------------------


class IdempotencyTests(unittest.TestCase):
    """Idempotency-key skips duplicate comments; remote-link skips dup URLs."""

    def test_comment_idempotency_key_skips_existing(self) -> None:
        container = _build_container()
        api = container.jira_client.return_value
        # GET existing comments returns one with the marker already.
        api.get.return_value = _FakeApiResponse(
            200,
            {
                "comments": [
                    {
                        "body": {
                            "type": "doc",
                            "content": [
                                {
                                    "type": "paragraph",
                                    "content": [
                                        {
                                            "type": "text",
                                            "text": "earlier comment [idempotency-key: run-123]",
                                        }
                                    ],
                                }
                            ],
                        }
                    }
                ]
            },
        )

        resp = agent_adapter.comment_to_json(
            container,
            "PROJ-1",
            "hello world",
            idempotency_key="run-123",
        )

        self.assertEqual(resp.verdict, "PASS")
        self.assertTrue(resp.metadata["skipped"])
        api.post.assert_not_called()

    def test_comment_without_marker_posts(self) -> None:
        container = _build_container()
        api = container.jira_client.return_value
        api.get.return_value = _FakeApiResponse(200, {"comments": []})
        api.post.return_value = _FakeApiResponse(201, {"id": "9001"})

        resp = agent_adapter.comment_to_json(
            container,
            "PROJ-1",
            "hello world",
            idempotency_key="run-999",
        )

        self.assertEqual(resp.verdict, "PASS")
        self.assertFalse(resp.metadata["skipped"])
        api.post.assert_called_once()

    def test_link_pr_skips_duplicate_url(self) -> None:
        container = _build_container()
        api = container.jira_client.return_value
        api.get.return_value = _FakeApiResponse(
            200,
            [{"object": {"url": "https://github.com/x/y/pull/1"}}],
        )

        resp = agent_adapter.link_pr_to_json(
            container, "PROJ-1", "https://github.com/x/y/pull/1"
        )

        self.assertTrue(resp.metadata["skipped"])
        api.post.assert_not_called()


# ---------------------------------------------------------------------------
# Sprint discovery
# ---------------------------------------------------------------------------


class SprintTests(unittest.TestCase):
    """``sprint current`` + ``sprint stories`` happy paths."""

    def test_sprint_current_returns_active_sprint(self) -> None:
        container = _build_container()
        api = container.jira_client.return_value
        api.get.return_value = _FakeApiResponse(
            200,
            {
                "values": [
                    {
                        "id": 47,
                        "name": "Sprint 47",
                        "state": "active",
                        "startDate": "2026-05-01",
                        "endDate": "2026-05-15",
                    }
                ]
            },
        )

        resp = agent_adapter.sprint_current_to_json(container, board_id=42)

        self.assertEqual(resp.verdict, "PASS")
        self.assertEqual(resp.metadata["sprint_id"], "47")
        self.assertEqual(resp.metadata["state"], "active")

    def test_sprint_current_no_active_returns_warn(self) -> None:
        container = _build_container()
        api = container.jira_client.return_value
        api.get.return_value = _FakeApiResponse(200, {"values": []})

        resp = agent_adapter.sprint_current_to_json(container, board_id=42)

        self.assertEqual(resp.verdict, "WARN")

    def test_sprint_stories_priority_order(self) -> None:
        container = _build_container()
        # Three stories: medium, highest, low — expect highest first.
        s_low = _make_story(issue_key="P-1", priority="low")
        s_high = _make_story(issue_key="P-2", priority="highest")
        s_med = _make_story(issue_key="P-3", priority="medium")
        container._issue_repo.find_by_sprint.return_value = [
            s_low,
            s_med,
            s_high,
        ]

        resp = agent_adapter.sprint_stories_to_json(
            container, sprint_id=47, unassigned=False, priority_order=True
        )

        keys = [row["key"] for row in resp.metadata["stories"]]
        self.assertEqual(keys[0], "P-2")  # highest priority bubbled up

    def test_sprint_stories_unassigned_filter(self) -> None:
        container = _build_container()
        s_assigned = _make_story(issue_key="P-1", assignee="alice@x.io")
        s_unassigned = _make_story(issue_key="P-2", assignee=None)
        container._issue_repo.find_by_sprint.return_value = [
            s_assigned,
            s_unassigned,
        ]

        resp = agent_adapter.sprint_stories_to_json(
            container, sprint_id=47, unassigned=True, priority_order=False
        )

        keys = [row["key"] for row in resp.metadata["stories"]]
        self.assertEqual(keys, ["P-2"])


# ---------------------------------------------------------------------------
# Section detector
# ---------------------------------------------------------------------------


class SectionDetectorTests(unittest.TestCase):
    """``detect_present_sections`` is the heart of the section-completeness gate."""

    def test_detects_markdown_h2(self) -> None:
        text = "## Overview\nfoo\n\n## Acceptance Criteria\nbar"
        present = agent_adapter.detect_present_sections(text)
        self.assertIn("Overview", present)
        self.assertIn("Acceptance Criteria", present)

    def test_detects_wiki_h2(self) -> None:
        text = "h2. Overview\n\nh2. Definition of Done"
        present = agent_adapter.detect_present_sections(text)
        self.assertIn("Overview", present)
        self.assertIn("Definition of Done", present)

    def test_empty_description_yields_empty(self) -> None:
        self.assertEqual(agent_adapter.detect_present_sections(None), [])
        self.assertEqual(agent_adapter.detect_present_sections(""), [])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
