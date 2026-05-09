"""Unit tests for ``cli/review_handler.py`` — unified story-time review."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from atlassiancli.application.agent_response import AgentFinding, AgentResponse
from atlassiancli.cli.review_handler import _VERDICT_RANK, review_to_json


def _resp(
    verdict: str | None,
    findings: list[AgentFinding] | None = None,
    metadata: dict | None = None,
) -> AgentResponse:
    return AgentResponse(
        command="x",
        issue_key="INOV-1",
        verdict=verdict,
        score=None,
        threshold=None,
        findings=findings or [],
        metadata=metadata or {},
    )


def _finding(rule: str, severity: str = "major") -> AgentFinding:
    return AgentFinding(
        severity=severity, rule=rule, section=None, message=f"{rule} fired", fix_hint=None
    )


class WorstOfVerdictTests(unittest.TestCase):
    """The composite verdict is the worst-of across the three sources."""

    def _run_with(
        self,
        *,
        ready: AgentResponse,
        sop: AgentResponse,
        arch: AgentResponse,
    ) -> AgentResponse:
        container = MagicMock()
        with (
            patch(
                "atlassiancli.cli.agent_adapter.ready_to_json", return_value=ready
            ),
            patch(
                "atlassiancli.cli.sop_adapter.sop_story_check_to_json",
                return_value=sop,
            ),
            patch(
                "atlassiancli.cli.agent_adapter.architecture_to_json",
                return_value=arch,
            ),
        ):
            return review_to_json(container, "INOV-1")

    def test_all_pass_returns_pass(self) -> None:
        out = self._run_with(
            ready=_resp("READY"),
            sop=_resp("READY"),
            arch=_resp("PASS"),
        )
        # Worst-of where every source returned PASS/READY → highest-rank PASS.
        self.assertIn(out.verdict, ("PASS", "READY"))

    def test_any_fail_dominates(self) -> None:
        out = self._run_with(
            ready=_resp("READY"),
            sop=_resp("READY"),
            arch=_resp("FAIL", findings=[_finding("architecture.broken")]),
        )
        self.assertEqual(out.verdict, "FAIL")

    def test_not_ready_dominates_warn(self) -> None:
        out = self._run_with(
            ready=_resp("NOT_READY", findings=[_finding("ready.missing")]),
            sop=_resp("WARN"),
            arch=_resp("PASS"),
        )
        self.assertEqual(out.verdict, "NOT_READY")

    def test_warn_returned_when_warn_is_worst(self) -> None:
        out = self._run_with(
            ready=_resp("READY"),
            sop=_resp("WARN", findings=[_finding("sop.advisory", "minor")]),
            arch=_resp("PASS"),
        )
        self.assertEqual(out.verdict, "WARN")


class FindingMergeTests(unittest.TestCase):
    def test_findings_namespaced_by_source(self) -> None:
        container = MagicMock()
        with (
            patch(
                "atlassiancli.cli.agent_adapter.ready_to_json",
                return_value=_resp("NOT_READY", findings=[_finding("lint.section_missing")]),
            ),
            patch(
                "atlassiancli.cli.sop_adapter.sop_story_check_to_json",
                return_value=_resp(
                    "NOT_READY", findings=[_finding("arch.story.bounded_context")]
                ),
            ),
            patch(
                "atlassiancli.cli.agent_adapter.architecture_to_json",
                return_value=_resp("PASS", findings=[_finding("architecture.suggestion", "info")]),
            ),
        ):
            out = review_to_json(container, "INOV-1")

        rule_prefixes = sorted({f.rule.split(".")[0] for f in out.findings})
        self.assertEqual(rule_prefixes, ["architecture", "ready", "sop"])
        # Each source's rule appears under its own namespace.
        rules = {f.rule for f in out.findings}
        self.assertIn("ready.lint.section_missing", rules)
        self.assertIn("sop.arch.story.bounded_context", rules)
        self.assertIn("architecture.architecture.suggestion", rules)

    def test_per_source_metadata_present(self) -> None:
        container = MagicMock()
        with (
            patch(
                "atlassiancli.cli.agent_adapter.ready_to_json",
                return_value=_resp("READY", metadata={"score": 90}),
            ),
            patch(
                "atlassiancli.cli.sop_adapter.sop_story_check_to_json",
                return_value=_resp("READY"),
            ),
            patch(
                "atlassiancli.cli.agent_adapter.architecture_to_json",
                return_value=_resp("PASS"),
            ),
        ):
            out = review_to_json(container, "INOV-1")

        per = out.metadata["per_source"]
        self.assertEqual(set(per.keys()), {"ready", "sop", "architecture"})
        self.assertEqual(per["ready"]["verdict"], "READY")
        self.assertEqual(per["ready"]["finding_count"], 0)
        self.assertEqual(per["ready"]["metadata"]["score"], 90)


class SkipFlagsTests(unittest.TestCase):
    def test_skip_sop_omits_sop_source(self) -> None:
        container = MagicMock()
        with (
            patch(
                "atlassiancli.cli.agent_adapter.ready_to_json",
                return_value=_resp("READY"),
            ),
            patch(
                "atlassiancli.cli.sop_adapter.sop_story_check_to_json"
            ) as sop_mock,
            patch(
                "atlassiancli.cli.agent_adapter.architecture_to_json",
                return_value=_resp("PASS"),
            ),
        ):
            out = review_to_json(container, "INOV-1", skip_sop=True)

        sop_mock.assert_not_called()
        self.assertEqual(out.metadata["sources_run"], ["ready", "architecture"])

    def test_skip_architecture_omits_arch_source(self) -> None:
        container = MagicMock()
        with (
            patch(
                "atlassiancli.cli.agent_adapter.ready_to_json",
                return_value=_resp("READY"),
            ),
            patch(
                "atlassiancli.cli.sop_adapter.sop_story_check_to_json",
                return_value=_resp("READY"),
            ),
            patch(
                "atlassiancli.cli.agent_adapter.architecture_to_json"
            ) as arch_mock,
        ):
            out = review_to_json(container, "INOV-1", skip_architecture=True)

        arch_mock.assert_not_called()
        self.assertEqual(out.metadata["sources_run"], ["ready", "sop"])


class VerdictRankInvariantsTests(unittest.TestCase):
    """Sanity checks on the worst-of ordering table."""

    def test_fail_outranks_not_ready(self) -> None:
        self.assertGreater(_VERDICT_RANK["FAIL"], _VERDICT_RANK["NOT_READY"])

    def test_not_ready_outranks_warn(self) -> None:
        self.assertGreater(_VERDICT_RANK["NOT_READY"], _VERDICT_RANK["WARN"])

    def test_warn_outranks_pass(self) -> None:
        self.assertGreater(_VERDICT_RANK["WARN"], _VERDICT_RANK["PASS"])
        self.assertGreater(_VERDICT_RANK["WARN"], _VERDICT_RANK["READY"])
