"""Pytest-Fixtures."""

from __future__ import annotations

import pytest

from app.models.enums import AgentRole
from app.models.schemas import Task, Workflow, WorkflowRequest


@pytest.fixture
def sample_request() -> WorkflowRequest:
    return WorkflowRequest(title="Test", description="Ein Test-Workflow", context="Kleines Team", requirements=["Login", "Dashboard"])


@pytest.fixture
def sample_task() -> Task:
    return Task(workflow_id="test-wf", title="Test Task", description="Ein Test", assigned_role=AgentRole.REQUIREMENTS)


@pytest.fixture
def sample_workflow() -> Workflow:
    wf = Workflow(workflow_id="test-wf", title="Test", description="Test")
    wf.tasks = [Task(workflow_id="test-wf", title="A", description="Task A"), Task(workflow_id="test-wf", title="B", description="Task B")]
    return wf