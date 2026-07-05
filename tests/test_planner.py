"""Tests für den Planner."""

from __future__ import annotations

from app.models.schemas import Task, Workflow
from app.orchestration.planner import Planner


def test_topological_sort() -> None:
    wf = Workflow(workflow_id="t", title="T", description="T")
    a = Task(workflow_id="t", title="A", description="A", task_id="a")
    b = Task(workflow_id="t", title="B", description="B", task_id="b", depends_on=["a"])
    c = Task(workflow_id="t", title="C", description="C", task_id="c", depends_on=["a"])
    d = Task(workflow_id="t", title="D", description="D", task_id="d", depends_on=["b", "c"])
    wf.tasks = [a, b, c, d]

    planner = Planner()
    levels = planner.sort_tasks(wf)
    assert len(levels) == 3
    assert levels[0][0].task_id == "a"
    assert {t.task_id for t in levels[1]} == {"b", "c"}
    assert levels[2][0].task_id == "d"


def test_ready_tasks() -> None:
    wf = Workflow(workflow_id="t", title="T", description="T")
    a = Task(workflow_id="t", title="A", description="A", task_id="a")
    b = Task(workflow_id="t", title="B", description="B", task_id="b", depends_on=["a"])
    wf.tasks = [a, b]

    planner = Planner()
    ready = planner.get_ready_tasks(wf)
    assert len(ready) == 1
    assert ready[0].task_id == "a"