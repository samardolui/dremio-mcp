"""
Query Decomposer - Breaks complex queries into executable steps.

This module analyzes complex natural language queries and decomposes them
into a series of simpler queries that can be executed in sequence or parallel.
"""

from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum

import structlog

logger = structlog.get_logger(__name__)


class StepType(str, Enum):
    """Types of query steps."""

    FILTER = "filter"  # Get subset of data
    AGGREGATE = "aggregate"  # Aggregate/group data
    JOIN = "join"  # Join datasets
    TRANSFORM = "transform"  # Transform/calculate
    RANK = "rank"  # Ranking/sorting
    PIVOT = "pivot"  # Pivot/unpivot


@dataclass
class QueryStep:
    """A single step in a decomposed query."""

    step_id: str
    step_type: StepType
    description: str
    query: str  # Natural language or SQL
    depends_on: list[str] = field(default_factory=list)  # IDs of prerequisite steps
    output_name: str = ""  # Name for intermediate result
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class DecomposedQuery:
    """A query decomposed into multiple steps."""

    original_query: str
    steps: list[QueryStep]
    final_step_id: str
    estimated_parallelism: int = 1  # Max parallel execution depth
    metadata: dict[str, Any] = field(default_factory=dict)


class QueryDecomposer:
    """
    Decomposes complex queries into executable steps.

    Supports:
    - Multi-table queries → Separate filter + join steps
    - Complex aggregations → Filter + aggregate steps
    - Nested conditions → Sequential filter steps
    - Multi-metric queries → Parallel metric calculations
    """

    def __init__(self, use_llm: bool = True, llm_provider: Optional[str] = None):
        """
        Initialize the Query Decomposer.

        Args:
            use_llm: Whether to use LLM for decomposition
            llm_provider: LLM provider (anthropic, openai, bedrock)
        """
        self.use_llm = use_llm
        self.llm_provider = llm_provider

    async def decompose(self, query: str, grounded_plan: Any) -> DecomposedQuery:
        """
        Decompose a query into executable steps.

        Args:
            query: Natural language query
            grounded_plan: GroundedPlan from planner

        Returns:
            DecomposedQuery with execution steps
        """
        logger.info("decomposing_query", query=query)

        # For now, use rule-based decomposition
        # In production, use LLM for more sophisticated decomposition
        if self.use_llm:
            return await self._decompose_with_llm(query, grounded_plan)
        else:
            return self._decompose_rule_based(query, grounded_plan)

    def _decompose_rule_based(
        self, query: str, grounded_plan: Any
    ) -> DecomposedQuery:
        """
        Rule-based query decomposition.

        Strategy:
        1. If single domain → Single step
        2. If multi-domain → Filter steps + Join step + Aggregate step
        3. If complex filters → Sequential filter steps
        4. If multiple metrics → Parallel metric steps + Merge step
        """
        steps = []
        step_counter = 0

        # Check if multi-domain (requires joins)
        if len(grounded_plan.domains) > 1:
            logger.info(
                "multi_domain_query",
                domains=grounded_plan.domains,
                joins=len(grounded_plan.join_paths),
            )

            # Step 1: Filter each domain independently (can run in parallel)
            filter_step_ids = []
            for i, domain in enumerate(grounded_plan.domains):
                step_id = f"step_{step_counter}"
                step_counter += 1

                # Find dimensions/metrics for this domain
                domain_metrics = [
                    m for m in grounded_plan.metrics if domain in m.table
                ]
                domain_dimensions = [
                    d for d in grounded_plan.dimensions if domain in d.table
                ]

                step = QueryStep(
                    step_id=step_id,
                    step_type=StepType.FILTER,
                    description=f"Filter data from {domain} domain",
                    query=f"Get relevant data from {domain}",
                    depends_on=[],  # Independent, can run in parallel
                    output_name=f"{domain}_filtered",
                    metadata={
                        "domain": domain,
                        "metrics": [m.canonical for m in domain_metrics],
                        "dimensions": [d.canonical for d in domain_dimensions],
                    },
                )
                steps.append(step)
                filter_step_ids.append(step_id)

            # Step 2: Join filtered datasets
            join_step_id = f"step_{step_counter}"
            step_counter += 1

            step = QueryStep(
                step_id=join_step_id,
                step_type=StepType.JOIN,
                description="Join filtered datasets",
                query=f"Join {' and '.join(grounded_plan.domains)} data",
                depends_on=filter_step_ids,  # Depends on all filter steps
                output_name="joined_data",
                metadata={
                    "join_paths": [
                        {
                            "from": jp.from_table,
                            "to": jp.to_table,
                            "condition": jp.condition,
                        }
                        for jp in grounded_plan.join_paths
                    ]
                },
            )
            steps.append(step)

            # Step 3: Aggregate joined data
            agg_step_id = f"step_{step_counter}"
            step_counter += 1

            step = QueryStep(
                step_id=agg_step_id,
                step_type=StepType.AGGREGATE,
                description="Aggregate joined data",
                query=f"Aggregate by {[d.canonical for d in grounded_plan.dimensions]}",
                depends_on=[join_step_id],
                output_name="final_result",
                metadata={
                    "metrics": [m.canonical for m in grounded_plan.metrics],
                    "group_by": [d.canonical for d in grounded_plan.dimensions],
                },
            )
            steps.append(step)

            final_step_id = agg_step_id
            estimated_parallelism = len(filter_step_ids)  # Filter steps run in parallel

        else:
            # Single domain query - simple case
            logger.info("single_domain_query", domain=grounded_plan.domains[0])

            step_id = f"step_{step_counter}"
            step = QueryStep(
                step_id=step_id,
                step_type=StepType.AGGREGATE,
                description="Execute single-domain query",
                query=query,
                depends_on=[],
                output_name="final_result",
                metadata={
                    "domain": grounded_plan.domains[0],
                    "metrics": [m.canonical for m in grounded_plan.metrics],
                    "dimensions": [d.canonical for d in grounded_plan.dimensions],
                },
            )
            steps.append(step)

            final_step_id = step_id
            estimated_parallelism = 1

        decomposed = DecomposedQuery(
            original_query=query,
            steps=steps,
            final_step_id=final_step_id,
            estimated_parallelism=estimated_parallelism,
            metadata={
                "domains": grounded_plan.domains,
                "total_steps": len(steps),
            },
        )

        logger.info(
            "query_decomposed",
            total_steps=len(steps),
            parallelism=estimated_parallelism,
        )

        return decomposed

    async def _decompose_with_llm(
        self, query: str, grounded_plan: Any
    ) -> DecomposedQuery:
        """
        LLM-based query decomposition.

        Uses LLM to analyze the query and create optimal decomposition.

        Args:
            query: Natural language query
            grounded_plan: GroundedPlan

        Returns:
            DecomposedQuery

        Note:
            This is a placeholder for LLM integration.
        """
        # TODO: Implement LLM-based decomposition
        # This would involve:
        # 1. Create prompt with query and grounded plan
        # 2. Ask LLM to decompose into steps
        # 3. Parse LLM response into QueryStep objects
        # 4. Validate dependencies
        # 5. Return DecomposedQuery

        logger.warning("llm_decomposition_not_implemented")
        return self._decompose_rule_based(query, grounded_plan)

    def visualize_plan(self, decomposed: DecomposedQuery) -> str:
        """
        Create a visual representation of the execution plan.

        Args:
            decomposed: DecomposedQuery

        Returns:
            ASCII art representation of the plan
        """
        lines = []
        lines.append("=" * 60)
        lines.append("QUERY EXECUTION PLAN")
        lines.append("=" * 60)
        lines.append(f"Original Query: {decomposed.original_query}")
        lines.append(f"Total Steps: {len(decomposed.steps)}")
        lines.append(f"Max Parallelism: {decomposed.estimated_parallelism}")
        lines.append("")

        # Build dependency tree
        step_map = {step.step_id: step for step in decomposed.steps}

        for i, step in enumerate(decomposed.steps, 1):
            indent = "  " * len(step.depends_on)
            dependencies = (
                f" (depends on: {', '.join(step.depends_on)})"
                if step.depends_on
                else " (independent)"
            )

            lines.append(f"{indent}Step {i}: {step.step_id}")
            lines.append(f"{indent}  Type: {step.step_type.value}")
            lines.append(f"{indent}  Description: {step.description}")
            lines.append(f"{indent}  Dependencies: {dependencies}")
            lines.append(f"{indent}  Output: {step.output_name}")
            lines.append("")

        lines.append("=" * 60)

        return "\n".join(lines)
