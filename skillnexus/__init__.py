"""
SkillNexus — Universal AI Skill Protocol, Marketplace & Runtime

Write once, run on any AI agent platform.
"""

__version__ = "1.0.0"
__author__ = "lanekingkong"
__license__ = "MIT"

from skillnexus.core.spec import SkillSpec, SkillInput, SkillOutput
from skillnexus.core.runtime import SkillRuntime
from skillnexus.core.validator import SkillValidator
from skillnexus.core.compiler import SkillCompiler

__all__ = [
    "SkillSpec",
    "SkillInput",
    "SkillOutput",
    "SkillRuntime",
    "SkillValidator",
    "SkillCompiler",
]
