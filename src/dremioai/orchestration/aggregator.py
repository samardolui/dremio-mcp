"""
Result Aggregator - Merges results from multiple queries.

This module combines results from multiple query steps into a final
cohesive result, handling different aggregation strategies.
"""

from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum

import structlog

from .executor import ExecutionResult, StepResult

logger = structlog.get_logger(__name__)


class AggregationStrategy(str, Enum):
    """Strategy for aggregating results."""

    LAST_STEP = "last_step"  # Use result from final step
    MERGE = "merge"  # Merge all results
    JOIN = "join"  # Join results on common key
    UNION = "union"  # Union all results
    CUSTOM = "custom"  # Custom aggregation logic


@dataclass
class AggregatedResult:
    """Final aggregated result from all steps."""

    data: Any
    strategy: AggregationStrategy
    steps_aggregated: int
    total_rows: int
    metadata: dict[str, Any] = field(default_factory=dict)


class ResultAggregator:
    """
    Aggregates results from multiple query steps.

    Supports different aggregation strategies:
    - Last step: Use result from final step only
    - Merge: Combine all step results
    - Join: Join results on common keys
    - Union: Union all results
    """

    def __init__(self, default_strategy: AggregationStrategy = AggregationStrategy.LAST_STEP):
        """
        Initialize the Result Aggregator.

        Args:
            default_strategy: Default aggregation strategy
        """
        self.default_strategy = default_strategy

    async def aggregate(
        self,
        execution_result: ExecutionResult,
        strategy: Optional[AggregationStrategy] = None,
    ) -> AggregatedResult:
        """
        Aggregate results from execution.

        Args:
            execution_result: ExecutionResult from ParallelExecutor
            strategy: Optional aggregation strategy (uses default if not specified)

        Returns:
            AggregatedResult with final data
        """
        strategy = strategy or self.default_strategy

        logger.info(
            "aggregating_results",
            steps=execution_result.steps_executed,
            strategy=strategy.value,
        )

        if strategy == AggregationStrategy.LAST_STEP:
            result = await self._aggregate_last_step(execution_result)
        elif strategy == AggregationStrategy.MERGE:
            result = await self._aggregate_merge(execution_result)
        elif strategy == AggregationStrategy.JOIN:
            result = await self._aggregate_join(execution_result)
        elif strategy == AggregationStrategy.UNION:
            result = await self._aggregate_union(execution_result)
        else:
            raise ValueError(f"Unsupported aggregation strategy: {strategy}")

        logger.info(
            "aggregation_complete",
            rows=result.total_rows,
            steps=result.steps_aggregated,
        )

        return result

    async def _aggregate_last_step(
        self, execution_result: ExecutionResult
    ) -> AggregatedResult:
        """
        Use result from the final step only.

        Args:
            execution_result: ExecutionResult

        Returns:
            AggregatedResult with final step's data
        """
        # Already have final_data from execution
        data = execution_result.final_data

        total_rows = len(data) if isinstance(data, list) else 0

        return AggregatedResult(
            data=data,
            strategy=AggregationStrategy.LAST_STEP,
            steps_aggregated=execution_result.steps_executed,
            total_rows=total_rows,
            metadata={
                "source": "final_step",
                "total_runtime_ms": execution_result.total_runtime_ms,
            },
        )

    async def _aggregate_merge(
        self, execution_result: ExecutionResult
    ) -> AggregatedResult:
        """
        Merge all step results into single dataset.

        Args:
            execution_result: ExecutionResult

        Returns:
            AggregatedResult with merged data
        """
        merged_data = []

        for step_id, step_result in execution_result.step_results.items():
            if step_result.success and step_result.data:
                if isinstance(step_result.data, list):
                    # Add step_id to each row for traceability
                    for row in step_result.data:
                        row_with_source = {"_source_step": step_id, **row}
                        merged_data.append(row_with_source)
                else:
                    # Single value
                    merged_data.append(
                        {"_source_step": step_id, "value": step_result.data}
                    )

        return AggregatedResult(
            data=merged_data,
            strategy=AggregationStrategy.MERGE,
            steps_aggregated=len(execution_result.step_results),
            total_rows=len(merged_data),
            metadata={
                "steps_merged": list(execution_result.step_results.keys()),
            },
        )

    async def _aggregate_join(
        self, execution_result: ExecutionResult
    ) -> AggregatedResult:
        """
        Join all step results on common key.

        Args:
            execution_result: ExecutionResult

        Returns:
            AggregatedResult with joined data
        """
        # Placeholder for join logic
        # In production, implement proper join algorithm

        # For now, use merge strategy
        logger.warning("join_aggregation_using_merge_fallback")
        return await self._aggregate_merge(execution_result)

    async def _aggregate_union(
        self, execution_result: ExecutionResult
    ) -> AggregatedResult:
        """
        Union all step results.

        Args:
            execution_result: ExecutionResult

        Returns:
            AggregatedResult with unioned data
        """
        unioned_data = []

        for step_result in execution_result.step_results.values():
            if step_result.success and step_result.data:
                if isinstance(step_result.data, list):
                    unioned_data.extend(step_result.data)
                else:
                    unioned_data.append(step_result.data)

        return AggregatedResult(
            data=unioned_data,
            strategy=AggregationStrategy.UNION,
            steps_aggregated=len(execution_result.step_results),
            total_rows=len(unioned_data),
            metadata={
                "steps_unioned": list(execution_result.step_results.keys()),
            },
        )

    def format_for_visualization(
        self, aggregated: AggregatedResult
    ) -> dict[str, Any]:
        """
        Format aggregated result for visualization.

        Args:
            aggregated: AggregatedResult

        Returns:
            Dictionary formatted for visualization layer
        """
        return {
            "data": aggregated.data,
            "metadata": {
                "strategy": aggregated.strategy.value,
                "steps": aggregated.steps_aggregated,
                "total_rows": aggregated.total_rows,
                **aggregated.metadata,
            },
        }
