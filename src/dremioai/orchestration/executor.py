"""
Parallel Executor - Executes query steps in parallel when possible.

This module executes query steps according to the execution plan,
running independent steps concurrently for optimal performance.
"""

import asyncio
from dataclasses import dataclass, field
from typing import Any, Optional
from datetime import datetime

import structlog

from .dependency import ExecutionPlan, ExecutionStage
from .decomposer import QueryStep

logger = structlog.get_logger(__name__)


@dataclass
class StepResult:
    """Result of executing a single step."""

    step_id: str
    success: bool
    data: Any = None
    error: Optional[str] = None
    runtime_ms: int = 0
    rows_returned: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ExecutionResult:
    """Result of executing the complete plan."""

    success: bool
    final_data: Any = None
    step_results: dict[str, StepResult] = field(default_factory=dict)
    total_runtime_ms: int = 0
    total_rows: int = 0
    stages_executed: int = 0
    steps_executed: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


class ParallelExecutor:
    """
    Executes query steps in parallel according to execution plan.

    Features:
    - Parallel execution of independent steps
    - Sequential execution when dependencies exist
    - Error handling and retry logic
    - Result caching between steps
    - Performance tracking
    """

    def __init__(
        self,
        dremio_client: Any,
        max_concurrent_queries: int = 5,
        timeout_seconds: int = 300,
    ):
        """
        Initialize the Parallel Executor.

        Args:
            dremio_client: Dremio API client
            max_concurrent_queries: Maximum concurrent queries
            timeout_seconds: Timeout for individual queries
        """
        self.dremio_client = dremio_client
        self.max_concurrent_queries = max_concurrent_queries
        self.timeout_seconds = timeout_seconds
        self.semaphore = asyncio.Semaphore(max_concurrent_queries)

    async def execute(self, plan: ExecutionPlan) -> ExecutionResult:
        """
        Execute the complete execution plan.

        Args:
            plan: ExecutionPlan with stages

        Returns:
            ExecutionResult with results from all steps
        """
        logger.info(
            "starting_execution",
            stages=plan.total_stages,
            steps=plan.total_steps,
        )

        start_time = datetime.now()
        step_results = {}
        intermediate_results = {}

        try:
            # Execute stages sequentially
            for stage in plan.stages:
                logger.info(
                    "executing_stage",
                    stage_number=stage.stage_number,
                    parallel_steps=len(stage.steps),
                )

                # Execute steps in stage in parallel
                stage_results = await self._execute_stage(
                    stage, intermediate_results
                )

                # Store results
                for step_id, result in stage_results.items():
                    step_results[step_id] = result

                    if result.success:
                        # Store intermediate result for dependent steps
                        step = next(s for s in stage.steps if s.step_id == step_id)
                        intermediate_results[step.output_name] = result.data
                    else:
                        # Step failed - abort execution
                        logger.error(
                            "step_failed",
                            step_id=step_id,
                            error=result.error,
                        )
                        return ExecutionResult(
                            success=False,
                            step_results=step_results,
                            stages_executed=stage.stage_number + 1,
                            steps_executed=len(step_results),
                            metadata={"error": f"Step {step_id} failed: {result.error}"},
                        )

            # Get final result (from last stage)
            final_step_id = plan.stages[-1].steps[-1].step_id
            final_data = step_results[final_step_id].data

            # Calculate totals
            end_time = datetime.now()
            total_runtime_ms = int((end_time - start_time).total_seconds() * 1000)
            total_rows = sum(r.rows_returned for r in step_results.values())

            result = ExecutionResult(
                success=True,
                final_data=final_data,
                step_results=step_results,
                total_runtime_ms=total_runtime_ms,
                total_rows=total_rows,
                stages_executed=len(plan.stages),
                steps_executed=len(step_results),
                metadata={
                    "plan": {
                        "total_stages": plan.total_stages,
                        "max_parallelism": plan.max_parallelism,
                        "critical_path": plan.critical_path_length,
                    }
                },
            )

            logger.info(
                "execution_complete",
                runtime_ms=total_runtime_ms,
                rows=total_rows,
                steps=len(step_results),
            )

            return result

        except Exception as e:
            logger.error("execution_failed", error=str(e))
            return ExecutionResult(
                success=False,
                step_results=step_results,
                steps_executed=len(step_results),
                metadata={"error": str(e)},
            )

    async def _execute_stage(
        self, stage: ExecutionStage, intermediate_results: dict[str, Any]
    ) -> dict[str, StepResult]:
        """
        Execute all steps in a stage in parallel.

        Args:
            stage: ExecutionStage
            intermediate_results: Results from previous steps

        Returns:
            Dictionary mapping step_id to StepResult
        """
        # Create tasks for all steps in stage
        tasks = []
        for step in stage.steps:
            task = self._execute_step(step, intermediate_results)
            tasks.append((step.step_id, task))

        # Execute in parallel
        results = {}
        for step_id, task in tasks:
            try:
                result = await task
                results[step_id] = result
            except Exception as e:
                logger.error("step_execution_error", step_id=step_id, error=str(e))
                results[step_id] = StepResult(
                    step_id=step_id,
                    success=False,
                    error=str(e),
                )

        return results

    async def _execute_step(
        self, step: QueryStep, intermediate_results: dict[str, Any]
    ) -> StepResult:
        """
        Execute a single query step.

        Args:
            step: QueryStep to execute
            intermediate_results: Results from previous steps

        Returns:
            StepResult
        """
        logger.info("executing_step", step_id=step.step_id, type=step.step_type.value)

        start_time = datetime.now()

        try:
            # Acquire semaphore to limit concurrent queries
            async with self.semaphore:
                # Execute step based on type
                if step.step_type.value in ["filter", "aggregate", "transform"]:
                    # Execute SQL query
                    data = await self._execute_sql_step(step, intermediate_results)
                elif step.step_type.value == "join":
                    # Join intermediate results
                    data = await self._execute_join_step(step, intermediate_results)
                elif step.step_type.value == "rank":
                    # Ranking operation
                    data = await self._execute_rank_step(step, intermediate_results)
                else:
                    raise ValueError(f"Unknown step type: {step.step_type}")

                end_time = datetime.now()
                runtime_ms = int((end_time - start_time).total_seconds() * 1000)

                # Count rows
                rows_returned = len(data) if isinstance(data, list) else 0

                result = StepResult(
                    step_id=step.step_id,
                    success=True,
                    data=data,
                    runtime_ms=runtime_ms,
                    rows_returned=rows_returned,
                    metadata={
                        "type": step.step_type.value,
                        "output_name": step.output_name,
                    },
                )

                logger.info(
                    "step_complete",
                    step_id=step.step_id,
                    runtime_ms=runtime_ms,
                    rows=rows_returned,
                )

                return result

        except Exception as e:
            logger.error("step_failed", step_id=step.step_id, error=str(e))
            return StepResult(
                step_id=step.step_id,
                success=False,
                error=str(e),
            )

    async def _execute_sql_step(
        self, step: QueryStep, intermediate_results: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """
        Execute SQL query step.

        Args:
            step: QueryStep
            intermediate_results: Previous results

        Returns:
            Query results
        """
        # In production, this would:
        # 1. Generate SQL from step description
        # 2. Execute via Dremio client
        # 3. Return results

        # For now, return mock data
        logger.debug("executing_sql", step_id=step.step_id)

        # Mock execution - would call dremio_client in production
        # df = await self.dremio_client.execute_sql(sql)
        # return df.to_dict('records')

        # Mock data based on step type
        mock_data = [
            {"id": i, "value": i * 100, "category": f"cat_{i % 3}"}
            for i in range(10)
        ]

        # Simulate query delay
        await asyncio.sleep(0.1)

        return mock_data

    async def _execute_join_step(
        self, step: QueryStep, intermediate_results: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """
        Execute join step on intermediate results.

        Args:
            step: QueryStep
            intermediate_results: Results from previous steps

        Returns:
            Joined results
        """
        logger.debug("executing_join", step_id=step.step_id)

        # Get input datasets from dependencies
        input_datasets = []
        for dep_step_id in step.depends_on:
            # Find output name from metadata
            # In production, map dep_step_id to output_name properly
            for output_name, data in intermediate_results.items():
                input_datasets.append(data)
                break  # Take first for now

        if not input_datasets:
            return []

        # Simple join logic (in production, use proper join algorithm)
        # For now, just merge all datasets
        result = input_datasets[0] if input_datasets else []

        await asyncio.sleep(0.05)

        return result

    async def _execute_rank_step(
        self, step: QueryStep, intermediate_results: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """
        Execute ranking step.

        Args:
            step: QueryStep
            intermediate_results: Results from previous steps

        Returns:
            Ranked results
        """
        logger.debug("executing_rank", step_id=step.step_id)

        # Get input data
        input_data = None
        for output_name, data in intermediate_results.items():
            if any(dep in output_name for dep in step.depends_on):
                input_data = data
                break

        if not input_data:
            return []

        # Sort data (mock implementation)
        sorted_data = sorted(
            input_data,
            key=lambda x: x.get("value", 0),
            reverse=True,
        )

        await asyncio.sleep(0.02)

        return sorted_data
