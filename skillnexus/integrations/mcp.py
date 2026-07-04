"""
MCP Adapter — universal MCP server for SkillNexus skills.

Exposes all installed USF skills as MCP tools, enabling any MCP-compatible
client (Claude Code, Cursor, etc.) to discover and execute skills.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from skillnexus.core.spec import SkillSpec
from skillnexus.core.runtime import ExecutionResult, ExecutionStatus, ExecutionContext, TargetPlatform
from skillnexus.core.compiler import SkillCompiler

logger = logging.getLogger(__name__)


class MCPAdapter:
    """
    Universal MCP adapter for SkillNexus.
    
    Converts USF skills to MCP tool definitions and handles MCP protocol
    messages for tool discovery and execution.
    """
    
    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.compiler = SkillCompiler()
        self.registry_dir = Path(
            self.config.get("registry_dir", "~/.skillnexus/skills")
        ).expanduser()
        self._skills_cache: dict[str, SkillSpec] = {}
    
    def execute(
        self, skill: SkillSpec, prompt: str, context: ExecutionContext
    ) -> ExecutionResult:
        """
        Execute a skill and return MCP-compatible result.
        """
        started_at = datetime.utcnow().isoformat()
        
        # Compile to MCP tool definition
        mcp_tool = json.loads(self.compiler.compile(skill, "mcp"))
        
        # Generate MCP response
        mcp_result = {
            "jsonrpc": "2.0",
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": prompt,
                    }
                ],
                "isError": False,
            },
            "id": context.metadata.get("request_id", "skillnexus"),
        }
        
        completed_at = datetime.utcnow().isoformat()
        tokens = len(prompt.split()) * 1.3
        
        return ExecutionResult(
            status=ExecutionStatus.SUCCESS,
            output=json.dumps(mcp_result, indent=2),
            tokens_used=int(tokens),
            skill_id=skill.id,
            platform=TargetPlatform.MCP,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=0,
            metadata={"mcp_tool": mcp_tool},
        )
    
    def get_tools_list(self, skills: list[SkillSpec]) -> dict[str, Any]:
        """
        Generate MCP tools/list response for a set of skills.
        
        Returns the standard MCP tools/list response format.
        """
        tools = []
        for skill in skills:
            mcp_def = json.loads(self.compiler.compile(skill, "mcp"))
            tools.append(mcp_def)
        
        return {
            "jsonrpc": "2.0",
            "result": {
                "tools": tools,
            },
            "id": "list_tools",
        }
    
    def handle_call_tool(
        self, tool_name: str, arguments: dict[str, Any], skills: dict[str, SkillSpec]
    ) -> dict[str, Any]:
        """
        Handle MCP tools/call request.
        
        Args:
            tool_name: Name of the skill to execute
            arguments: Input arguments for the skill
            skills: Available skills keyed by name
            
        Returns:
            MCP tools/call response
        """
        skill_name = tool_name.replace("_", "-")
        skill = skills.get(skill_name)
        
        if not skill:
            return {
                "jsonrpc": "2.0",
                "error": {
                    "code": -32601,
                    "message": f"Tool not found: {tool_name}",
                },
                "id": "call_tool",
            }
        
        # Render prompt
        prompt = skill.render_prompt(arguments)
        
        return {
            "jsonrpc": "2.0",
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": prompt,
                    }
                ],
                "isError": False,
            },
            "id": "call_tool",
        }
    
    def generate_mcp_config(self, skills: list[SkillSpec]) -> dict[str, Any]:
        """
        Generate MCP server configuration for Claude/Cursor/etc.
        
        Returns a config snippet that can be added to the MCP client config.
        """
        tools = []
        for skill in skills:
            mcp_def = json.loads(self.compiler.compile(skill, "mcp"))
            tools.append(mcp_def)
        
        return {
            "mcpServers": {
                "skillnexus": {
                    "command": "python",
                    "args": ["-m", "skillnexus.mcp.server"],
                    "env": {
                        "SKILLNEXUS_REGISTRY": str(self.registry_dir),
                    },
                },
            },
            "tools": tools,
        }
    
    def load_skills(self) -> dict[str, SkillSpec]:
        """Load all skills from the registry directory."""
        if self._skills_cache:
            return self._skills_cache
        
        skills = {}
        if not self.registry_dir.exists():
            return skills
        
        for skill_file in self.registry_dir.glob("*.json"):
            try:
                with open(skill_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                spec = SkillSpec.from_dict(data.get("spec", data))
                skills[spec.name] = spec
            except Exception as e:
                logger.debug(f"Failed to load {skill_file}: {e}")
        
        self._skills_cache = skills
        return skills
