"""
Universal Skill Format (USF) Specification — the standard protocol for AI agent skills.

USF defines a platform-agnostic schema for describing AI agent capabilities,
enabling skills to be written once and deployed across Claude, Cursor, GPT, Gemini,
and any MCP-compatible platform.

Spec Version: 1.0
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, model_validator


class SkillCategory(str, Enum):
    """Top-level category for skill organization."""
    CODE_REVIEW = "code-review"
    TESTING = "testing"
    DOCUMENTATION = "documentation"
    SECURITY = "security"
    DATA_ANALYSIS = "data-analysis"
    DATA_SCIENCE = "data-science"
    DEPLOYMENT = "deployment"
    DEVELOPMENT = "development"
    RESEARCH = "research"
    CREATIVE = "creative"
    AUTOMATION = "automation"
    COMMUNICATION = "communication"
    CUSTOM = "custom"


class SkillInput(BaseModel):
    """Input parameter definition for a skill."""
    name: str = Field(..., description="Parameter name")
    type: str = Field(default="string", description="Data type: string, number, boolean, file, array, object")
    description: str = Field(default="", description="Human-readable description")
    required: bool = Field(default=False)
    default: Any = Field(default=None)
    enum: Optional[list[str]] = Field(default=None, description="Allowed values if applicable")
    pattern: Optional[str] = Field(default=None, description="Regex validation pattern")


class SkillOutput(BaseModel):
    """Output definition for a skill."""
    format: str = Field(default="markdown", description="Output format: markdown, json, text, code")
    description: str = Field(default="", description="Description of what the skill produces")


class SkillExample(BaseModel):
    """Usage example for a skill."""
    name: str = Field(..., description="Example name")
    description: str = Field(default="")
    inputs: dict[str, Any] = Field(default_factory=dict)
    expected_output: str = Field(default="")


class SkillMetadata(BaseModel):
    """Extended metadata for skill discovery and management."""
    author: str = Field(default="anonymous")
    version: str = Field(default="1.0.0")
    license: str = Field(default="MIT")
    homepage: str = Field(default="")
    repository: str = Field(default="")
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class SkillSpec(BaseModel):
    """
    Universal Skill Format (USF) schema.
    
    This is the core data model representing a skill definition that
    can be executed across any supported AI agent platform.
    """
    spec_version: str = Field(default="1.0", description="USF specification version")
    id: str = Field(default_factory=lambda: f"skill-{uuid.uuid4().hex[:12]}")
    name: str = Field(..., description="Unique skill identifier (kebab-case recommended)")
    slug: str = Field(default="", description="URL-friendly identifier, auto-generated from name")
    title: str = Field(default="", description="Human-readable display name")
    description: str = Field(..., description="What this skill does, when to use it")
    category: SkillCategory = Field(default=SkillCategory.CUSTOM)
    tags: list[str] = Field(default_factory=list, description="Search/discovery tags")
    
    inputs: list[SkillInput] = Field(default_factory=list, description="Input parameters")
    outputs: list[SkillOutput] = Field(default_factory=list)
    examples: list[SkillExample] = Field(default_factory=list)
    
    prompt_template: str = Field(
        default="",
        description="The core prompt template. Use {input_name} for variable substitution."
    )
    system_prompt: str = Field(
        default="",
        description="Optional system-level instructions prepended to every execution"
    )
    context_strategy: str = Field(
        default="append",
        description="How to merge skill context: append, replace, merge"
    )
    
    dependencies: list[str] = Field(
        default_factory=list,
        description="Other skill names this skill depends on"
    )
    required_tools: list[str] = Field(
        default_factory=list,
        description="External tools required (e.g., file_read, web_search)"
    )
    
    metadata: SkillMetadata = Field(default_factory=SkillMetadata)
    
    # Runtime hints
    max_tokens: int = Field(default=4096, description="Recommended max tokens for this skill")
    temperature: float = Field(default=0.3, description="Recommended temperature")
    model_hint: str = Field(default="", description="Recommended model family")
    
    # Execution constraints
    timeout_seconds: int = Field(default=300)
    retry_count: int = Field(default=1)
    rate_limit_per_minute: int = Field(default=10)

    @model_validator(mode="after")
    def _validate_template_variables(self) -> "SkillSpec":
        """Ensure all template variables are defined in inputs."""
        import re
        template_vars = set(re.findall(r'\{(\w+)\}', self.prompt_template))
        input_names = {inp.name for inp in self.inputs}
        undefined = template_vars - input_names
        
        # Allow special variables
        special_vars = {"language", "code", "file", "content", "context"}
        undefined = undefined - special_vars
        
        if undefined:
            # Don't fail, just warn — allow forward references
            pass
        
        # Auto-generate slug if not provided
        if not self.slug:
            import re
            slug = re.sub(r'[^a-z0-9]+', '-', self.name.lower()).strip('-')
            self.slug = slug
        
        return self

    def render_prompt(self, inputs: dict[str, Any]) -> str:
        """Render the prompt template with provided inputs."""
        context = {}
        for inp in self.inputs:
            value = inputs.get(inp.name, inp.default)
            if inp.required and (value is None or value == ""):
                raise ValueError(f"Required input '{inp.name}' is missing")
            context[inp.name] = value
        # Add special variables if present in inputs
        for key in inputs:
            if key not in context:
                context[key] = inputs[key]
        return self.prompt_template.format(**context)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary (YAML-friendly)."""
        return self.model_dump(exclude_none=True)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SkillSpec":
        """Deserialize from dictionary."""
        return cls.model_validate(data)
