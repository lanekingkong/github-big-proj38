"""
Skill Validator — validate USF skill definitions for correctness and best practices.

Performs syntax validation, semantic checks, and best-practice recommendations
to ensure skills are well-formed and portable across platforms.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from skillnexus.core.spec import SkillSpec

logger = logging.getLogger(__name__)


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass
class ValidationIssue:
    """A single validation issue found during skill checking."""
    severity: Severity
    message: str
    field: str = ""
    suggestion: str = ""


@dataclass
class ValidationReport:
    """Complete validation report for a skill."""
    skill_name: str
    valid: bool = True
    issues: list[ValidationIssue] = field(default_factory=list)
    score: float = 100.0  # 0-100 quality score

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == Severity.WARNING)


class SkillValidator:
    """
    Validates USF skill definitions against the specification and best practices.
    
    Performs multiple levels of validation:
    1. Schema validation — ensures the spec conforms to USF
    2. Semantic validation — checks for logical consistency
    3. Best practices — ensures portability and quality
    4. Security scan — detects potentially dangerous patterns
    """

    # Minimum recommended values
    MIN_DESCRIPTION_LENGTH = 20
    MIN_TAGS_COUNT = 2
    MAX_PROMPT_LENGTH = 16000
    RECOMMENDED_CATEGORIES = {
        "code-review", "testing", "documentation", "security",
        "data-analysis", "deployment", "research", "creative",
        "automation", "communication"
    }

    # Security-sensitive patterns to flag
    SECURITY_PATTERNS = [
        ("exec(", "Use of exec() may allow code injection"),
        ("eval(", "Use of eval() may allow code injection"),
        ("rm -rf", "Destructive shell command detected"),
        ("DELETE FROM", "SQL deletion detected"),
        ("DROP TABLE", "SQL table drop detected"),
        ("subprocess", "Subprocess execution may be dangerous"),
        ("os.system", "OS command execution may be dangerous"),
    ]

    def validate(self, skill: SkillSpec) -> ValidationReport:
        """
        Run full validation suite on a skill.
        
        Returns a ValidationReport with all issues and a quality score.
        """
        report = ValidationReport(skill_name=skill.name)
        
        self._check_schema(skill, report)
        self._check_semantics(skill, report)
        self._check_best_practices(skill, report)
        self._check_security(skill, report)
        self._check_portability(skill, report)
        
        report.valid = report.error_count == 0
        report.score = self._calculate_score(report)
        
        return report

    def _check_schema(self, skill: SkillSpec, report: ValidationReport) -> None:
        """Schema-level validation."""
        if not skill.name:
            report.issues.append(ValidationIssue(
                Severity.ERROR, "Skill name is required", "name"
            ))
        
        if len(skill.name) > 100:
            report.issues.append(ValidationIssue(
                Severity.WARNING,
                f"Skill name is {len(skill.name)} chars — consider using a shorter name (max 100 recommended)",
                "name"
            ))
        
        if skill.name and (not skill.name.islower() or " " in skill.name):
            report.issues.append(ValidationIssue(
                Severity.WARNING,
                f"Skill name '{skill.name}' should be kebab-case (lowercase, hyphens)",
                "name",
                "Use format like 'my-skill-name'"
            ))
        
        if not skill.description:
            report.issues.append(ValidationIssue(
                Severity.ERROR, "Skill description is required", "description"
            ))
        
        if not skill.prompt_template:
            report.issues.append(ValidationIssue(
                Severity.ERROR, "Prompt template is required", "prompt_template"
            ))

    def _check_semantics(self, skill: SkillSpec, report: ValidationReport) -> None:
        """Semantic consistency checks."""
        # Check input names are unique
        input_names = [inp.name for inp in skill.inputs]
        if len(input_names) != len(set(input_names)):
            report.issues.append(ValidationIssue(
                Severity.ERROR, "Duplicate input parameter names found", "inputs"
            ))
        
        # Check template variables reference defined inputs
        import re
        template_vars = set(re.findall(r'\{(\w+)\}', skill.prompt_template))
        defined_inputs = set(input_names)
        special_vars = {"language", "code", "file", "content", "context"}
        undefined = template_vars - defined_inputs - special_vars
        
        for var in undefined:
            report.issues.append(ValidationIssue(
                Severity.WARNING,
                f"Template variable '{{{var}}}' is not defined in inputs",
                "prompt_template",
                f"Add an input parameter named '{var}' or remove from template"
            ))
        
        # Check for unused inputs
        unused = defined_inputs - template_vars
        for inp_name in unused:
            inp = next(i for i in skill.inputs if i.name == inp_name)
            if inp.required:
                report.issues.append(ValidationIssue(
                    Severity.WARNING,
                    f"Required input '{inp_name}' is not used in prompt template",
                    "inputs",
                    "Consider removing or using in template"
                ))

    def _check_best_practices(self, skill: SkillSpec, report: ValidationReport) -> None:
        """Best practice recommendations."""
        if len(skill.description) < self.MIN_DESCRIPTION_LENGTH:
            report.issues.append(ValidationIssue(
                Severity.WARNING,
                "Description is quite short — consider adding more detail",
                "description"
            ))
        
        if len(skill.tags) < self.MIN_TAGS_COUNT:
            report.issues.append(ValidationIssue(
                Severity.INFO,
                "Add more tags to improve discoverability (recommend 3+)",
                "tags"
            ))
        
        if len(skill.prompt_template) > self.MAX_PROMPT_LENGTH:
            report.issues.append(ValidationIssue(
                Severity.WARNING,
                f"Prompt template is {len(skill.prompt_template)} chars — consider splitting",
                "prompt_template"
            ))
        
        if not skill.examples:
            report.issues.append(ValidationIssue(
                Severity.INFO,
                "Adding examples improves usability and testing",
                "examples"
            ))
        
        if not skill.metadata.author or skill.metadata.author == "anonymous":
            report.issues.append(ValidationIssue(
                Severity.INFO,
                "Consider setting an author name for attribution",
                "metadata.author"
            ))

    def _check_security(self, skill: SkillSpec, report: ValidationReport) -> None:
        """Security scanning for dangerous patterns."""
        combined_text = skill.prompt_template + " " + skill.system_prompt
        combined_lower = combined_text.lower()
        
        for pattern, message in self.SECURITY_PATTERNS:
            if pattern.lower() in combined_lower:
                report.issues.append(ValidationIssue(
                    Severity.WARNING,
                    f"Security concern: {message}",
                    "prompt_template",
                    "Review whether this pattern is necessary"
                ))

    def _check_portability(self, skill: SkillSpec, report: ValidationReport) -> None:
        """Portability checks for cross-platform compatibility."""
        # Check for platform-specific references
        platform_specific = ["claude", "cursor", "gpt-4", "gemini", "openai"]
        combined = (skill.prompt_template + " " + skill.system_prompt).lower()
        
        for ref in platform_specific:
            if ref in combined:
                report.issues.append(ValidationIssue(
                    Severity.INFO,
                    f"Skill references '{ref}' which may reduce portability",
                    "prompt_template",
                    "Use generic terms for better cross-platform compatibility"
                ))
                break  # Only report once

    def _calculate_score(self, report: ValidationReport) -> float:
        """Calculate quality score from 0-100."""
        base = 100.0
        base -= report.error_count * 15
        base -= report.warning_count * 5
        base -= sum(1 for i in report.issues if i.severity == Severity.INFO) * 1
        return max(0.0, min(100.0, base))
