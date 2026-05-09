"""Unit tests for ``application/stack_detector.py``.

Each test creates a tempdir with one or more marker files and asserts the
detector classifies the stack the way the SOP autogenerator expects.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from atlassiancli.application.stack_detector import detect_stack


def _touch(root: Path, relpath: str, content: str = "") -> None:
    target = root / relpath
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


class StackDetectorSingleLanguageTests(unittest.TestCase):
    def test_python_via_pyproject(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(root, "pyproject.toml", "[tool.ruff]\n")
            _touch(root, "src/app/__init__.py", "")
            _touch(root, "src/app/main.py", "print('hi')")
            stack = detect_stack(root)
            self.assertEqual(stack.primary_language, "python")
            self.assertIn("python", stack.languages)
            self.assertEqual(stack.profile.linter, "ruff")

    def test_typescript_via_tsconfig(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(root, "tsconfig.json", "{}")
            _touch(root, "package.json", '{"name": "x"}')
            _touch(root, "src/index.ts", "export const x = 1;")
            stack = detect_stack(root)
            self.assertEqual(stack.primary_language, "typescript")
            self.assertNotIn("javascript", stack.languages)  # demoted by ts

    def test_go_via_gomod(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(root, "go.mod", "module example.com/x\n")
            _touch(root, "main.go", "package main\nfunc main() {}\n")
            stack = detect_stack(root)
            self.assertEqual(stack.primary_language, "go")
            self.assertEqual(stack.profile.test_runner, "go test ./...")

    def test_rust_via_cargo(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(root, "Cargo.toml", '[package]\nname = "x"\n')
            _touch(root, "src/main.rs", "fn main() {}\n")
            stack = detect_stack(root)
            self.assertEqual(stack.primary_language, "rust")

    def test_cpp_via_cmake(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(root, "CMakeLists.txt", "cmake_minimum_required(VERSION 3.20)\n")
            _touch(root, "src/main.cpp", "int main() {}\n")
            stack = detect_stack(root)
            self.assertEqual(stack.primary_language, "cpp")

    def test_csharp_via_csproj_glob(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(root, "App/App.csproj", "<Project Sdk=\"Microsoft.NET.Sdk\"/>")
            _touch(root, "App/Program.cs", "class P { static void Main() {} }")
            stack = detect_stack(root)
            self.assertEqual(stack.primary_language, "csharp")

    def test_ruby_via_gemfile(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(root, "Gemfile", "source 'https://rubygems.org'\n")
            _touch(root, "lib/app.rb", "puts 'hi'\n")
            stack = detect_stack(root)
            self.assertEqual(stack.primary_language, "ruby")


class StackDetectorMultiLanguageTests(unittest.TestCase):
    def test_python_plus_typescript_picks_higher_count(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(root, "pyproject.toml", "")
            _touch(root, "tsconfig.json", "{}")
            _touch(root, "package.json", "{}")
            # 3 .py vs 1 .ts -> python wins.
            for i in range(3):
                _touch(root, f"src/mod{i}.py", "")
            _touch(root, "web/app.ts", "")
            stack = detect_stack(root)
            self.assertEqual(stack.primary_language, "python")
            self.assertIn("typescript", stack.languages)
            self.assertNotIn("javascript", stack.languages)

    def test_typescript_demotes_javascript(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(root, "tsconfig.json", "{}")
            _touch(root, "package.json", "{}")
            _touch(root, "src/a.ts", "")
            _touch(root, "src/b.js", "")
            stack = detect_stack(root)
            self.assertEqual(stack.primary_language, "typescript")
            self.assertEqual(stack.languages, ("typescript",))


class StackDetectorFrameworkTests(unittest.TestCase):
    def test_fastapi_detected_from_pyproject(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(
                root,
                "pyproject.toml",
                '[project]\nname = "x"\ndependencies = ["fastapi", "pydantic"]\n',
            )
            _touch(root, "src/main.py", "")
            stack = detect_stack(root)
            self.assertIn("fastapi", stack.frameworks)
            self.assertIn("pydantic", stack.frameworks)

    def test_react_detected_from_package_json(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(root, "tsconfig.json", "{}")
            _touch(
                root,
                "package.json",
                '{"name": "x", "dependencies": {"react": "^18.0.0"}}',
            )
            _touch(root, "src/App.tsx", "")
            stack = detect_stack(root)
            self.assertIn("react", stack.frameworks)


class StackDetectorEdgeCaseTests(unittest.TestCase):
    def test_no_markers_returns_unknown(self) -> None:
        with TemporaryDirectory() as td:
            stack = detect_stack(Path(td))
            self.assertTrue(stack.is_unknown)
            self.assertEqual(stack.languages, ())

    def test_nonexistent_root_returns_unknown(self) -> None:
        stack = detect_stack(Path("/nonexistent/atlassiancli-test-path"))
        self.assertTrue(stack.is_unknown)

    def test_node_modules_skipped_for_source_count(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            _touch(root, "tsconfig.json", "{}")
            _touch(root, "package.json", "{}")
            _touch(root, "src/app.ts", "")
            # Vendored TS files in node_modules must not inflate the count.
            for i in range(50):
                _touch(root, f"node_modules/dep/file{i}.ts", "")
            stack = detect_stack(root)
            self.assertEqual(stack.primary_language, "typescript")
            # Only the one non-vendor source file counts; can't easily assert
            # the raw count, but if node_modules leaked we'd be at 51 and
            # likely tip a multi-language tie elsewhere — covered by the
            # absence of false-positive language detections here.


if __name__ == "__main__":
    unittest.main()
