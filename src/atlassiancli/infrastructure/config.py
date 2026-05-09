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
        """Load configuration from environment variables"""
        return cls(
            base_url=os.getenv(
                "Atlassian_ORGANIZATION_URL",
                os.getenv("ATLASSIAN_URL", "https://inovagio.atlassian.net"),
            ),
            api_token=os.getenv(
                "atlassian_API_key", os.getenv("ATLASSIAN_API_TOKEN", "")
            ),
            user_email=os.getenv(
                "ATLASSIAN_USER_EMAIL",
                os.getenv("ATLASSIAN_EMAIL", "brian@inovagio.com"),
            ),
            project_key=os.getenv("JIRA_PROJECT_KEY", "INOV"),
            board_id=int(os.getenv("JIRA_BOARD_ID", "35")),
            story_points_field=os.getenv(
                "JIRA_STORY_POINTS_FIELD", "customfield_10036"
            ),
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
