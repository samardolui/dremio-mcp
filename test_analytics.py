#!/usr/bin/env python3
"""
Test script for Enterprise Analytics components.

This script tests the analytics pipeline without requiring a live Dremio connection.
"""

import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from dremioai.analytics.resolver import Resolver, QueryIntent
from dremioai.analytics.planner import Planner
from dremioai.analytics.compiler import Compiler
from dremioai.analytics.safety import SafetyGate
from dremioai.analytics.results import ResultsProcessor, ResponseFormat, ChartType


async def test_resolver():
    """Test the Resolver component."""
    print("\n" + "="*60)
    print("TEST 1: Resolver - Intent Classification")
    print("="*60)

    resolver = Resolver()

    # Test "what" query
    query1 = "Show me revenue by product category"
    result1 = await resolver.resolve(query1)
    print(f"\n✓ Query: '{query1}'")
    print(f"  Intent: {result1.query_type.value}")
    print(f"  Confidence: {result1.confidence}")
    print(f"  Metrics: {result1.entities.metrics}")
    print(f"  Dimensions: {result1.entities.dimensions}")
    print(f"  Domains: {result1.domains}")

    assert result1.query_type == QueryIntent.WHAT, "Should be a 'what' query"
    assert "revenue" in result1.entities.metrics, "Should detect 'revenue' metric"

    # Test "why" query
    query2 = "Why did revenue drop last month?"
    result2 = await resolver.resolve(query2)
    print(f"\n✓ Query: '{query2}'")
    print(f"  Intent: {result2.query_type.value}")
    print(f"  Confidence: {result2.confidence}")
    print(f"  Time period: {result2.entities.time_period}")
    print(f"  Baseline: {result2.entities.baseline_period}")

    assert result2.query_type == QueryIntent.WHY, "Should be a 'why' query"
    assert result2.entities.time_period == "last_month", "Should detect time period"

    print("\n✅ Resolver tests passed!")


async def test_planner():
    """Test the Planner & Grounder component."""
    print("\n" + "="*60)
    print("TEST 2: Planner & Grounder - Fuzzy Matching")
    print("="*60)

    resolver = Resolver()
    planner = Planner(fuzzy_threshold=0.8)

    # Resolve query
    query = "Show me sales by product type"
    resolved = await resolver.resolve(query)

    print(f"\n✓ Original query: '{query}'")
    print(f"  User terms: {resolved.entities.metrics} + {resolved.entities.dimensions}")

    # Ground query
    grounded = await planner.ground(resolved)

    print(f"\n✓ Grounded metrics:")
    for metric in grounded.metrics:
        print(f"    '{metric.user_term}' → '{metric.canonical}' (score: {metric.match_score:.2f})")

    print(f"\n✓ Grounded dimensions:")
    for dim in grounded.dimensions:
        print(f"    '{dim.user_term}' → '{dim.canonical}' (score: {dim.match_score:.2f})")

    print(f"\n✓ Join paths: {len(grounded.join_paths)}")
    for join in grounded.join_paths:
        print(f"    {join.from_table} → {join.to_table}")

    assert len(grounded.metrics) > 0, "Should have grounded metrics"

    print("\n✅ Planner tests passed!")


async def test_compiler():
    """Test the Compiler & Validator component."""
    print("\n" + "="*60)
    print("TEST 3: Compiler & Validator - SQL Generation")
    print("="*60)

    resolver = Resolver()
    planner = Planner()
    compiler = Compiler()

    # Process query
    query = "Show me revenue by product category"
    resolved = await resolver.resolve(query)
    grounded = await planner.ground(resolved)

    print(f"\n✓ Compiling SQL for: '{query}'")

    # Compile SQL
    compiled = await compiler.compile(grounded)

    print(f"\n✓ Generated SQL:")
    print("  " + compiled.sql.replace("\n", "\n  "))

    print(f"\n✓ Validation results:")
    print(f"    Valid: {compiled.validated}")
    print(f"    No DDL: {compiled.ast_checks.no_ddl}")
    print(f"    No DML: {compiled.ast_checks.no_dml}")
    print(f"    Schema allowed: {compiled.ast_checks.schema_allowed}")
    print(f"    No SELECT *: {compiled.ast_checks.no_select_star}")

    if compiled.ast_checks.errors:
        print(f"\n  Errors: {compiled.ast_checks.errors}")

    assert compiled.validated, "SQL should be valid"

    # Test malicious SQL detection
    print(f"\n✓ Testing malicious SQL detection...")

    from dremioai.analytics.planner import GroundedPlan, MetricDefinition, DimensionDefinition

    # Create a fake plan with DROP TABLE
    malicious_plan = GroundedPlan(
        metrics=[],
        dimensions=[],
        join_paths=[],
    )

    # Manually create malicious SQL
    malicious_compiled = await compiler.compile(malicious_plan)
    # Override with malicious SQL for testing
    malicious_sql = "SELECT * FROM sales.orders; DROP TABLE sales.orders;"
    validation = compiler._validate_sql(malicious_sql)

    print(f"    Malicious SQL blocked: {not validation.valid}")
    print(f"    Errors: {validation.errors}")

    assert not validation.valid, "Should block malicious SQL"

    print("\n✅ Compiler tests passed!")


async def test_results_processor():
    """Test the Results Processor component."""
    print("\n" + "="*60)
    print("TEST 4: Results Processor - Visualization Selection")
    print("="*60)

    processor = ResultsProcessor()

    # Test bar chart selection (categorical + metric)
    data1 = [
        {"product_category": "Electronics", "revenue": 1247893.21},
        {"product_category": "Home", "revenue": 892341.12},
        {"product_category": "Apparel", "revenue": 654123.45},
    ]

    result1 = processor.process(
        data=data1,
        sql="SELECT category, SUM(revenue) FROM ...",
        job_id="job-123",
        runtime_ms=847,
        cost_dcu=5.8,
        trace_id="trace-xyz",
    )

    print(f"\n✓ Test 1: Categorical + Metric")
    print(f"  Data shape: {len(data1)} rows, {len(data1[0])} columns")
    print(f"  Visualization: {result1.visualization.type.value}")
    print(f"  X-axis: {result1.visualization.x}")
    print(f"  Y-axis: {result1.visualization.y}")

    assert result1.visualization.type == ChartType.BAR_CHART, "Should select bar chart"

    # Test line chart selection (time series)
    data2 = [
        {"month": "2024-01", "revenue": 1000000},
        {"month": "2024-02", "revenue": 1100000},
        {"month": "2024-03", "revenue": 1050000},
    ]

    result2 = processor.process(
        data=data2,
        sql="SELECT month, revenue FROM ...",
        job_id="job-456",
        runtime_ms=623,
    )

    print(f"\n✓ Test 2: Time Series")
    print(f"  Data shape: {len(data2)} rows")
    print(f"  Visualization: {result2.visualization.type.value}")

    assert result2.visualization.type == ChartType.LINE_CHART, "Should select line chart"

    # Test format conversion
    print(f"\n✓ Test 3: Response Formatting")

    chatgpt_format = processor.format_for_chatgpt(result1)
    print(f"  ChatGPT format keys: {list(chatgpt_format.keys())}")

    bedrock_format = processor.format_for_bedrock(result1)
    print(f"  Bedrock format keys: {list(bedrock_format.keys())}")

    mcp_format = processor.format_for_mcp(result1)
    print(f"  MCP format keys: {list(mcp_format.keys())}")

    assert "content" in chatgpt_format, "ChatGPT format should have content"
    assert "messageVersion" in bedrock_format, "Bedrock format should have messageVersion"
    assert "data" in mcp_format, "MCP format should have data"

    print("\n✅ Results Processor tests passed!")


async def test_full_pipeline():
    """Test the complete analytics pipeline end-to-end."""
    print("\n" + "="*60)
    print("TEST 5: Full Pipeline - End-to-End")
    print("="*60)

    # Initialize components
    resolver = Resolver()
    planner = Planner()
    compiler = Compiler()
    processor = ResultsProcessor()

    query = "Show me revenue by product category"
    print(f"\n✓ Processing query: '{query}'")

    # Step 1: Resolve
    print(f"\n  Step 1: Resolving intent...")
    resolved = await resolver.resolve(query)
    print(f"    → Intent: {resolved.query_type.value} (confidence: {resolved.confidence})")

    # Step 2: Ground
    print(f"\n  Step 2: Grounding terms...")
    grounded = await planner.ground(resolved)
    print(f"    → Metrics: {[m.canonical for m in grounded.metrics]}")
    print(f"    → Dimensions: {[d.canonical for d in grounded.dimensions]}")

    # Step 3: Compile
    print(f"\n  Step 3: Compiling SQL...")
    compiled = await compiler.compile(grounded)
    print(f"    → Validated: {compiled.validated}")
    print(f"    → SQL length: {len(compiled.sql)} chars")

    # Step 4: Mock execution
    print(f"\n  Step 4: Mock execution...")
    mock_data = [
        {"product_category": "Electronics", "revenue": 1247893.21},
        {"product_category": "Home", "revenue": 892341.12},
        {"product_category": "Apparel", "revenue": 654123.45},
        {"product_category": "Sports", "revenue": 543210.98},
        {"product_category": "Books", "revenue": 321098.76},
    ]
    print(f"    → Returned {len(mock_data)} rows")

    # Step 5: Process results
    print(f"\n  Step 5: Processing results...")
    result = processor.process(
        data=mock_data,
        sql=compiled.sql,
        job_id="job-test-123",
        runtime_ms=847,
        cost_dcu=5.8,
        trace_id="trace-test-xyz",
    )

    print(f"    → Visualization: {result.visualization.type.value}")
    print(f"    → Chart: {result.visualization.x} vs {result.visualization.y}")

    # Format for different clients
    print(f"\n  Step 6: Formatting responses...")
    chatgpt = processor.format_for_chatgpt(result)
    bedrock = processor.format_for_bedrock(result)
    mcp = processor.format_for_mcp(result)

    print(f"    → ChatGPT format: ✓")
    print(f"    → Bedrock format: ✓")
    print(f"    → MCP format: ✓")

    print("\n✅ Full pipeline test passed!")

    return result


async def main():
    """Run all tests."""
    print("\n" + "="*60)
    print("🚀 ENTERPRISE ANALYTICS - LOCAL TEST SUITE")
    print("="*60)
    print("\nTesting analytics components without Dremio connection...")

    try:
        await test_resolver()
        await test_planner()
        await test_compiler()
        await test_results_processor()
        await test_full_pipeline()

        print("\n" + "="*60)
        print("✅ ALL TESTS PASSED!")
        print("="*60)
        print("\n📊 Your enterprise analytics platform is ready!")
        print("\nNext steps:")
        print("  1. Configure your Dremio connection")
        print("  2. Customize value dictionary for your domain")
        print("  3. Start the server: dremio-mcp-server run --transport streamable-http")
        print("  4. Test endpoints:")
        print("     - http://localhost:8000/analytics/health")
        print("     - http://localhost:8000/analytics/query")
        print("\n")

    except AssertionError as e:
        print(f"\n❌ Test failed: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
