"""Unit Tests for Domain Layer"""

import pytest

from atlassiancli.domain.models import DomainError, Epic, Story, Task
from atlassiancli.domain.value_objects import (
    AcceptanceCriterion,
    IssueKey,
    Priority,
    StoryPoints,
    get_bounded_context,
)


class TestValueObjects:
    """Test value objects"""

    def test_issue_key_valid(self):
        """Valid issue keys"""
        key = IssueKey("INOV-123")
        assert key.key == "INOV-123"
        assert key.project == "INOV"
        assert key.number == 123

    def test_issue_key_invalid(self):
        """Invalid issue keys raise ValueError"""
        with pytest.raises(ValueError, match="Invalid issue key"):
            IssueKey("invalid")

    def test_story_points_valid(self):
        """Story points 1-8"""
        sp = StoryPoints(5)
        assert sp.value == 5

    def test_story_points_invalid(self):
        """Story points outside 1-8 raise ValueError"""
        with pytest.raises(ValueError, match="must be 1-8"):
            StoryPoints(10)

        with pytest.raises(ValueError, match="must be 1-8"):
            StoryPoints(0)

    def test_bounded_context_catalog(self):
        """Bounded context catalog lookup"""
        # Test known context
        context = get_bounded_context("core-agents")
        assert context.name == "core-agents"
        assert context.layer == 3

        # Test fallback for unknown context
        context = get_bounded_context("unknown-context")
        assert context.name == "core-models"  # Falls back to core-models
        assert context.layer == 0


class TestEpic:
    """Test Epic aggregate"""

    def test_create_epic(self):
        """Create a valid epic"""
        context = get_bounded_context("agent_management")
        epic = Epic(
            key=None,
            title="Implement Agent Lifecycle",
            description="Build agent lifecycle management",
            objective="Enable agent creation and termination",
            bounded_context=context,
            priority=Priority.HIGH,
        )

        assert epic.title == "Implement Agent Lifecycle"
        assert epic.priority == Priority.HIGH
        # agent_management not in catalog, fallback to core-models
        assert epic.bounded_context.name == "core-models"

    def test_epic_add_kpi(self):
        """Add KPIs to epic"""
        epic = self._create_test_epic()
        epic.add_kpi("Reduce agent startup time by 50%")

        assert len(epic.kpis) == 1
        assert "50%" in epic.kpis[0]

    def test_epic_define_scope(self):
        """Define epic scope"""
        epic = self._create_test_epic()
        epic.define_scope(
            in_scope=["Agent creation", "Agent termination"], out_of_scope=["Agent migration"]
        )

        assert len(epic.in_scope) == 2
        assert len(epic.out_of_scope) == 1

    def test_epic_validation(self):
        """Epic validation"""
        epic = self._create_test_epic()

        # Add KPI to make epic valid (required by domain rules)
        epic.add_kpi("Metric: 90% test coverage")

        # Valid epic
        validation = epic.validate()
        assert validation.is_valid
        assert len(validation.errors) == 0

    def _create_test_epic(self) -> Epic:
        """Helper to create test epic"""
        return Epic(
            key=None,
            title="Test Epic",
            description="Test description",
            objective="Test objective",
            bounded_context=get_bounded_context("agent_management"),
            priority=Priority.MEDIUM,
        )


class TestStory:
    """Test Story aggregate"""

    def test_create_story(self):
        """Create a valid story"""
        story = self._create_test_story()

        assert story.title == "Test Story"
        assert story.issue_type.value == "Story"

    def test_story_set_points(self):
        """Set story points"""
        story = self._create_test_story()
        story.set_story_points(StoryPoints(5))

        assert story.story_points.value == 5

    def test_story_add_acceptance_criteria(self):
        """Add acceptance criteria"""
        story = self._create_test_story()
        story.add_acceptance_criterion(AcceptanceCriterion("GIVEN context WHEN action THEN result"))

        assert len(story.acceptance_criteria) == 1

    def test_story_calculate_ai_readiness(self):
        """Calculate AI readiness score"""
        story = self._create_test_story()

        # Low readiness (missing criteria)
        story.calculate_ai_readiness()
        initial_score = story.ai_readiness_score

        # Add acceptance criteria
        story.add_acceptance_criterion(AcceptanceCriterion("AC 1"))
        story.add_acceptance_criterion(AcceptanceCriterion("AC 2"))
        story.add_acceptance_criterion(AcceptanceCriterion("AC 3"))

        # Recalculate
        story.calculate_ai_readiness()
        improved_score = story.ai_readiness_score

        assert improved_score > initial_score

    def test_story_validation(self):
        """Story validation"""
        story = self._create_test_story()

        # Add acceptance criteria to make story valid (required by domain rules)
        story.add_acceptance_criterion(
            AcceptanceCriterion("GIVEN a user WHEN they login THEN access is granted")
        )

        # Valid story
        validation = story.validate()
        assert validation.is_valid

    def _create_test_story(self) -> Story:
        """Helper to create test story"""
        return Story(
            key=None,
            title="Test Story",
            description="Test description",
            bounded_context=get_bounded_context("agent_management"),
            epic_key=None,
            priority=Priority.MEDIUM,
        )


class TestTask:
    """Test Task aggregate"""

    def test_create_task(self):
        """Create a valid task"""
        task = Task(
            key=None,
            title="Implement validation logic",
            description="Add validation for state transitions",
            parent_story_key=IssueKey("INOV-123"),
            priority=Priority.MEDIUM,
        )

        assert task.title == "Implement validation logic"
        assert task.parent_story_key.key == "INOV-123"

    def test_task_add_implementation_steps(self):
        """Add implementation steps"""
        task = self._create_test_task()
        task.add_implementation_step("Step 1: Define interfaces")
        task.add_implementation_step("Step 2: Implement logic")

        assert len(task.implementation_steps) == 2

    def test_task_set_estimated_hours(self):
        """Set time estimate"""
        task = self._create_test_task()
        task.set_estimated_hours(4.5)

        assert task.estimated_hours == 4.5

    def test_task_cannot_exceed_8_hours(self):
        """Task estimation cannot exceed 8 hours"""
        task = self._create_test_task()

        # Task.set_estimated_hours raises DomainError (not ValueError) for > 8 hours
        with pytest.raises(DomainError, match="should be < 8 hours"):
            task.set_estimated_hours(10)

    def test_task_validation(self):
        """Task validation"""
        task = self._create_test_task()

        # Valid task with parent
        validation = task.validate()
        assert validation.is_valid

        # Test validation detects missing parent (modify internal state)
        # Note: parent_story_key is read-only, so we test indirect validation
        # by checking that validation would fail if parent was None
        task._parent_story_key = None
        validation = task.validate()
        assert not validation.is_valid
        assert any("parent" in err.lower() for err in validation.errors)

    def _create_test_task(self) -> Task:
        """Helper to create test task"""
        return Task(
            key=None,
            title="Test Task",
            description="Test description",
            parent_story_key=IssueKey("INOV-123"),
            priority=Priority.MEDIUM,
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
