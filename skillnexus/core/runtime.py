"""
Skill Runtime — cross-platform execution engine for USF skills.

The runtime loads a SkillSpec and dispatches execution to the appropriate
platform adapter (Claude, Cursor, GPT, MCP), handling input validation,
prompt rendering, context management, and result collection.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from skillnexus.core.spec import SkillSpec

logger = logging.getLogger(__name__)


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class TargetPlatform(str, Enum):
    CLAUDE = "claude"
    CURSOR = "cursor"
    GPT = "gpt"
    GEMINI = "gemini"
    MCP = "mcp"
    OLLAMA = "ollama"
    GENERIC = "generic"


@dataclass
class ExecutionContext:
    """Context passed during skill execution."""
    platform: TargetPlatform
    inputs: dict[str, Any] = field(default_factory=dict)
    memory_context: str = ""
    conversation_history: list[dict[str, str]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    trace_id: str = field(default="")


@dataclass
class ExecutionResult:
    """Result of a skill execution."""
    status: ExecutionStatus
    output: str = ""
    error: str = ""
    tokens_used: int = 0
    tokens_saved: int = 0
    duration_ms: float = 0.0
    skill_id: str = ""
    platform: TargetPlatform = TargetPlatform.GENERIC
    started_at: str = ""
    completed_at: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def success(self) -> bool:
        return self.status == ExecutionStatus.SUCCESS


class SkillRuntime:
    """
    Universal skill execution engine.
    
    Routes skill execution to the appropriate platform adapter based on
    the target platform. Supports local execution, remote API calls,
    and MCP-based execution.
    """

    def __init__(self, config: Optional[dict[str, Any]] = None):
        self.config = config or {}
        self._adapters: dict[TargetPlatform, Any] = {}
        self._initialize_adapters()

    def _initialize_adapters(self) -> None:
        """Lazily initialize platform adapters."""
        try:
            from skillnexus.integrations.claude import ClaudeAdapter
            self._adapters[TargetPlatform.CLAUDE] = ClaudeAdapter(self.config)
        except ImportError:
            logger.debug("Claude adapter not available")
        
        try:
            from skillnexus.integrations.mcp import MCPAdapter
            self._adapters[TargetPlatform.MCP] = MCPAdapter(self.config)
        except ImportError:
            logger.debug("MCP adapter not available")

    def validate_inputs(self, skill: SkillSpec, inputs: dict[str, Any]) -> list[str]:
        """Validate inputs against the skill spec. Returns list of errors."""
        errors = []
        for param in skill.inputs:
            value = inputs.get(param.name)
            if param.required and (value is None or value == ""):
                errors.append(f"Required input '{param.name}' is missing")
            if value is not None and param.enum and value not in param.enum:
                errors.append(
                    f"Input '{param.name}' must be one of {param.enum}, got '{value}'"
                )
            if value is not None and param.pattern:
                import re
                if not re.match(param.pattern, str(value)):
                    errors.append(
                        f"Input '{param.name}' does not match pattern '{param.pattern}'"
                    )
        return errors

    def execute(
        self,
        skill: SkillSpec,
        inputs: dict[str, Any],
        platform: TargetPlatform = TargetPlatform.GENERIC,
        context: Optional[dict[str, Any]] = None,
    ) -> ExecutionResult:
        """
        Execute a skill synchronously on the specified platform.
        
        Args:
            skill: The SkillSpec to execute
            inputs: Input parameters for the skill
            platform: Target AI platform
            context: Additional execution context
            
        Returns:
            ExecutionResult with status, output, and metadata
        """
        started_at = datetime.utcnow().isoformat()
        
        # Validate inputs
        errors = self.validate_inputs(skill, inputs)
        if errors:
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                error="; ".join(errors),
                skill_id=skill.id,
                platform=platform,
                started_at=started_at,
                completed_at=datetime.utcnow().isoformat(),
            )
        
        # Render prompt
        try:
            prompt = skill.render_prompt(inputs)
        except KeyError as e:
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                error=f"Missing template variable: {e}",
                skill_id=skill.id,
                platform=platform,
                started_at=started_at,
                completed_at=datetime.utcnow().isoformat(),
            )
        
        # Build execution context
        exec_context = ExecutionContext(
            platform=platform,
            inputs=inputs,
            memory_context=context.get("memory", "") if context else "",
            metadata=context or {},
        )
        
        # Compose full prompt with system prompt
        full_prompt = prompt
        if skill.system_prompt:
            full_prompt = f"{skill.system_prompt}\n\n{prompt}"
        
        # Route to adapter
        adapter = self._adapters.get(platform)
        if adapter:
            return adapter.execute(skill, full_prompt, exec_context)
        
        # Generic execution (returns the rendered prompt for external use)
        completed_at = datetime.utcnow().isoformat()
        duration = (datetime.utcnow() - datetime.fromisoformat(started_at)).total_seconds() * 1000
        
        # Estimate tokens
        tokens_used = len(full_prompt.split()) * 1.3
        
        return ExecutionResult(
            status=ExecutionStatus.SUCCESS,
            output=full_prompt,
            tokens_used=int(tokens_used),
            skill_id=skill.id,
            platform=platform,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=duration,
            metadata={"prompt_rendered": True},
        )

    async def execute_async(
        self,
        skill: SkillSpec,
        inputs: dict[str, Any],
        platform: TargetPlatform = TargetPlatform.GENERIC,
        context: Optional[dict[str, Any]] = None,
    ) -> ExecutionResult:
        """Execute a skill asynchronously."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self.execute, skill, inputs, platform, context
        )

    def execute_batch(
        self,
        skills: list[tuple[SkillSpec, dict[str, Any]]],
        platform: TargetPlatform = TargetPlatform.GENERIC,
    ) -> list[ExecutionResult]:
        """Execute multiple skills sequentially."""
        results = []
        for skill, inputs in skills:
            result = self.execute(skill, inputs, platform)
            results.append(result)
            if not result.success:
                break  # Stop on first failure
        return results

    def get_available_platforms(self) -> list[TargetPlatform]:
        """Return list of platforms with available adapters."""
        platforms = list(self._adapters.keys())
        platforms.append(TargetPlatform.GENERIC)
        return platforms
