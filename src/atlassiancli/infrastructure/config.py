#!/usr/bin/env python3
"""
Configuration Management

Centralized configuration for v3 architecture.
Loaded from environment variables.

Author: Inovagio Engineering Team
"""

import os
from dataclasses import dataclass

from atlassiancli.infrastructure.env_loader import load_env_file

load_env_file(".env")


def _first_env(*names: str, default: str = "") -> str:
    """Return the first non-empty value among the named env vars.

    Falls back to ``default`` if none of the names is set or if every value
    is the empty string.
    """
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return default


@dataclass(frozen=True)
class AtlassianConfig:
    """Immutable configuration"""

    # API Configuration
    base_url: str
    api_token: str
    user_email: str

    # Project Configuration
    project_key: str
    board_id: int

    # Custom Field IDs
    story_points_field: str
    sprint_field: str
    epic_link_field: str

    # Sprint Configuration
    default_sprint_capacity: int
    max_story_points: int

    # Confluence
    confluence_space: str
    confluence_parent_page_id: (
        str  # Parent page ID for auto-generated docs (Engineering Documentation)
    )

    @classmethod
    def from_environment(cls) -> "AtlassianConfig":
        """Load configuration from environment variables.

        The credential / endpoint env vars accept any of several names so
        operators don't have to remember which one we settled on. Priority
        is highest-first; the first non-empty match wins.
        """
        return cls(
            base_url=_first_env(
                "Atlassian_ORGANIZATION_URL",
                "ATLASSIAN_URL",
                default="https://inovagio.atlassian.net",
            ),
            # ATLASSIAN_TOKEN is the shorter form most operators use; the
            # legacy `atlassian_API_key` and `ATLASSIAN_API_TOKEN` names
            # remain valid for backwards compatibility.
            api_token=_first_env(
                "ATLASSIAN_TOKEN",
                "ATLASSIAN_API_TOKEN",
                "atlassian_API_key",
                default="",
            ),
            user_email=_first_env(
                "ATLASSIAN_USER_EMAIL",
                "ATLASSIAN_EMAIL",
                default="brian@inovagio.com",
            ),
            project_key=os.getenv("JIRA_PROJECT_KEY", "INOV"),
            board_id=int(os.getenv("JIRA_BOARD_ID", "35")),
            story_points_field=os.getenv("JIRA_STORY_POINTS_FIELD", "customfield_10036"),
            sprint_field=os.getenv("JIRA_SPRINT_FIELD", "customfield_10020"),
            epic_link_field=os.getenv("JIRA_EPIC_LINK_FIELD", "customfield_10014"),
            default_sprint_capacity=int(os.getenv("DEFAULT_SPRINT_CAPACITY", "55")),
            max_story_points=int(os.getenv("MAX_STORY_POINTS", "8")),
            confluence_space=os.getenv("CONFLUENCE_SPACE", "INOV"),
            confluence_parent_page_id=os.getenv(
                "CONFLUENCE_PARENT_PAGE_ID", "150667282"
            ),  # Engineering Documentation
        )

    def validate(self) -> bool:
        """Validate configuration"""
        if not self.api_token:
            raise ValueError("atlassian_API_key not found in environment")
        if not self.base_url:
            raise ValueError("Atlassian_ORGANIZATION_URL not found")
        return True
