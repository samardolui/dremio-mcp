"""
Dependency Graph Analyzer - Builds execution plan from decomposed queries.

This module analyzes dependencies between query steps and creates an
optimized execution plan that maximizes parallelism.
"""

from dataclasses import dataclass, field
from typing import Any, Optional
from collections import defaultdict

import structlog

from .decomposer import DecomposedQuery, QueryStep

logger = structlog.get_logger(__name__)


@dataclass
class ExecutionStage:
    """A stage in the execution plan (steps that can run in parallel)."""

    stage_number: int
    steps: list[QueryStep]
    estimated_cost: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ExecutionPlan:
    """Optimized execution plan with stages."""

    stages: list[ExecutionStage]
    total_steps: int
    total_stages: int
    max_parallelism: int
    critical_path_length: int
    metadata: dict[str, Any] = field(default_factory=dict)


class DependencyGraph:
    """
    Analyzes dependencies and builds optimized execution plan.

    Creates a directed acyclic graph (DAG) of query steps and groups
    independent steps into parallel execution stages.
    """

    def __init__(self):
        """Initialize the Dependency Graph."""
        pass

    def build_execution_plan(self, decomposed: DecomposedQuery) -> ExecutionPlan:
        """
        Build execution plan from decomposed query.

        Args:
            decomposed: DecomposedQuery with steps and dependencies

        Returns:
            ExecutionPlan with stages for parallel execution
        """
        logger.info("building_execution_plan", steps=len(decomposed.steps))

        # Build dependency map
        step_map = {step.step_id: step for step in decomposed.steps}
        dependency_map = self._build_dependency_map(decomposed.steps)

        # Perform topological sort to get execution order
        execution_order = self._topological_sort(decomposed.steps, dependency_map)

        # Group into stages (steps with no dependencies between them)
        stages = self._create_stages(execution_order, step_map, dependency_map)

        # Calculate metrics
        max_parallelism = max(len(stage.steps) for stage in stages)
        critical_path_length = len(stages)

        plan = ExecutionPlan(
            stages=stages,
            total_steps=len(decomposed.steps),
            total_stages=len(stages),
            max_parallelism=max_parallelism,
            critical_path_length=critical_path_length,
            metadata={
                "original_query": decomposed.original_query,
                "estimated_parallelism": decomposed.estimated_parallelism,
            },
        )

        logger.info(
            "execution_plan_built",
            stages=len(stages),
            max_parallelism=max_parallelism,
            critical_path=critical_path_length,
        )

        return plan

    def _build_dependency_map(
        self, steps: list[QueryStep]
    ) -> dict[str, set[str]]:
        """
        Build map of step_id → set of steps that depend on it.

        Args:
            steps: List of QueryStep objects

        Returns:
            Dictionary mapping step_id to dependents
        """
        dependency_map = defaultdict(set)

        for step in steps:
            for dep_id in step.depends_on:
                dependency_map[dep_id].add(step.step_id)

        return dict(dependency_map)

    def _topological_sort(
        self, steps: list[QueryStep], dependency_map: dict[str, set[str]]
    ) -> list[str]:
        """
        Perform topological sort to get valid execution order.

        Args:
            steps: List of QueryStep objects
            dependency_map: Dependency relationships

        Returns:
            List of step IDs in valid execution order
        """
        # Calculate in-degree for each step
        in_degree = {step.step_id: len(step.depends_on) for step in steps}

        # Find steps with no dependencies (in-degree = 0)
        queue = [step.step_id for step in steps if in_degree[step.step_id] == 0]

        sorted_order = []

        while queue:
            # Process step with no remaining dependencies
            current = queue.pop(0)
            sorted_order.append(current)

            # Reduce in-degree for dependents
            if current in dependency_map:
                for dependent in dependency_map[current]:
                    in_degree[dependent] -= 1
                    if in_degree[dependent] == 0:
                        queue.append(dependent)

        # Check for cycles
        if len(sorted_order) != len(steps):
            logger.error(
                "circular_dependency_detected",
                sorted=len(sorted_order),
                total=len(steps),
            )
            raise ValueError(
                "Circular dependency detected in query steps"
            )

        return sorted_order

    def _create_stages(
        self,
        execution_order: list[str],
        step_map: dict[str, QueryStep],
        dependency_map: dict[str, set[str]],
    ) -> list[ExecutionStage]:
        """
        Group steps into execution stages.

        Steps in the same stage have no dependencies between them
        and can be executed in parallel.

        Args:
            execution_order: Topologically sorted step IDs
            step_map: Map of step_id to QueryStep
            dependency_map: Dependency relationships

        Returns:
            List of ExecutionStage objects
        """
        stages = []
        completed = set()
        stage_number = 0

        while len(completed) < len(execution_order):
            # Find steps that can execute now (all dependencies completed)
            current_stage_steps = []

            for step_id in execution_order:
                if step_id in completed:
                    continue

                step = step_map[step_id]

                # Check if all dependencies are completed
                if all(dep in completed for dep in step.depends_on):
                    current_stage_steps.append(step)

            if not current_stage_steps:
                # Should not happen with valid topological sort
                logger.error("no_steps_ready", completed=len(completed))
                break

            # Create stage
            stage = ExecutionStage(
                stage_number=stage_number,
                steps=current_stage_steps,
                metadata={
                    "step_ids": [s.step_id for s in current_stage_steps],
                    "step_types": [s.step_type.value for s in current_stage_steps],
                },
            )
            stages.append(stage)

            # Mark steps as completed
            for step in current_stage_steps:
                completed.add(step.step_id)

            stage_number += 1

        return stages

    def visualize_plan(self, plan: ExecutionPlan) -> str:
        """
        Create visual representation of execution plan.

        Args:
            plan: ExecutionPlan

        Returns:
            ASCII art representation
        """
        lines = []
        lines.append("=" * 70)
        lines.append("EXECUTION PLAN - PARALLEL STAGES")
        lines.append("=" * 70)
        lines.append(f"Total Steps: {plan.total_steps}")
        lines.append(f"Total Stages: {plan.total_stages}")
        lines.append(f"Max Parallelism: {plan.max_parallelism}")
        lines.append(f"Critical Path Length: {plan.critical_path_length}")
        lines.append("")

        for stage in plan.stages:
            lines.append(f"Stage {stage.stage_number + 1}:")
            lines.append(f"  Parallel Execution ({len(stage.steps)} steps):")

            for i, step in enumerate(stage.steps, 1):
                deps = (
                    f" [depends on: {', '.join(step.depends_on)}]"
                    if step.depends_on
                    else " [independent]"
                )
                lines.append(f"    {i}. {step.step_id} ({step.step_type.value})")
                lines.append(f"       {step.description}{deps}")
                lines.append(f"       Output: {step.output_name}")

            lines.append("")
            if stage.stage_number < len(plan.stages) - 1:
                lines.append("  ↓")
                lines.append("")

        lines.append("=" * 70)
        lines.append("EXECUTION FLOW:")
        lines.append("")

        # Create simple flow diagram
        for i, stage in enumerate(plan.stages):
            if len(stage.steps) == 1:
                lines.append(f"  [{stage.steps[0].step_id}]")
            else:
                # Show parallel execution
                lines.append("  ┌" + "─" * 40 + "┐")
                for step in stage.steps:
                    lines.append(f"  │ {step.step_id:<38} │")
                lines.append("  └" + "─" * 40 + "┘")

            if i < len(plan.stages) - 1:
                lines.append("       ↓")

        lines.append("")
        lines.append("=" * 70)

        return "\n".join(lines)

    def validate_plan(self, plan: ExecutionPlan) -> tuple[bool, list[str]]:
        """
        Validate execution plan for correctness.

        Args:
            plan: ExecutionPlan

        Returns:
            Tuple of (is_valid, list of errors)
        """
        errors = []

        # Check 1: All steps appear exactly once
        all_steps = []
        for stage in plan.stages:
            all_steps.extend(stage.steps)

        step_ids = [s.step_id for s in all_steps]
        if len(step_ids) != len(set(step_ids)):
            errors.append("Duplicate steps found in plan")

        # Check 2: Dependencies are satisfied
        completed = set()
        for stage in plan.stages:
            for step in stage.steps:
                # All dependencies should be completed in previous stages
                for dep in step.depends_on:
                    if dep not in completed:
                        errors.append(
                            f"Step {step.step_id} depends on {dep}, "
                            f"but {dep} not completed yet"
                        )

            # Mark steps as completed
            for step in stage.steps:
                completed.add(step.step_id)

        is_valid = len(errors) == 0

        if is_valid:
            logger.info("execution_plan_valid")
        else:
            logger.error("execution_plan_invalid", errors=errors)

        return is_valid, errors
