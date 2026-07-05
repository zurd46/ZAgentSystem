"""Planner – topologische Sortierung, parallele Levels, kritischer Pfad."""

from __future__ import annotations

from collections import deque

from loguru import logger

from app.models.schemas import Task, Workflow


class Planner:
    """Bestimmt optimale Task-Reihenfolge mit Kahn-Algorithmus."""

    def sort_tasks(self, workflow: Workflow) -> list[list[Task]]:
        task_map = {t.task_id: t for t in workflow.tasks}
        in_degree: dict[str, int] = {}
        adj: dict[str, list[str]] = {t.task_id: [] for t in workflow.tasks}

        for task in workflow.tasks:
            in_degree.setdefault(task.task_id, 0)
            for dep in task.depends_on:
                # Nur echte Task-Abhängigkeiten zählen. Unaufgelöste Referenzen
                # (z. B. vom LLM erzeugte Titel, die auf keinen Task mappen)
                # würden den Task sonst dauerhaft verwaisen lassen (in_degree nie 0).
                if dep not in task_map:
                    continue
                adj.setdefault(dep, []).append(task.task_id)
                in_degree[task.task_id] = in_degree.get(task.task_id, 0) + 1

        queue: deque[tuple[str, int]] = deque()
        for tid, deg in in_degree.items():
            if deg == 0:
                queue.append((tid, 0))

        levels: list[list[str]] = []
        visited = 0
        while queue:
            tid, level = queue.popleft()
            visited += 1
            while len(levels) <= level:
                levels.append([])
            levels[level].append(tid)
            for n in adj.get(tid, []):
                in_degree[n] -= 1
                if in_degree[n] == 0:
                    queue.append((n, level + 1))

        if visited != len(workflow.tasks):
            logger.warning("Zyklus erkannt!")

        result = []
        for level in levels:
            lt = [task_map[tid] for tid in level if tid in task_map]
            lt.sort(key=lambda t: t.priority, reverse=True)
            result.append(lt)
        return result

    def get_ready_tasks(self, workflow: Workflow) -> list[Task]:
        completed = {t.task_id for t in workflow.tasks if t.state.name == "COMPLETED"}
        return [t for t in workflow.tasks if t.state.name == "PENDING" and all(d in completed for d in t.depends_on)]