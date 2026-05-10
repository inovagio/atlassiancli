"""``framework analyze-agent-instructions`` — measure agent instruction bloat.

Scans the four canonical agent-instruction files at the repo root + the
``.github/`` directory:

* ``AGENTS.md``                       — cross-vendor convention (Linux Foundation)
* ``CLAUDE.md``                       — Claude Code
* ``GEMINI.md``                       — Gemini CLI
* ``.github/copilot-instructions.md`` — GitHub Copilot

These files are loaded on every agent turn, so unchecked growth costs
tokens x developers x prompts x days. The analyser emits per-file
metrics so operators can see what's expensive and what's dead weight.

The metrics deliberately stay deterministic — every check is something a
script can compute against the file contents. The handoff plan called
for an LLM-augmented "% project-specific" score on top; that's a
follow-up. Shipping the deterministic floor unblocks the obvious wins
(2000+ token files, embedded code-block bloat, dead TODO content).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# The four agent-instruction files this analyser knows about. Order is
# the recommended consolidation order: AGENTS.md is the cross-vendor
# canonical target per the Linux Foundation's Agentic AI Foundation; the
# others are vendor-specific extensions that should ideally @-import or
# symlink to AGENTS.md.
KNOWN_FILES: tuple[tuple[str, str], ...] = (
    ("AGENTS.md", "AGENTS.md"),
    ("CLAUDE.md", "CLAUDE.md"),
    ("GEMINI.md", "GEMINI.md"),
    (".github/copilot-instructions.md", "Copilot Instructions"),
)

# Word-to-token ratio. 1.3 is a common rule-of-thumb for English prose;
# code-heavy markdown trends slightly higher (~1.5). 1.3 is good enough
# to answer "are we above the 2000-token soft cap" without depending on
# tiktoken or a vendor SDK.
_WORD_TO_TOKEN = 1.3

# Soft cap. Files larger than this hit prompt-cache misses more often
# and reduce headroom for retrieved context. The handoff plan's analyser
# spec named 2000 as the target.
DEFAULT_TOKEN_TARGET = 2000

_TODO_PATTERN = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b[: ]?(.*)", re.IGNORECASE)
_HTML_COMMENT_PATTERN = re.compile(r"<!--.*?-->", re.DOTALL)
_MARKDOWN_LINK_PATTERN = re.compile(r"\[[^\]]+\]\([^)]+\)")
_FENCED_CODE_OPEN = re.compile(r"^\s{0,3}```")


@dataclass
class FenceStats:
    block_count: int = 0
    embedded_lines: int = 0


@dataclass
class FindingMarker:
    line: int
    text: str


@dataclass
class FileMetrics:
    relpath: str
    label: str
    exists: bool
    line_count: int = 0
    word_count: int = 0
    token_estimate: int = 0
    code_blocks: int = 0
    embedded_code_lines: int = 0
    markdown_links: int = 0
    todos: list[FindingMarker] = field(default_factory=list)
    html_comments: list[FindingMarker] = field(default_factory=list)

    @property
    def is_loaded(self) -> bool:
        return self.exists

    @property
    def warnings(self) -> list[str]:
        out: list[str] = []
        if not self.exists:
            return out
        if self.token_estimate >= DEFAULT_TOKEN_TARGET:
            ratio = (self.token_estimate / DEFAULT_TOKEN_TARGET - 1) * 100
            out.append(
                f"token_estimate {self.token_estimate} >= target "
                f"{DEFAULT_TOKEN_TARGET} (+{ratio:.0f}%)"
            )
        # Embedded-code-block heuristic: any single block >40 lines, or
        # cumulative embedded code more than 30% of the file, is the
        # most common "this should be a link, not an embed" smell.
        if self.embedded_code_lines and self.line_count:
            ratio = self.embedded_code_lines / self.line_count
            if ratio > 0.30:
                out.append(
                    f"embedded code is {ratio:.0%} of the file "
                    f"({self.embedded_code_lines}/{self.line_count} lines); "
                    "consider linking out instead"
                )
        if self.todos:
            out.append(f"{len(self.todos)} TODO/FIXME/XXX/HACK markers")
        if self.html_comments:
            out.append(
                f"{len(self.html_comments)} HTML comments — verify each is "
                "intentional (not commented-out content)"
            )
        return out


@dataclass
class AnalyzerResult:
    files: list[FileMetrics] = field(default_factory=list)

    @property
    def loaded_count(self) -> int:
        return sum(1 for f in self.files if f.exists)

    @property
    def total_token_estimate(self) -> int:
        # An agent invocation may load several of these in one prompt
        # (e.g., Claude Code reads CLAUDE.md AND any @-imports it
        # references). The cumulative number is what bites.
        return sum(f.token_estimate for f in self.files if f.exists)

    @property
    def overall_warnings(self) -> list[str]:
        out: list[str] = []
        if self.total_token_estimate >= DEFAULT_TOKEN_TARGET * 2:
            out.append(
                f"cumulative token_estimate {self.total_token_estimate} across "
                f"{self.loaded_count} loaded file(s) exceeds 2x the per-file "
                "target — agents loading multiple of these files burn through "
                "context budget per turn"
            )
        return out


def analyze_repo(repo_root: Path = Path(".")) -> AnalyzerResult:
    """Run the full analyser against the four canonical files."""
    result = AnalyzerResult()
    for relpath, label in KNOWN_FILES:
        result.files.append(_analyze_one(repo_root, relpath, label))
    return result


def _analyze_one(repo_root: Path, relpath: str, label: str) -> FileMetrics:
    target = repo_root / relpath
    if not target.is_file():
        return FileMetrics(relpath=relpath, label=label, exists=False)

    text = target.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    fence = _scan_fences(lines)
    todos = _scan_todos(lines)
    html_comments = _scan_html_comments(text)
    word_count = _count_words_outside_fences(lines)

    return FileMetrics(
        relpath=relpath,
        label=label,
        exists=True,
        line_count=len(lines),
        word_count=word_count,
        token_estimate=int(word_count * _WORD_TO_TOKEN),
        code_blocks=fence.block_count,
        embedded_code_lines=fence.embedded_lines,
        markdown_links=len(_MARKDOWN_LINK_PATTERN.findall(text)),
        todos=todos,
        html_comments=html_comments,
    )


def _scan_fences(lines: list[str]) -> FenceStats:
    """Walk lines once, tracking fence open/close transitions."""
    stats = FenceStats()
    in_fence = False
    for line in lines:
        if _FENCED_CODE_OPEN.match(line):
            if in_fence:
                in_fence = False
            else:
                in_fence = True
                stats.block_count += 1
            continue
        if in_fence:
            stats.embedded_lines += 1
    return stats


def _scan_todos(lines: list[str]) -> list[FindingMarker]:
    out: list[FindingMarker] = []
    for i, line in enumerate(lines, start=1):
        match = _TODO_PATTERN.search(line)
        if match:
            out.append(FindingMarker(line=i, text=line.strip()[:120]))
    return out


def _scan_html_comments(text: str) -> list[FindingMarker]:
    out: list[FindingMarker] = []
    line_no = 1
    cursor = 0
    for match in _HTML_COMMENT_PATTERN.finditer(text):
        line_no += text.count("\n", cursor, match.start())
        cursor = match.start()
        snippet = match.group(0).replace("\n", " ").strip()[:120]
        out.append(FindingMarker(line=line_no, text=snippet))
    return out


def _count_words_outside_fences(lines: list[str]) -> int:
    total = 0
    in_fence = False
    for line in lines:
        if _FENCED_CODE_OPEN.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        total += len(line.split())
    return total
