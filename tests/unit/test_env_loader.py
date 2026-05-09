"""Unit tests for ``atlassiancli.infrastructure.env_loader``."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atlassiancli.infrastructure.env_loader import load_env_file


def _write(tmpdir: Path, content: str) -> Path:
    """Write ``content`` to a fresh ``.env`` file inside ``tmpdir``."""
    path = tmpdir / ".env"
    path.write_text(content, encoding="utf-8")
    return path


class SimpleParseTests(unittest.TestCase):
    def test_simple_key_value(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), "FOO=bar\nBAZ=qux\n")
            with patch.dict(os.environ, {}, clear=False):
                # Ensure the keys are not pre-populated.
                os.environ.pop("FOO", None)
                os.environ.pop("BAZ", None)
                parsed = load_env_file(path)
        self.assertEqual(parsed, {"FOO": "bar", "BAZ": "qux"})

    def test_empty_value(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), "EMPTY=\n")
            os.environ.pop("EMPTY", None)
            parsed = load_env_file(path)
        self.assertEqual(parsed["EMPTY"], "")


class QuotedValueTests(unittest.TestCase):
    def test_quoted_values_double(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), 'KEY="hello world"\n')
            os.environ.pop("KEY", None)
            parsed = load_env_file(path)
        self.assertEqual(parsed["KEY"], "hello world")

    def test_quoted_values_single(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), "KEY='hello world'\n")
            os.environ.pop("KEY", None)
            parsed = load_env_file(path)
        self.assertEqual(parsed["KEY"], "hello world")

    def test_quoted_value_preserves_special_chars(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), 'KEY="value with # and = signs"\n')
            os.environ.pop("KEY", None)
            parsed = load_env_file(path)
        self.assertEqual(parsed["KEY"], "value with # and = signs")


class CommentTests(unittest.TestCase):
    def test_comments_full_line_and_trailing(self) -> None:
        content = (
            "# full-line comment\n"
            "FOO=bar  # trailing comment\n"
            "BAZ=qux # another\n"
            "  # indented full-line\n"
        )
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), content)
            os.environ.pop("FOO", None)
            os.environ.pop("BAZ", None)
            parsed = load_env_file(path)
        self.assertEqual(parsed, {"FOO": "bar", "BAZ": "qux"})


class EmptyLineTests(unittest.TestCase):
    def test_empty_lines_ignored(self) -> None:
        content = "\nFOO=bar\n\n\nBAZ=qux\n\n"
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), content)
            os.environ.pop("FOO", None)
            os.environ.pop("BAZ", None)
            parsed = load_env_file(path)
        self.assertEqual(parsed, {"FOO": "bar", "BAZ": "qux"})


class ExportPrefixTests(unittest.TestCase):
    def test_export_prefix_stripped(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), "export FOO=bar\n")
            os.environ.pop("FOO", None)
            parsed = load_env_file(path)
        self.assertEqual(parsed, {"FOO": "bar"})


class MissingFileTests(unittest.TestCase):
    def test_missing_file_returns_empty_dict(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            missing = Path(td) / "nope.env"
            self.assertEqual(load_env_file(missing), {})


class MalformedLineTests(unittest.TestCase):
    def test_malformed_line_raises_value_error_with_line_number_when_strict(self) -> None:
        content = "FOO=bar\nNO_EQUALS_HERE\nBAZ=qux\n"
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), content)
            with self.assertRaises(ValueError) as ctx:
                load_env_file(path, strict=True)
        self.assertIn("line 2", str(ctx.exception))

    def test_malformed_line_skipped_silently_by_default(self) -> None:
        # Real-world `.env` files often contain section separators or
        # free-form annotations without a leading `#`. Crashing on them
        # at module-import time is a worse default than skipping them.
        content = (
            "FOO=bar\n"
            "---- RunPod GPU Cloud ----\n"
            "NO_EQUALS_HERE\n"
            "BAZ=qux\n"
        )
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), content)
            parsed = load_env_file(path)
        self.assertEqual(parsed, {"FOO": "bar", "BAZ": "qux"})

    def test_empty_key_skipped_silently_by_default(self) -> None:
        content = "FOO=bar\n=orphan_value\nBAZ=qux\n"
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), content)
            parsed = load_env_file(path)
        self.assertEqual(parsed, {"FOO": "bar", "BAZ": "qux"})

    def test_empty_key_raises_when_strict(self) -> None:
        content = "FOO=bar\n=orphan_value\n"
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), content)
            with self.assertRaises(ValueError) as ctx:
                load_env_file(path, strict=True)
        self.assertIn("line 2", str(ctx.exception))
        self.assertIn("empty key", str(ctx.exception))


class OverrideTests(unittest.TestCase):
    def test_override_existing_false_preserves(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), "MY_TEST_VAR=from_file\n")
            with patch.dict(os.environ, {"MY_TEST_VAR": "from_env"}, clear=False):
                parsed = load_env_file(path, override_existing=False)
                self.assertEqual(parsed["MY_TEST_VAR"], "from_file")
                self.assertEqual(os.environ["MY_TEST_VAR"], "from_env")

    def test_override_existing_true_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), "MY_TEST_VAR=from_file\n")
            with patch.dict(os.environ, {"MY_TEST_VAR": "from_env"}, clear=False):
                load_env_file(path, override_existing=True)
                self.assertEqual(os.environ["MY_TEST_VAR"], "from_file")


class ExpandVarsTests(unittest.TestCase):
    def test_expand_vars_substitutes_from_os_environ(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), "GREETING=Hello, ${WORLD}!\n")
            with patch.dict(os.environ, {"WORLD": "Earth"}, clear=False):
                os.environ.pop("GREETING", None)
                parsed = load_env_file(path, expand_vars=True)
        self.assertEqual(parsed["GREETING"], "Hello, Earth!")

    def test_expand_vars_disabled_keeps_literal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), "GREETING=Hello, ${WORLD}!\n")
            with patch.dict(os.environ, {"WORLD": "Earth"}, clear=False):
                os.environ.pop("GREETING", None)
                parsed = load_env_file(path, expand_vars=False)
        self.assertEqual(parsed["GREETING"], "Hello, ${WORLD}!")

    def test_expand_vars_intra_file_reference(self) -> None:
        # A later line can reference an earlier key parsed from the same file.
        content = "WHO=World\nHI=Hello, ${WHO}!\n"
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), content)
            os.environ.pop("WHO", None)
            os.environ.pop("HI", None)
            parsed = load_env_file(path, expand_vars=True)
        self.assertEqual(parsed["HI"], "Hello, World!")

    def test_expand_vars_unknown_substitutes_empty(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td), "K=prefix-${MISSING_VAR_XYZ}-suffix\n")
            os.environ.pop("MISSING_VAR_XYZ", None)
            os.environ.pop("K", None)
            parsed = load_env_file(path, expand_vars=True)
        self.assertEqual(parsed["K"], "prefix--suffix")


if __name__ == "__main__":
    unittest.main()
