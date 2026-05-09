"""Regression tests for the agent_adapter polish bundle (PR 18).

Covers four bugs surfaced during the live Jira test pass:

1. ``fetch_to_json`` rendered enum reprs (``"IssueType.STORY"``) instead of
   their values (``"Story"``).
2. ``fetch_to_json`` returned an empty string for ``status`` because the
   domain Issue model carries no status; the handler now pulls it via a
   light direct REST call.
3. ``transition`` dispatched through ``--json`` ignored ``--execute``,
   silently mutating Jira state on what operators thought was a dry-run.
4. ``comment_to_json`` always reported ``comment_id: None`` even on
   successful POST.
"""

from __future__ import annotations

import argparse
import unittest
from unittest.mock import MagicMock, patch

from atlassiancli.cli import agent_adapter
from atlassiancli.domain.value_objects import IssueType, Priority


# ---------------------------------------------------------------------------
# _enum_value
# ---------------------------------------------------------------------------


class EnumValueTests(unittest.TestCase):
    def test_unwraps_issue_type_enum_to_value(self) -> None:
        self.assertEqual(agent_adapter._enum_value(IssueType.STORY), "Story")
        self.assertEqual(agent_adapter._enum_value(IssueType.EPIC), "Epic")

    def test_unwraps_priority_enum_to_value(self) -> None:
        self.assertEqual(agent_adapter._enum_value(Priority.HIGHEST), "Highest")
        self.assertEqual(agent_adapter._enum_value(Priority.MEDIUM), "Medium")

    def test_none_returns_none(self) -> None:
        self.assertIsNone(agent_adapter._enum_value(None))

    def test_string_passthrough(self) -> None:
        self.assertEqual(agent_adapter._enum_value("ready"), "ready")


# ---------------------------------------------------------------------------
# _fetch_status — lightweight direct API call
# ---------------------------------------------------------------------------


class FetchStatusTests(unittest.TestCase):
    def _container_with(self, response_status: int, body: dict | None) -> MagicMock:
        api = MagicMock()
        resp = MagicMock()
        resp.status_code = response_status
        resp.json.return_value = body or {}
        api.get.return_value = resp
        container = MagicMock()
        container.jira_client.return_value = api
        return container

    def test_returns_status_name_on_200(self) -> None:
        container = self._container_with(
            200, {"fields": {"status": {"name": "In Progress"}}}
        )
        self.assertEqual(
            agent_adapter._fetch_status(container, "INOV-1"), "In Progress"
        )

    def test_returns_none_on_non_200(self) -> None:
        container = self._container_with(404, None)
        self.assertIsNone(agent_adapter._fetch_status(container, "INOV-1"))

    def test_returns_none_on_missing_status_field(self) -> None:
        container = self._container_with(200, {"fields": {}})
        self.assertIsNone(agent_adapter._fetch_status(container, "INOV-1"))

    def test_returns_none_when_api_raises(self) -> None:
        container = MagicMock()
        container.jira_client.side_effect = RuntimeError("boom")
        self.assertIsNone(agent_adapter._fetch_status(container, "INOV-1"))


# ---------------------------------------------------------------------------
# transition dry-run vs --execute through dispatch_json
# ---------------------------------------------------------------------------


class TransitionDryRunTests(unittest.TestCase):
    def _ns(self, **kwargs):
        defaults = {
            "command": "transition",
            "issue_key": "INOV-1",
            "transition_name": "In Progress",
            "execute": False,
        }
        defaults.update(kwargs)
        return argparse.Namespace(**defaults)

    def _container(self):
        repo = MagicMock()
        repo.get_available_transitions.return_value = [
            {"id": "21", "name": "In Progress"},
        ]
        repo.transition.return_value = True
        container = MagicMock()
        container._issue_repo = repo
        return container, repo

    def test_dry_run_does_not_call_repo_transition(self) -> None:
        container, repo = self._container()
        response = agent_adapter.dispatch_json(container, self._ns(execute=False))
        self.assertEqual(response.metadata["applied"], False)
        self.assertEqual(response.metadata["dry_run"], True)
        self.assertEqual(response.verdict, "PASS")
        repo.transition.assert_not_called()

    def test_execute_calls_repo_transition(self) -> None:
        container, repo = self._container()
        response = agent_adapter.dispatch_json(container, self._ns(execute=True))
        self.assertEqual(response.metadata["applied"], True)
        self.assertEqual(response.metadata["dry_run"], False)
        self.assertEqual(response.verdict, "PASS")
        repo.transition.assert_called_once()

    def test_unknown_transition_target_returns_failure(self) -> None:
        container, _ = self._container()
        response = agent_adapter.dispatch_json(
            container, self._ns(transition_name="Wormhole", execute=True)
        )
        self.assertEqual(response.verdict, "FAIL")
        self.assertEqual(response.findings[0].rule, "transition.unknown_target")


# ---------------------------------------------------------------------------
# comment_id reported on successful post
# ---------------------------------------------------------------------------


class CommentIdTests(unittest.TestCase):
    def _api_with(self, *, post_id: str | None, existing: list[dict]):
        api = MagicMock()
        # GET /comment returns existing comments (idempotency check)
        get_resp = MagicMock()
        get_resp.status_code = 200
        get_resp.json.return_value = {"comments": existing}
        api.get.return_value = get_resp
        # POST /comment returns the new comment object
        post_resp = MagicMock()
        post_resp.status_code = 201
        post_resp.json.return_value = (
            {"id": post_id, "body": "x"} if post_id else {}
        )
        api.post.return_value = post_resp
        container = MagicMock()
        container.jira_client.return_value = api
        return container, api

    def test_successful_post_captures_comment_id(self) -> None:
        container, _ = self._api_with(post_id="11982", existing=[])
        response = agent_adapter.comment_to_json(
            container, "INOV-1", "hello", idempotency_key="run-1"
        )
        self.assertEqual(response.verdict, "PASS")
        self.assertEqual(response.metadata["skipped"], False)
        self.assertEqual(response.metadata["comment_id"], "11982")

    def test_skip_path_includes_existing_comment_id(self) -> None:
        existing = [
            {
                "id": "8888",
                "body": {
                    "type": "doc",
                    "version": 1,
                    "content": [
                        {
                            "type": "paragraph",
                            "content": [
                                {"type": "text", "text": "hello\n\n[idempotency-key: run-1]"}
                            ],
                        }
                    ],
                },
            }
        ]
        container, api = self._api_with(post_id=None, existing=existing)
        response = agent_adapter.comment_to_json(
            container, "INOV-1", "hello", idempotency_key="run-1"
        )
        self.assertEqual(response.metadata["skipped"], True)
        self.assertEqual(response.metadata["comment_id"], "8888")
        # Idempotent skip must not POST.
        api.post.assert_not_called()

    def test_no_idempotency_key_still_returns_comment_id(self) -> None:
        container, _ = self._api_with(post_id="99", existing=[])
        response = agent_adapter.comment_to_json(
            container, "INOV-1", "hello", idempotency_key=None
        )
        self.assertEqual(response.metadata["comment_id"], "99")
