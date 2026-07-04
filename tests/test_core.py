"""
Test Suite for SkillNexus Core.

Covers SkillSpec validation, Runtime execution, Compiler output,
and integration adapters.
"""

import json
import tempfile
from pathlib import Path

import pytest

from skillnexus.core.spec import (
    SkillSpec, SkillCategory, SkillInput, SkillOutput, SkillExample,
)
from skillnexus.core.runtime import SkillRuntime, TargetPlatform
from skillnexus.core.validator import SkillValidator
from skillnexus.core.compiler import SkillCompiler


# ── Fixtures ───────────────────────────────────────────────────────

@pytest.fixture
def valid_skill() -> SkillSpec:
    return SkillSpec(
        name="test-analyzer",
        title="Test Analyzer",
        description="Analyzes test data and provides insights",
        category=SkillCategory.DATA_ANALYSIS,
        tags=["test", "analysis"],
        inputs=[
            SkillInput(name="data", type="string", description="Data to analyze", required=True),
            SkillInput(name="depth", type="string", description="Analysis depth", required=False, default="basic"),
        ],
        outputs=[
            SkillOutput(format="markdown", description="Analysis report"),
        ],
        prompt_template=(
            "Analyze the following data at {depth} level:\n\n"
            "```\n{data}\n```\n\n"
            "Provide:\n"
            "1. Key findings\n"
            "2. Patterns identified\n"
            "3. Recommendations"
        ),
    )


@pytest.fixture
def runtime() -> SkillRuntime:
    return SkillRuntime()


@pytest.fixture
def validator() -> SkillValidator:
    return SkillValidator()


@pytest.fixture
def compiler() -> SkillCompiler:
    return SkillCompiler()


# ── SkillSpec Tests ─────────────────────────────────────────────────

class TestSkillSpec:
    def test_create_minimal_skill(self):
        skill = SkillSpec(
            name="test-skill",
            description="A test skill",
        )
        assert skill.name == "test-skill"
        assert skill.spec_version == "1.0"
        assert skill.category == SkillCategory.CUSTOM

    def test_create_full_skill(self, valid_skill):
        assert valid_skill.name == "test-analyzer"
        assert len(valid_skill.inputs) == 2
        assert valid_skill.inputs[0].required is True
        assert valid_skill.inputs[1].required is False
        assert valid_skill.category == SkillCategory.DATA_ANALYSIS
        assert "test" in valid_skill.tags

    def test_render_prompt_full(self, valid_skill):
        result = valid_skill.render_prompt({
            "data": "sample data",
            "depth": "detailed",
        })
        assert "sample data" in result
        assert "detailed level" in result
        assert "Key findings" in result

    def test_render_prompt_with_default(self, valid_skill):
        result = valid_skill.render_prompt({"data": "sample"})
        assert "basic level" in result
        assert "sample" in result

    def test_render_prompt_missing_required(self, valid_skill):
        with pytest.raises(ValueError, match="Required input.*data"):
            valid_skill.render_prompt({})

    def test_serialize_deserialize(self, valid_skill):
        data = valid_skill.to_dict()
        restored = SkillSpec.from_dict(data)
        assert restored.name == valid_skill.name
        assert restored.description == valid_skill.description
        assert len(restored.inputs) == len(valid_skill.inputs)

    def test_slug_generation(self):
        skill = SkillSpec(
            name="My Complex Skill!",
            description="Test skill",
            prompt_template="Test {input}",
        )
        assert skill.slug == "my-complex-skill"


# ── Validator Tests ────────────────────────────────────────────────

class TestValidator:
    def test_valid_skill_passes(self, validator, valid_skill):
        report = validator.validate(valid_skill)
        assert report.valid is True
        assert report.score >= 80

    def test_duplicate_inputs_detected(self, validator):
        skill = SkillSpec(
            name="dup-skill",
            description="Test",
            inputs=[
                SkillInput(name="x", type="string", description="x"),
                SkillInput(name="x", type="string", description="also x"),
            ],
        )
        report = validator.validate(skill)
        assert report.valid is False
        assert any("Duplicate" in i.message for i in report.issues)

    def test_empty_name_detected(self, validator):
        skill = SkillSpec(name="", description="No name")
        report = validator.validate(skill)
        assert report.valid is False

    def test_name_too_long_detected(self, validator):
        skill = SkillSpec(name="a" * 200, description="Too long")
        report = validator.validate(skill)
        assert any("shorter" in i.message.lower() for i in report.issues)

    def test_missing_prompt_detected(self, validator):
        skill = SkillSpec(
            name="no-prompt",
            description="Missing prompt",
            prompt_template="",
        )
        report = validator.validate(skill)
        assert report.valid is False
        assert any("required" in i.message.lower() and "prompt" in i.message.lower() for i in report.issues)

    def test_warning_for_short_description(self, validator):
        skill = SkillSpec(name="short-desc", description="Hi")
        report = validator.validate(skill)
        assert any(i.severity == "warning" for i in report.issues)

    def test_score_is_percentage(self, validator, valid_skill):
        report = validator.validate(valid_skill)
        assert 0 <= report.score <= 100


# ── Runtime Tests ──────────────────────────────────────────────────

class TestRuntime:
    def test_execute_valid_skill(self, runtime, valid_skill):
        result = runtime.execute(
            valid_skill,
            {"data": "test data", "depth": "quick"},
            TargetPlatform.GENERIC,
        )
        assert result.success is True
        assert "test data" in str(result.output)
        assert result.skill_id == valid_skill.id

    def test_execute_with_no_inputs(self, runtime):
        skill = SkillSpec(
            name="no-input",
            description="No inputs needed",
            prompt_template="Hello, world!",
        )
        result = runtime.execute(skill, {}, TargetPlatform.GENERIC)
        assert result.success is True
        assert "Hello" in str(result.output)

    def test_execute_platform_specific(self, runtime, valid_skill):
        """Different platforms should still succeed."""
        for plat in [TargetPlatform.CLAUDE, TargetPlatform.CURSOR, TargetPlatform.GPT]:
            result = runtime.execute(
                valid_skill,
                {"data": "x", "depth": "quick"},
                plat,
            )
            assert result.success is True, f"Failed for {plat}"

    def test_execute_returns_execution_context(self, runtime, valid_skill):
        result = runtime.execute(
            valid_skill,
            {"data": "test"},
            TargetPlatform.GENERIC,
        )
        assert result.started_at is not None
        assert result.completed_at is not None


# ── Compiler Tests ─────────────────────────────────────────────────

class TestCompiler:
    def test_compile_to_claude(self, compiler, valid_skill):
        output = compiler.compile(valid_skill, "claude")
        assert valid_skill.title in output or valid_skill.id in output
        assert valid_skill.description in output
        assert "## When to Use" in output or "## Instructions" in output

    def test_compile_to_mcp(self, compiler, valid_skill):
        output = compiler.compile(valid_skill, "mcp")
        data = json.loads(output)
        assert "name" in data
        assert "description" in data
        assert "inputSchema" in data

    def test_compile_to_gpt(self, compiler, valid_skill):
        output = compiler.compile(valid_skill, "gpt")
        data = json.loads(output)
        assert "instructions" in data
        assert "name" in data

    def test_compile_all(self, compiler, valid_skill):
        results = compiler.compile_all(valid_skill)
        assert "claude" in results
        assert "mcp" in results
        assert "gpt" in results
        assert "cursor" in results

    def test_compile_unknown_platform(self, compiler, valid_skill):
        with pytest.raises(ValueError):
            compiler.compile(valid_skill, "nonexistent")


# ── Integration Tests ──────────────────────────────────────────────

class TestClaudeAdapter:
    def test_execute_with_skill(self, valid_skill):
        from skillnexus.integrations.claude import ClaudeAdapter
        adapter = ClaudeAdapter({"skills_dir": tempfile.mkdtemp()})
        result = adapter.execute(valid_skill, "test prompt", {})
        assert result.success is True


class TestMCPAdapter:
    def test_execute_with_skill(self, valid_skill):
        from skillnexus.integrations.mcp import MCPAdapter
        from skillnexus.core.runtime import ExecutionContext, TargetPlatform
        adapter = MCPAdapter()
        context = ExecutionContext(platform=TargetPlatform.MCP, inputs={})
        result = adapter.execute(valid_skill, "test prompt", context)
        assert result.success is True
        output = json.loads(result.output)
        assert "jsonrpc" in output

    def test_get_tools_list(self, valid_skill):
        from skillnexus.integrations.mcp import MCPAdapter
        adapter = MCPAdapter()
        response = adapter.get_tools_list([valid_skill])
        assert "tools" in response["result"]
        assert len(response["result"]["tools"]) == 1
        assert response["result"]["tools"][0]["name"] == "test_analyzer"
