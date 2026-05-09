"""Unit tests for ``infrastructure/domain_services.ThemeDetectorService``.

Regression coverage for the substring-match bug where the 3-letter keyword
``ani`` flagged any text containing the substring ``ani`` (``human``,
``manifest``, ``company`` etc.) as touching the ANI theme.
"""

from __future__ import annotations

import unittest

from atlassiancli.infrastructure.domain_services import ThemeDetectorService


class WordBoundaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.svc = ThemeDetectorService()

    def test_ani_does_not_match_substring_in_human(self) -> None:
        themes = self.svc.detect_themes("human-readable progress notes")
        self.assertNotIn("ani", [t.name for t in themes])

    def test_ani_does_not_match_substring_in_manifest(self) -> None:
        themes = self.svc.detect_themes("update the manifest file")
        self.assertNotIn("ani", [t.name for t in themes])

    def test_ani_does_not_match_substring_in_company(self) -> None:
        themes = self.svc.detect_themes("the company's new feature")
        self.assertNotIn("ani", [t.name for t in themes])

    def test_ani_matches_as_a_standalone_word(self) -> None:
        themes = self.svc.detect_themes("ANI broker dispatches messages")
        self.assertIn("ani", [t.name for t in themes])

    def test_ani_matches_with_trailing_dash(self) -> None:
        # Keyword ``ani-`` is intentional in THEME_KEYWORDS.
        themes = self.svc.detect_themes("ani-message")
        self.assertIn("ani", [t.name for t in themes])

    def test_test_keyword_matches_as_word(self) -> None:
        # "test" matches "test" (and "tests"? — depends on word boundary).
        themes = self.svc.detect_themes("Add unit test for parser")
        self.assertIn("testing", [t.name for t in themes])

    def test_test_keyword_does_not_match_inside_protest(self) -> None:
        themes = self.svc.detect_themes("the protest gathered momentum")
        self.assertNotIn("testing", [t.name for t in themes])

    def test_gov_keyword_does_not_match_inside_governor(self) -> None:
        # "gov" is a literal keyword; with word boundaries it should NOT
        # match inside "governor" / "government" / "governance".
        # Note: "governance" IS its own distinct keyword in the same group,
        # so the theme still triggers — but via the right keyword.
        themes = self.svc.detect_themes("the governor signed it")
        self.assertNotIn("governance", [t.name for t in themes])

    def test_governance_keyword_matches_as_word(self) -> None:
        themes = self.svc.detect_themes("Strengthen governance controls")
        self.assertIn("governance", [t.name for t in themes])

    def test_multi_word_keyword_matches_as_phrase(self) -> None:
        themes = self.svc.detect_themes("This calls the agent network interface")
        self.assertIn("ani", [t.name for t in themes])

    def test_keyword_with_special_chars_handled(self) -> None:
        # "a2a gateway" / "ci/cd" contain non-word chars — must still match.
        svc = ThemeDetectorService()
        themes_a2a = svc.detect_themes("Route via a2a gateway")
        self.assertIn("ani", [t.name for t in themes_a2a])
        themes_cicd = svc.detect_themes("update ci/cd pipeline")
        self.assertIn("infrastructure", [t.name for t in themes_cicd])

    def test_case_insensitive(self) -> None:
        themes = self.svc.detect_themes("ANI Broker is offline")
        self.assertIn("ani", [t.name for t in themes])
        themes = self.svc.detect_themes("ani broker is offline")
        self.assertIn("ani", [t.name for t in themes])

    def test_no_themes_for_unrelated_text(self) -> None:
        themes = self.svc.detect_themes("Lorem ipsum dolor sit amet")
        self.assertEqual(themes, [])

    def test_one_theme_emitted_at_most_once(self) -> None:
        # Multiple keywords from the same theme group must not produce
        # duplicates — the implementation breaks out of the inner loop
        # on the first hit.
        themes = self.svc.detect_themes("ANI broker uses agent network interface")
        names = [t.name for t in themes]
        self.assertEqual(names.count("ani"), 1)
