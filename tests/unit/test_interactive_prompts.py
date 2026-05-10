"""Unit tests for ``application/interactive_prompts.py``."""

from __future__ import annotations

import sys
import unittest
from unittest import mock

from atlassiancli.application.interactive_prompts import (
    CollisionAction,
    decide_collision_action,
    is_interactive_session,
)


class IsInteractiveSessionTests(unittest.TestCase):
    def test_non_interactive_flag_overrides_tty(self) -> None:
        with mock.patch.object(sys.stdin, "isatty", return_value=True):
            self.assertFalse(is_interactive_session(non_interactive=True))

    def test_no_tty_returns_false(self) -> None:
        with mock.patch.object(sys.stdin, "isatty", return_value=False):
            self.assertFalse(is_interactive_session(non_interactive=False))

    def test_tty_and_no_flag_returns_true(self) -> None:
        with mock.patch.object(sys.stdin, "isatty", return_value=True):
            self.assertTrue(is_interactive_session(non_interactive=False))

    def test_attribute_error_on_isatty_treated_as_non_tty(self) -> None:
        # Some sandboxed environments raise on isatty(); we must not
        # crash, just treat as non-interactive.
        with mock.patch.object(sys.stdin, "isatty", side_effect=ValueError):
            self.assertFalse(is_interactive_session(non_interactive=False))


class DecideCollisionActionTests(unittest.TestCase):
    def test_force_returns_overwrite_without_prompting(self) -> None:
        called: list[str] = []
        action = decide_collision_action(
            collisions=["a.md", "b.md"],
            non_interactive=False,
            force=True,
            write=lambda s: called.append(s),
            read_input=lambda _prompt: "k",  # would say keep — but force wins
        )
        self.assertIs(action, CollisionAction.OVERWRITE)
        self.assertEqual(called, [])  # no prompt at all

    def test_non_interactive_returns_keep_silently(self) -> None:
        # No prompt, no output — preserves the legacy quiet skip path.
        called: list[str] = []
        action = decide_collision_action(
            collisions=["a.md"],
            non_interactive=True,
            force=False,
            write=lambda s: called.append(s),
            read_input=lambda _prompt: pytest_should_not_run(),
        )
        self.assertIs(action, CollisionAction.KEEP)
        self.assertEqual(called, [])

    def test_interactive_keep_on_default_input(self) -> None:
        # Bare-Enter must default to keep so users who panic don't
        # accidentally overwrite their work.
        with mock.patch.object(sys.stdin, "isatty", return_value=True):
            action = decide_collision_action(
                collisions=["a.md"],
                non_interactive=False,
                force=False,
                write=lambda _s: None,
                read_input=lambda _prompt: "",
            )
        self.assertIs(action, CollisionAction.KEEP)

    def test_interactive_overwrite_on_o(self) -> None:
        with mock.patch.object(sys.stdin, "isatty", return_value=True):
            action = decide_collision_action(
                collisions=["a.md"],
                non_interactive=False,
                force=False,
                write=lambda _s: None,
                read_input=lambda _prompt: "o",
            )
        self.assertIs(action, CollisionAction.OVERWRITE)

    def test_interactive_abort_on_a(self) -> None:
        with mock.patch.object(sys.stdin, "isatty", return_value=True):
            action = decide_collision_action(
                collisions=["a.md"],
                non_interactive=False,
                force=False,
                write=lambda _s: None,
                read_input=lambda _prompt: "abort",
            )
        self.assertIs(action, CollisionAction.ABORT)

    def test_interactive_reprompts_on_invalid_input(self) -> None:
        # First answer is garbage; second is valid. Must not return
        # until a recognised choice arrives.
        answers = iter(["?", "wat", "k"])
        prompts_seen: list[str] = []
        outputs: list[str] = []

        def fake_input(prompt: str) -> str:
            prompts_seen.append(prompt)
            return next(answers)

        with mock.patch.object(sys.stdin, "isatty", return_value=True):
            action = decide_collision_action(
                collisions=["a.md"],
                non_interactive=False,
                force=False,
                write=outputs.append,
                read_input=fake_input,
            )
        self.assertIs(action, CollisionAction.KEEP)
        self.assertEqual(len(prompts_seen), 3)
        # Each invalid attempt must have produced a corrective hint.
        invalid_warnings = [s for s in outputs if "Unrecognised choice" in s]
        self.assertEqual(len(invalid_warnings), 2)

    def test_long_collision_list_truncates(self) -> None:
        outputs: list[str] = []
        with mock.patch.object(sys.stdin, "isatty", return_value=True):
            decide_collision_action(
                collisions=[f"file_{i}.md" for i in range(25)],
                non_interactive=False,
                force=False,
                write=lambda s: outputs.append(s),
                read_input=lambda _prompt: "k",
            )
        # Must NOT print all 25 paths — exactly 10 + an "and N more" line.
        path_lines = [s for s in outputs if s.strip().startswith("- ")]
        self.assertEqual(len(path_lines), 10)
        self.assertTrue(any("15 more" in s for s in outputs))


def pytest_should_not_run() -> str:
    """Sentinel to make sure read_input is never reached in non-interactive mode."""
    raise AssertionError("read_input should not be called in non-interactive mode")


if __name__ == "__main__":
    unittest.main()
