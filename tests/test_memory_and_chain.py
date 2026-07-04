"""Test Suite for SkillNexus Memory Bridge and Orchestration Chain."""

import tempfile
from pathlib import Path

import pytest


class TestSQLiteBackend:
    def test_add_and_get(self):
        from skillnexus.memory.bridge import SQLiteBackend, MemoryRecord
        backend = SQLiteBackend(":memory:")
        record = MemoryRecord(
            content="The sky is blue",
            namespace="test",
            tags=["weather"],
        )
        record_id = backend.add(record)
        assert record_id

    def test_search_finds_relevant(self):
        from skillnexus.memory.bridge import SQLiteBackend, MemoryRecord
        backend = SQLiteBackend(":memory:")
        backend.add(MemoryRecord(content="Python is a programming language", namespace="test"))
        backend.add(MemoryRecord(content="Python is also a snake", namespace="test"))
        results = backend.search("programming", namespace="test", limit=5)
        assert len(results) > 0
        assert "programming" in results[0].record.content

    def test_count_namespace(self):
        from skillnexus.memory.bridge import SQLiteBackend, MemoryRecord
        backend = SQLiteBackend(":memory:")
        backend.add(MemoryRecord(content="A", namespace="ns1"))
        backend.add(MemoryRecord(content="B", namespace="ns1"))
        backend.add(MemoryRecord(content="C", namespace="ns2"))
        assert backend.count("ns1") == 2
        assert backend.count("ns2") == 1

    def test_clear_namespace(self):
        from skillnexus.memory.bridge import SQLiteBackend, MemoryRecord
        backend = SQLiteBackend(":memory:")
        backend.add(MemoryRecord(content="A", namespace="test"))
        assert backend.count("test") == 1
        backend.clear_namespace("test")
        assert backend.count("test") == 0

    def test_delete_record(self):
        from skillnexus.memory.bridge import SQLiteBackend, MemoryRecord
        backend = SQLiteBackend(":memory:")
        record_id = backend.add(MemoryRecord(content="delete me", namespace="test"))
        assert backend.delete(record_id) is True
        assert backend.get(record_id) is None


class TestMemoryBridge:
    def test_add_and_search(self):
        from skillnexus.memory.bridge import MemoryBridge
        bridge = MemoryBridge(backend="sqlite", db_path=":memory:")
        bridge.add_memory("AI agents are autonomous systems", namespace="test", tags=["ai"])
        bridge.add_memory("Machine learning is a subset of AI", namespace="test", tags=["ml"])
        results = bridge.search_memories("autonomous systems", namespace="test")
        assert len(results) > 0
        assert "AI agents" in results[0]["content"]

    def test_get_context(self):
        from skillnexus.memory.bridge import MemoryBridge
        bridge = MemoryBridge(backend="sqlite", db_path=":memory:")
        bridge.add_memory("Python 3.12 introduces new features", namespace="test")
        bridge.add_memory("Python is widely used in data science", namespace="test")
        context = bridge.get_context("Python", namespace="test")
        assert "Python" in context

    def test_stats(self):
        from skillnexus.memory.bridge import MemoryBridge
        bridge = MemoryBridge(backend="sqlite", db_path=":memory:")
        bridge.add_memory("test content", namespace="stats_test")
        stats = bridge.stats("stats_test")
        assert stats["count"] == 1
        assert stats["backend"] == "sqlite"


class TestSkillChain:
    def test_chain_sequential(self):
        from skillnexus.orchestration.chain import SkillChain, ExecutionMode
        from skillnexus.core.spec import SkillSpec
        chain = SkillChain("test-chain")
        chain.set_mode(ExecutionMode.SEQUENTIAL)
        # Skills without spec are not executed but added to graph
        chain.add("step1")
        chain.add("step2", depends_on=["step1"])
        chain.add("step3", depends_on=["step2"])
        assert len(chain.nodes) == 3

    def test_chain_cycle_detection(self):
        from skillnexus.orchestration.chain import SkillChain
        chain = SkillChain("cycle-test")
        chain.add("a", depends_on=["b"])
        chain.add("b", depends_on=["a"])
        result = chain.execute()
        assert result.status.value == "failed"
        assert any("Cycle" in e for e in result.errors)

    def test_chain_missing_dependency(self):
        from skillnexus.orchestration.chain import SkillChain
        chain = SkillChain("missing-dep")
        chain.add("step1", depends_on=["nonexistent"])
        result = chain.execute()
        assert result.status.value == "failed"
        assert any("non-existent" in e or "missing" in e for e in result.errors)

    def test_chain_topological_order(self):
        from skillnexus.orchestration.chain import SkillChain
        chain = SkillChain("topo-test")
        chain.add("c", depends_on=["b", "d"])
        chain.add("b", depends_on=["a"])
        chain.add("a")
        chain.add("d", depends_on=["a"])
        order = chain._topological_sort()
        # A must come before B and D; B and D must come before C
        assert order.index("a") < order.index("b")
        assert order.index("a") < order.index("d")
        assert order.index("b") < order.index("c")
        assert order.index("d") < order.index("c")

    def test_chain_visualize(self):
        from skillnexus.orchestration.chain import SkillChain
        chain = SkillChain("viz")
        chain.add("alpha")
        chain.add("beta", depends_on=["alpha"])
        viz = chain.visualize()
        assert "viz" in viz
        assert "alpha" in viz
        assert "beta" in viz
