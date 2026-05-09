"""Test Infrastructure Layer"""

import pytest

from atlassiancli.domain.value_objects import Theme
from atlassiancli.infrastructure.domain_services import (
    BoundedContextResolverService,
    LabelDeriverService,
    ThemeDetectorService,
)


class TestThemeDetector:
    """Test theme detection service"""

    def test_detect_orchestration_theme(self):
        """Detect orchestration theme"""
        service = ThemeDetectorService()
        # Use keyword that actually triggers orchestration theme
        text = "Build a workflow orchestration engine for coordinating agents"

        themes = service.detect_themes(text)

        # "workflow orchestrat" is in THEME_KEYWORDS for Orchestration
        assert any(t.name == "orchestration" for t in themes)

    def test_detect_security_theme(self):
        """Detect security theme"""
        service = ThemeDetectorService()
        # Use keyword that actually triggers governance theme (which includes security)
        text = "Implement RBAC authentication and authorization with Guard"

        themes = service.detect_themes(text)

        # "rbac" and "guard" are in THEME_KEYWORDS for Governance
        assert any(t.name == "governance" for t in themes)

    def test_detect_multiple_themes(self):
        """Detect multiple themes"""
        service = ThemeDetectorService()
        # Use specific keywords from THEME_KEYWORDS that will match
        text = "Build workflow orchestration with Guard governance and ANI broker"

        themes = service.detect_themes(text)

        # Should detect Orchestration ("workflow orchestrat"), Governance ("guard"), ANI ("ani broker")
        theme_names = {t.name.lower() for t in themes}
        assert "orchestration" in theme_names
        assert "governance" in theme_names
        assert "ani" in theme_names


class TestBoundedContextResolver:
    """Test bounded context resolution"""

    def test_resolve_agent_management_context(self):
        """Resolve to core-agents context"""
        service = BoundedContextResolverService()
        # Themes must match keys in THEME_TO_CONTEXT or use fallback text matching
        themes = []  # No themes map directly to "agent_management"
        text = "agent lifecycle management"

        context = service.resolve_context(themes, text)

        # Fallback keyword matching finds "agent" -> "core-agents"
        assert context.name == "core-agents"
        assert context.layer == 3

    def test_resolve_orchestration_context(self):
        """Resolve to core-orchestration context"""
        service = BoundedContextResolverService()
        # Use Orchestration theme (capital O) which maps to core-orchestration
        themes = [Theme("Orchestration")]
        text = "workflow orchestration engine"

        context = service.resolve_context(themes, text)

        assert context.name == "core-orchestration"
        assert context.layer == 3


class TestLabelDeriver:
    """Test label derivation"""

    def test_derive_labels_from_orchestration(self):
        """Derive labels from orchestration theme"""
        service = LabelDeriverService()
        # Use Orchestration (capital O) which is in THEME_TO_LABELS
        themes = [Theme("Orchestration")]

        labels = service.derive_labels(themes)

        # THEME_TO_LABELS["Orchestration"] = ["workflow", "orchestration", "execution"]
        assert "orchestration" in labels
        assert "workflow" in labels
        assert "execution" in labels

    def test_derive_labels_from_security(self):
        """Derive labels from security/governance theme"""
        service = LabelDeriverService()
        # Use Governance (capital G) which is in THEME_TO_LABELS
        themes = [Theme("Governance")]

        labels = service.derive_labels(themes)

        # THEME_TO_LABELS["Governance"] = ["governance", "security", "compliance"]
        assert "security" in labels or "governance" in labels
        assert "compliance" in labels


class TestArchitectureAnalyzer:
    """Test architecture analyzer"""

    def test_detects_missing_architecture_doc(self):
        """Detect missing architecture documentation"""
        from atlassiancli.infrastructure.architecture_analyzer import ArchitectureAnalyzer

        analyzer = ArchitectureAnalyzer()
        result = analyzer.analyze(
            issue_key="INOV-999",
            title="Build new feature",
            description="This is a story without architecture docs"
        )

        assert result.has_arch_doc is False
        assert result.score <= 70  # Should be penalized
        assert any("architecture documentation" in f.lower() for f in result.findings)
        assert result.grade in ["D", "F"]

    def test_detects_confluence_architecture_link(self):
        """Detect Confluence architecture link"""
        from atlassiancli.infrastructure.architecture_analyzer import ArchitectureAnalyzer

        analyzer = ArchitectureAnalyzer()
        description = """
        ## Architecture
        See: https://inovagio.atlassian.net/wiki/spaces/INOV/pages/146079771

        This feature integrates with Guard for safety enforcement.
        """

        result = analyzer.analyze(
            issue_key="INOV-999",
            title="Build new feature",
            description=description
        )

        assert result.has_arch_doc is True
        assert result.arch_doc_link is not None
        assert "146079771" in result.arch_doc_link
        # With Guard but missing Sentinel and Logging, score is 35
        assert result.score >= 30  # Penalized but has arch doc and Guard

    def test_detects_guard_integration(self):
        """Detect Guard integration"""
        from atlassiancli.infrastructure.architecture_analyzer import ArchitectureAnalyzer

        analyzer = ArchitectureAnalyzer()
        description = """
        Architecture: https://inovagio.atlassian.net/wiki/spaces/INOV/pages/123

        This feature integrates with Guard for safety enforcement and policy validation.
        Uses NexusGuard for runtime safety checks.
        """

        result = analyzer.analyze(
            issue_key="INOV-999",
            title="Build safety feature",
            description=description
        )

        assert any("Guard" in f and "✅" in f for f in result.findings)
        assert "Guard" not in result.missing_integrations

    def test_detects_sentinel_integration(self):
        """Detect Sentinel integration"""
        from atlassiancli.infrastructure.architecture_analyzer import ArchitectureAnalyzer

        analyzer = ArchitectureAnalyzer()
        description = """
        Architecture: https://inovagio.atlassian.net/wiki/spaces/INOV/pages/123

        Sentinel compliance monitoring with audit trail.
        """

        result = analyzer.analyze(
            issue_key="INOV-999",
            title="Add compliance",
            description=description
        )

        assert any("Sentinel" in f and "✅" in f for f in result.findings)
        assert "Sentinel" not in result.missing_integrations

    def test_detects_regex_library(self):
        """Detect Inovagio Regex library usage"""
        from atlassiancli.infrastructure.architecture_analyzer import ArchitectureAnalyzer

        analyzer = ArchitectureAnalyzer()
        description = """
        Architecture: https://inovagio.atlassian.net/wiki/spaces/INOV/pages/123

        Uses Inovagio Regex library (inovagio::core::utils::regex::regex_compiler)
        for pattern matching.
        """

        result = analyzer.analyze(
            issue_key="INOV-999",
            title="Add regex",
            description=description
        )

        assert any("Regex" in f and "✅" in f for f in result.findings)
        assert "Regex" not in result.missing_integrations

    def test_detects_hashmap_library(self):
        """Detect Inovagio HashMap library usage"""
        from atlassiancli.infrastructure.architecture_analyzer import ArchitectureAnalyzer

        analyzer = ArchitectureAnalyzer()
        description = """
        Architecture: https://inovagio.atlassian.net/wiki/spaces/INOV/pages/123

        Uses Inovagio HashMap (inovagio::core::utils::containers::hash_engine)
        for efficient lookups.
        """

        result = analyzer.analyze(
            issue_key="INOV-999",
            title="Add caching",
            description=description
        )

        assert any("HashMap" in f and "✅" in f for f in result.findings)
        assert "HashMap" not in result.missing_integrations

    def test_detects_observability_integration(self):
        """Detect Core-Observability integration"""
        from atlassiancli.infrastructure.architecture_analyzer import ArchitectureAnalyzer

        analyzer = ArchitectureAnalyzer()
        description = """
        Architecture: https://inovagio.atlassian.net/wiki/spaces/INOV/pages/123

        Integrates with Core-Observability for structured logs and metrics.
        Uses IAuditLogger for audit trail and histogram for performance tracking.
        """

        result = analyzer.analyze(
            issue_key="INOV-999",
            title="Add observability",
            description=description
        )

        assert any("Logging" in f and "✅" in f for f in result.findings)
        assert any("Monitoring" in f and "✅" in f for f in result.findings)

    def test_detects_ddd_solid_principles(self):
        """Detect DDD and SOLID principles"""
        from atlassiancli.infrastructure.architecture_analyzer import ArchitectureAnalyzer

        analyzer = ArchitectureAnalyzer()
        description = """
        Architecture: https://inovagio.atlassian.net/wiki/spaces/INOV/pages/123

        Follows DDD principles with bounded contexts and aggregates.
        Adheres to SOLID principles for maintainability.
        """

        result = analyzer.analyze(
            issue_key="INOV-999",
            title="Refactor module",
            description=description
        )

        # Should NOT be penalized for missing DDD/SOLID
        assert not any("DDD or SOLID" in f for f in result.findings)

    def test_scoring_comprehensive_story(self):
        """Test scoring for a comprehensive story"""
        from atlassiancli.infrastructure.architecture_analyzer import ArchitectureAnalyzer

        analyzer = ArchitectureAnalyzer()
        description = """
        Architecture: https://inovagio.atlassian.net/wiki/spaces/INOV/pages/123

        This feature integrates with:
        - Guard for safety enforcement
        - Sentinel for compliance monitoring
        - Core-Observability for structured logs and metrics
        - Inovagio Regex for pattern matching
        - Inovagio HashMap for efficient data structures
        - Circuit Breaker for fault tolerance
        - Thread Pool for concurrency

        Follows DDD and SOLID principles.
        """

        result = analyzer.analyze(
            issue_key="INOV-999",
            title="Enterprise feature",
            description=description
        )

        assert result.score >= 90  # Should get A grade
        assert result.grade == "A"
        assert result.has_arch_doc is True
        # Analytics might be missed if not explicitly mentioned
        assert len(result.missing_integrations) <= 1  # At most Analytics

    def test_scoring_minimal_story(self):
        """Test scoring for a minimal story"""
        from atlassiancli.infrastructure.architecture_analyzer import ArchitectureAnalyzer

        analyzer = ArchitectureAnalyzer()
        description = "Do the thing"

        result = analyzer.analyze(
            issue_key="INOV-999",
            title="Quick fix",
            description=description
        )

        assert result.score < 50  # Should get failing grade
        assert result.grade == "F"
        assert result.has_arch_doc is False
        assert len(result.missing_integrations) > 5

    def test_provides_actionable_suggestions(self):
        """Test that suggestions are actionable"""
        from atlassiancli.infrastructure.architecture_analyzer import ArchitectureAnalyzer

        analyzer = ArchitectureAnalyzer()
        description = "Simple story"

        result = analyzer.analyze(
            issue_key="INOV-999",
            title="Add feature",
            description=description
        )

        assert len(result.suggestions) > 0
        # All suggestions should be actionable (start with action verbs)
        action_verbs = ["Create", "Integrate", "Consider", "Add", "Use", "Explicitly"]
        for suggestion in result.suggestions:
            assert any(suggestion.startswith(verb) for verb in action_verbs)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
