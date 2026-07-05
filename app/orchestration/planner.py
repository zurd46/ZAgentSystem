"""Planner – bestimmt optimale Task-Reihenfolge, parallele Levels und kritischen Pfad."""

from __future__ import annotations

from collections import deque

from loguru import logger

from app.models.schemas import Task, Workflow


class Planner:
    """
    Bestimmt die optimale Ausführungsreihenfolge der Tasks.

    Features:
    - Topologische Sortierung (Kahn-Algorithmus)
    - Parallele Levels erkennen
    - Kritischen Pfad identifizieren
    - Bottleneck-Erkennung
    """

    def sort_tasks(self, workflow: Workflow) -> list[list[Task]]:
        """
        Topologische Sortierung: Tasks werden in parallele Levels gruppiert.
        Tasks im gleichen Level können parallel ausgeführt werden.
        """
        task_map = {t.task_id: t for t in workflow.tasks}
        in_degree: dict[str, int] = {}
        adj: dict[str, list[str]] = {t.task_id: [] for t in workflow.tasks}

        for task in workflow.tasks:
            if task.task_id not in in_degree:
                in_degree[task.task_id] = 0
            for dep_id in task.depends_on:
                if dep_id in adj:
                    adj[dep_id].append(task.task_id)
                in_degree[task.task_id] = in_degree.get(task.task_id, 0) + 1

        # Kahn's Algorithmus
        queue: deque[tuple[str, int]] = deque()
        for tid, degree in in_degree.items():
            if degree == 0:
                queue.append((tid, 0))

        levels: list[list[str]] = []
        visited = 0

        while queue:
            tid, level = queue.popleft()
            visited += 1

            while len(levels) <= level:
                levels.append([])
            levels[level].append(tid)

            for neighbor in adj.get(tid, []):
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append((neighbor, level + 1))

        if visited != len(workflow.tasks):
            logger.warning("Zyklus in Task-Abhängigkeiten erkannt!")

        # IDs wieder in Task-Objekte umwandeln
        result = []
        for level in levels:
            level_tasks = [task_map[tid] for tid in level if tid in task_map]
            level_tasks.sort(key=lambda t: t.priority, reverse=True)
            result.append(level_tasks)

        return result

    def get_critical_path(self, workflow: Workflow) -> list[Task]:
        """Kritischen Pfad identifizieren (längste Abhängigkeitskette)."""
        task_map = {t.task_id: t for t in workflow.tasks}
        rev_adj: dict[str, list[str]] = {t.task_id: [] for t in workflow.tasks}
        for task in workflow.tasks:
            for dep_id in task.depends_on:
                if dep_id in rev_adj:
                    rev_adj[dep_id].append(task.task_id)

        memo: dict[str, int] = {}

        def longest_path(node_id: str) -> int:
            if node_id not in memo:
                if not rev_adj[node_id]:
                    memo[node_id] = 1
                else:
                    memo[node_id] = 1 + max(longest_path(n) for n in rev_adj[node_id])
            return memo[node_id]

        max_len = 0
        max_node = workflow.tasks[0].task_id if workflow.tasks else ""
        for task in workflow.tasks:
            lp = longest_path(task.task_id)
            if lp > max_len:
                max_len = lp
                max_node = task.task_id

        path: list[str] = []
        current = max_node
        while current:
            path.append(current)
            next_nodes = rev_adj.get(current, [])
            if not next_nodes:
                break
            current = max(next_nodes, key=lambda n: longest_path(n))

        path.reverse()
        return [task_map[tid] for tid in path if tid in task_map]

    def get_ready_tasks(self, workflow: Workflow) -> list[Task]:
        """Tasks, die bereit zur Ausführung sind (alle Dependencies erfüllt)."""
        completed_ids = {
            t.task_id
            for t in workflow.tasks
            if t.state.name in ("COMPLETED",)
        }
        return [
            t
            for t in workflow.tasks
            if t.state.name == "PENDING"
            and all(dep in completed_ids for dep in t.depends_on)
        ]