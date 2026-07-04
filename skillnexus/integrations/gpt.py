"""
GPT Builder Adapter — execute USF skills in ChatGPT / GPT Builder environment.

Converts USF skills to GPT Builder instructions, supporting both
OpenAI GPTs store and custom GPT formats.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

from skillnexus.core.spec import SkillSpec
from skillnexus.core.runtime import ExecutionResult, ExecutionStatus, ExecutionContext, TargetPlatform

logger = logging.getLogger(__name__)


class GPTAdapter:
    """
    Adapter for executing skills in ChatGPT / GPT Builder.
    
    Generates GPT-compatible instruction blocks and metadata for
    publishing to the GPT Store or using as custom GPTs.
    """
    
    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
    
    def execute(
        self, skill: SkillSpec, prompt: str, context: ExecutionContext
    ) -> ExecutionResult:
        """
        Execute a skill in GPT environment.
        
        Returns a GPT Builder-compatible instruction package.
        """
        started_at = datetime.utcnow().isoformat()
        
        # Generate GPT instructions
        gpt_instructions = self._generate_gpt_instructions(skill)
        
        # Generate GPT metadata
        gpt_config = self._generate_gpt_config(skill)
        
        output = json.dumps({
            "instructions": gpt_instructions,
            "config": gpt_config,
            "capabilities": self._infer_capabilities(skill),
        }, indent=2)
        
        completed_at = datetime.utcnow().isoformat()
        tokens = len(prompt.split()) * 1.3
        
        return ExecutionResult(
            status=ExecutionStatus.SUCCESS,
            output=output,
            tokens_used=int(tokens),
            skill_id=skill.id,
            platform=TargetPlatform.GPT,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=0,
        )
    
    def _generate_gpt_instructions(self, skill: SkillSpec) -> str:
        """Generate GPT Builder instruction block."""
        lines = [
            f"# {skill.title or skill.name}",
            "",
            f"## Description",
            skill.description,
            "",
            "## Instructions",
            "",
        ]
        
        if skill.system_prompt:
            lines.append(skill.system_prompt)
            lines.append("")
        
        lines.append("## Workflow")
        lines.append("")
        lines.append("1. Understand the user's request")
        lines.append("2. Apply expert knowledge based on the prompt template")
        lines.append("3. Provide comprehensive, actionable responses")
        lines.append("")
        
        if skill.prompt_template:
            lines.append("## Prompt Template")
            lines.append("```")
            lines.append(skill.prompt_template)
            lines.append("```")
            lines.append("")
        
        if skill.inputs:
            lines.append("## Conversation Starters")
            for inp in skill.inputs:
                lines.append(f"- Help me with {inp.description}")
            lines.append("")
        
        return "\n".join(lines)
    
    def _generate_gpt_config(self, skill: SkillSpec) -> dict[str, Any]:
        """Generate GPT Builder configuration."""
        return {
            "name": skill.title or skill.name,
            "description": skill.description[:100],
            "version": skill.metadata.get("version", "1.0.0"),
        }
    
    def _infer_capabilities(self, skill: SkillSpec) -> list[str]:
        """Infer GPT capabilities needed for this skill."""
        caps = []
        
        prompt_lower = skill.prompt_template.lower() if skill.prompt_template else ""
        desc_lower = skill.description.lower()
        
        if any(k in prompt_lower or k in desc_lower for k in ["code", "programming", "develop"]):
            caps.append("code_interpreter")
        
        if any(k in prompt_lower or k in desc_lower for k in ["web", "browse", "search"]):
            caps.append("web_browsing")
        
        if any(k in prompt_lower or k in desc_lower for k in ["image", "generate", "dalle"]):
            caps.append("dalle_image_generation")
        
        return caps
