# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""DAG executor for dependency-aware standard action execution."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from typing import Any

from authorization_errors import authorization_error_metadata
from core.context import DecisionContext
from core.exceptions import DagValidationError
from core.result import ActionResult, ActionStatus
from core.types import StandardActionType
from execution.merge import ContextMerger
from registry.action import ActionRegistry


class DagExecutor:
    def __init__(
            self,
            action_registry: ActionRegistry,
            *,
            max_workers: int = 4,
            merger: ContextMerger | None = None
    ) -> None:
        self.action_reg = action_registry
        self.max_workers = max_workers
        self.merger = merger or ContextMerger()

        # Observability hooks: Action execution lifecycle callbacks
        self.on_action_start: Callable[
            [StandardActionType, DecisionContext], None
        ] | None = None
        self.on_action_end: Callable[
            [StandardActionType, ActionResult], None
        ] | None = None
        self.on_action_error: Callable[
            [StandardActionType, ActionResult], None
        ] | None = None

    def execute(
            self,
            dag_spec: dict[str, dict[str, Any]],
            initial_context: DecisionContext | None = None
    ) -> DecisionContext:
        self._validate(dag_spec)
        ctx = initial_context or DecisionContext()
        ctx.metadata["execution_mode"] = "dag"
        deps = {
            node: set(
                spec.get("depends_on", [])
            ) for node, spec in dag_spec.items()
        }
        reverse_deps: dict[str, list[str]] = {}
        for node, dependencies in deps.items():
            for dep in dependencies:
                reverse_deps.setdefault(dep, []).append(node)

        ready_nodes = [
            node for node, dependencies in deps.items() if not dependencies
        ]
        futures: dict[Any, tuple[str, StandardActionType]] = {}
        completed: set[str] = set()
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            while ready_nodes or futures:
                for node in list(ready_nodes):
                    ready_nodes.remove(node)
                    action_type = self._action_type(dag_spec[node])
                    branch_ctx = ctx.clone(deep=True)
                    branch_ctx.metadata.setdefault("dag_node", node)
                    if self.on_action_start:
                        self.on_action_start(action_type, branch_ctx)

                    future = executor.submit(
                        self._run_action, action_type, branch_ctx
                    )
                    futures[future] = (node, action_type)

                done, _ = wait(futures.keys(), return_when=FIRST_COMPLETED)
                for future in done:
                    node, action_type = futures.pop(future)
                    result = future.result()

                    if result.status == ActionStatus.FAILED:
                        error_entry = {
                            "node": node,
                            "action": action_type.value,
                        }
                        error_entry.update(
                            authorization_error_metadata(result.error)
                        )
                        ctx.metadata.setdefault("errors", []).append(
                            error_entry
                        )

                        if self.on_action_error:
                            self.on_action_error(action_type, result)

                        return ctx

                    ctx = self.merger.merge(ctx, result.context, source=node)
                    completed.add(node)
                    if self.on_action_end:
                        self.on_action_end(action_type, result)

                    for child in reverse_deps.get(node, []):
                        deps[child].discard(node)

                        if not deps[child] and child not in completed and child not in ready_nodes:
                            ready_nodes.append(child)
        return ctx

    def _run_action(
            self,
            action_type: StandardActionType,
            ctx: DecisionContext
    ) -> ActionResult:
        return self.action_reg.create(action_type).execute(ctx)

    def _action_type(self, spec: dict[str, Any]) -> StandardActionType:
        if "action" not in spec:
            raise DagValidationError("Each DAG node must define an action")

        action = spec["action"]
        return action if isinstance(
            action, StandardActionType
        ) else StandardActionType(action)

    def _validate(self, dag_spec: dict[str, dict[str, Any]]) -> None:
        nodes = set(dag_spec)
        for node, spec in dag_spec.items():
            missing = set(spec.get("depends_on", [])) - nodes
            if missing:
                raise DagValidationError(
                    f"Node {node} depends on missing nodes: {sorted(missing)}"
                )
            self._action_type(spec)

        deps = {
            node: set(spec.get("depends_on", [])) for node, spec in dag_spec.items()
        }
        ready = deque(
            node for node, dependencies in deps.items() if not dependencies
        )
        visited: list[str] = []
        while ready:
            node = ready.popleft()
            visited.append(node)
            for child, dependencies in deps.items():
                if node in dependencies:
                    dependencies.remove(node)
                    if not dependencies:
                        ready.append(child)

        if len(visited) != len(nodes):
            raise DagValidationError("DAG contains a cycle")
