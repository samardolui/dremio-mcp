"""
Multi-Hop Query Orchestration Engine.

This package provides intelligent query decomposition, dependency analysis,
parallel execution, and result aggregation for complex analytics queries.
"""

from .decomposer import QueryDecomposer, QueryStep, DecomposedQuery
from .dependency import DependencyGraph, ExecutionPlan
from .executor import ParallelExecutor, ExecutionResult
from .aggregator import ResultAggregator, AggregatedResult

__all__ = [
    "QueryDecomposer",
    "QueryStep",
    "DecomposedQuery",
    "DependencyGraph",
    "ExecutionPlan",
    "ParallelExecutor",
    "ExecutionResult",
    "ResultAggregator",
    "AggregatedResult",
]
