"""Unit tests for ``application/agent_instructions_analyzer.py``."""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from atlassiancli.application.agent_instructions_analyzer import (
    DEFAULT_TOKEN_TARGET,
    KNOWN_FILES,
    analyze_repo,
)


def _write(repo: Path, relpath: str, body: str) -> None:
    target = repo / relpath
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")


class EmptyRepoTests(unittest.TestCase):
    def test_no_files_present_yields_no_warnings(self) -> None:
        with TemporaryDirectory() as td:
            result = analyze_repo(Path(td))
            self.assertEqual(result.loaded_count, 0)
            self.assertEqual(result.total_token_estimate, 0)
            self.assertEqual(result.overall_warnings, [])
            for fm in result.files:
                self.assertFalse(fm.exists)
                self.assertEqual(fm.warnings, [])


class SingleFileTokenTests(unittest.TestCase):
    def test_small_file_under_target_has_no_warnings(self) -> None:
        with TemporaryDirectory() as td:
            _write(Path(td), "AGENTS.md", "# tiny\nJust a hundred words.\n" + ("word " * 100))
            result = analyze_repo(Path(td))
            agents = next(f for f in result.files if f.relpath == "AGENTS.md")
            self.assertTrue(agents.exists)
            self.assertLess(agents.token_estimate, DEFAULT_TOKEN_TARGET)
            self.assertEqual(agents.warnings, [])

    def test_large_file_warns_above_target(self) -> None:
        with TemporaryDirectory() as td:
            # 3000 words → ~3900 tokens, well above the 2000 target.
            body = "# big\n" + ("word " * 3000)
            _write(Path(td), "CLAUDE.md", body)
            result = analyze_repo(Path(td))
            claude = next(f for f in result.files if f.relpath == "CLAUDE.md")
            self.assertGreaterEqual(claude.token_estimate, DEFAULT_TOKEN_TARGET)
            self.assertTrue(any("token_estimate" in w for w in claude.warnings))

    def test_word_count_excludes_fenced_code(self) -> None:
        # Words inside ``` fences should not contribute to word_count
        # (they're better measured as embedded_code_lines).
        with TemporaryDirectory() as td:
            body = (
                "Five real prose words here.\n"
                "```python\n" + ("ignored " * 50) + "\n```\n"
                "Three more prose words.\n"
            )
            _write(Path(td), "GEMINI.md", body)
            result = analyze_repo(Path(td))
            gemini = next(f for f in result.files if f.relpath == "GEMINI.md")
            # 5 + 4 = 9 prose words ("Three", "more", "prose", "words.");
            # the 50 inside the fence are skipped.
            self.assertEqual(gemini.word_count, 9)


class CodeBlockAndContentTests(unittest.TestCase):
    def test_fenced_blocks_counted_correctly(self) -> None:
        with TemporaryDirectory() as td:
            body = "intro\n```bash\necho one\n```\nmiddle\n```python\n# two\nx = 1\n```\noutro\n"
            _write(Path(td), "AGENTS.md", body)
            result = analyze_repo(Path(td))
            agents = next(f for f in result.files if f.relpath == "AGENTS.md")
            self.assertEqual(agents.code_blocks, 2)
            self.assertEqual(agents.embedded_code_lines, 3)  # echo one + # two + x = 1

    def test_high_embed_ratio_warns(self) -> None:
        # >30% of lines inside fences should fire the embed warning.
        with TemporaryDirectory() as td:
            body = (
                "intro\n```\n" + "\n".join("code" for _ in range(50)) + "\n```\nonly outro line\n"
            )
            _write(Path(td), "AGENTS.md", body)
            result = analyze_repo(Path(td))
            agents = next(f for f in result.files if f.relpath == "AGENTS.md")
            self.assertTrue(any("embedded code" in w for w in agents.warnings))

    def test_todos_detected(self) -> None:
        with TemporaryDirectory() as td:
            body = (
                "header\n"
                "TODO: revisit this\n"
                "real prose\n"
                "// FIXME wrong\n"
                "more prose\n"
                "<!-- XXX hack here -->\n"
            )
            _write(Path(td), "AGENTS.md", body)
            result = analyze_repo(Path(td))
            agents = next(f for f in result.files if f.relpath == "AGENTS.md")
            # TODO + FIXME + XXX (in HTML comment also counts because the
            # regex matches against the line, not the AST).
            self.assertGreaterEqual(len(agents.todos), 3)
            self.assertTrue(any("TODO/FIXME" in w for w in agents.warnings))

    def test_html_comments_collected(self) -> None:
        with TemporaryDirectory() as td:
            body = "intro\n<!-- old draft -->\nmiddle\n<!-- another\nmulti-line --> outro\n"
            _write(Path(td), "AGENTS.md", body)
            result = analyze_repo(Path(td))
            agents = next(f for f in result.files if f.relpath == "AGENTS.md")
            self.assertEqual(len(agents.html_comments), 2)
            self.assertTrue(any("HTML comments" in w for w in agents.warnings))

    def test_markdown_links_counted(self) -> None:
        with TemporaryDirectory() as td:
            body = "see [docs](README.md) and [other](FOO.md) and not-a-link\n"
            _write(Path(td), "AGENTS.md", body)
            result = analyze_repo(Path(td))
            agents = next(f for f in result.files if f.relpath == "AGENTS.md")
            self.assertEqual(agents.markdown_links, 2)


class CumulativeBudgetTests(unittest.TestCase):
    def test_overall_warning_when_two_files_each_below_target_but_combined_above_2x(
        self,
    ) -> None:
        # Each file at 2200 tokens → cumulative 4400 tokens, which is
        # >2x the per-file target of 2000.
        with TemporaryDirectory() as td:
            for relpath in ("AGENTS.md", "CLAUDE.md"):
                _write(Path(td), relpath, "header\n" + ("word " * 1700))
            result = analyze_repo(Path(td))
            self.assertEqual(result.loaded_count, 2)
            self.assertGreaterEqual(result.total_token_estimate, DEFAULT_TOKEN_TARGET * 2)
            self.assertTrue(result.overall_warnings)


class KnownFilesContractTests(unittest.TestCase):
    def test_all_four_files_in_known_list(self) -> None:
        # If this list is changed, the analyser surface changes — tighten
        # the test to match deliberately.
        relpaths = [r for r, _ in KNOWN_FILES]
        self.assertEqual(
            relpaths,
            [
                "AGENTS.md",
                "CLAUDE.md",
                "GEMINI.md",
                ".github/copilot-instructions.md",
            ],
        )


if __name__ == "__main__":
    unittest.main()
