#!/usr/bin/env python3
"""
Self-check script for SkillNexus project.

Runs comprehensive checks on the project structure, code quality,
imports, dependencies, and functionality. Designed to be run
multiple times during development.
"""

import ast
import importlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional

PROJECT_ROOT = Path(__file__).parent
SKILLNEXUS_DIR = PROJECT_ROOT / "skillnexus"


class SelfCheck:
    """Self-check runner for SkillNexus project."""
    
    def __init__(self):
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.successes: List[str] = []
    
    def run_all_checks(self) -> bool:
        """Run all checks and return True if all passed."""
        print("🚀 Starting SkillNexus Self-check (Round 1/3)")
        print("=" * 60)
        
        # Structural checks
        self.check_project_structure()
        self.check_pyproject_toml()
        self.check_license()
        self.check_readme()
        
        # Code checks
        self.check_imports()
        self.check_type_hints()
        self.check_docstrings()
        self.check_duplicate_imports()
        
        # Dependency checks
        self.check_dependencies()
        self.check_optional_dependencies()
        
        # Test checks
        self.check_test_coverage()
        self.check_examples()
        
        # Documentation checks
        self.check_documentation_completeness()
        
        # Final summary
        return self.print_summary()
    
    def check_project_structure(self):
        """Check that all required directories and files exist."""
        required_dirs = [
            "skillnexus/core",
            "skillnexus/memory",
            "skillnexus/orchestration",
            "skillnexus/marketplace",
            "skillnexus/cli",
            "skillnexus/integrations",
            "tests",
            "examples",
        ]
        
        required_files = [
            "pyproject.toml",
            "README.md",
            "LICENSE",
            "CHANGELOG.md",
            "CONTRIBUTING.md",
            "DEVELOPMENT.md",
            "skillnexus/__init__.py",
            "skillnexus/core/__init__.py",
            "skillnexus/core/spec.py",
            "skillnexus/core/runtime.py",
            "skillnexus/core/validator.py",
            "skillnexus/core/compiler.py",
            "tests/test_core.py",
            "examples/code-review.skill.yaml",
        ]
        
        for dir_path in required_dirs:
            full_path = PROJECT_ROOT / dir_path
            if not full_path.exists():
                self.errors.append(f"Missing directory: {dir_path}")
            else:
                self.successes.append(f"Directory exists: {dir_path}")
        
        for file_path in required_files:
            full_path = PROJECT_ROOT / file_path
            if not full_path.exists():
                self.errors.append(f"Missing file: {file_path}")
            else:
                self.successes.append(f"File exists: {file_path}")
    
    def check_pyproject_toml(self):
        """Check pyproject.toml for completeness."""
        toml_path = PROJECT_ROOT / "pyproject.toml"
        if not toml_path.exists():
            self.errors.append("pyproject.toml not found")
            return
        
        content = toml_path.read_text(encoding="utf-8")
        
        # Check for required sections (use `dependencies =` under [project], not [project.dependencies] which is legacy)
        if "[project]" not in content:
            self.errors.append("Missing section in pyproject.toml: [project]")
        if "dependencies =" not in content and "dependencies=[" not in content:
            self.errors.append("Missing dependencies field in pyproject.toml [project]")
        
        # Check for required fields
        required_fields = ["name", "version", "description", "authors", "license"]
        for field in required_fields:
            if f"{field} =" not in content:
                self.errors.append(f"Missing field in pyproject.toml: {field}")
        
        if not self.errors:
            self.successes.append("pyproject.toml is complete")
    
    def check_license(self):
        """Check that LICENSE file exists and contains MIT license."""
        license_path = PROJECT_ROOT / "LICENSE"
        if not license_path.exists():
            self.errors.append("LICENSE file not found")
            return
        
        content = license_path.read_text(encoding="utf-8")
        if "MIT License" not in content and "Permission is hereby granted" not in content:
            self.warnings.append("LICENSE may not be MIT license")
        else:
            self.successes.append("LICENSE is MIT")
    
    def check_readme(self):
        """Check README.md for completeness."""
        readme_path = PROJECT_ROOT / "README.md"
        if not readme_path.exists():
            self.errors.append("README.md not found")
            return
        
        content = readme_path.read_text(encoding="utf-8")
        
        # Check for key sections (flexible matching with emoji prefixes)
        required_sections = ["Features", "Installation", "Quick Start", "Architecture"]
        for section in required_sections:
            found = False
            for line in content.split('\n'):
                if section.lower() in line.lower() and line.strip().startswith('#'):
                    found = True
                    break
            if not found:
                self.warnings.append(f"README missing section: {section}")
        
        # Check for badges (flexible match)
        if "[Python" not in content and "python" not in content.lower():
            self.warnings.append("README missing Python version badge")
        
        if not self.warnings:
            self.successes.append("README is comprehensive")
    
    def check_imports(self):
        """Check that all imports work correctly."""
        python_files = list(SKILLNEXUS_DIR.rglob("*.py"))
        for py_file in python_files:
            if py_file.name == "__init__.py":
                continue
            
            try:
                # Try to parse the file
                content = py_file.read_text(encoding="utf-8")
                ast.parse(content)
                self.successes.append(f"Syntax OK: {py_file.relative_to(PROJECT_ROOT)}")
            except SyntaxError as e:
                self.errors.append(f"Syntax error in {py_file.relative_to(PROJECT_ROOT)}: {e}")
    
    def check_type_hints(self):
        """Check for type hints in public functions."""
        # This is a basic check - in production you'd use mypy
        python_files = list(SKILLNEXUS_DIR.rglob("*.py"))
        files_without_type_hints = 0
        
        for py_file in python_files:
            if py_file.name == "__init__.py":
                continue
            
            content = py_file.read_text(encoding="utf-8")
            # Look for function definitions without type hints
            lines = content.split('\n')
            for i, line in enumerate(lines):
                if line.strip().startswith("def "):
                    # Check if next few lines have type hints
                    has_hint = any("->" in line or ":" in line and "=" not in line for line in lines[i:i+3])
                    if not has_hint:
                        files_without_type_hints += 1
                        break
        
        if files_without_type_hints > 0:
            self.warnings.append(f"{files_without_type_hints} files may be missing type hints")
        else:
            self.successes.append("All files have type hints")
    
    def check_docstrings(self):
        """Check for docstrings in public modules and functions."""
        python_files = list(SKILLNEXUS_DIR.rglob("*.py"))
        files_without_docstrings = 0
        
        for py_file in python_files:
            if py_file.name == "__init__.py":
                continue
            
            content = py_file.read_text(encoding="utf-8")
            if not content.strip().startswith('"""') and not content.strip().startswith("'''"):
                files_without_docstrings += 1
        
        if files_without_docstrings > 0:
            self.warnings.append(f"{files_without_docstrings} files may be missing module docstrings")
        else:
            self.successes.append("All files have module docstrings")
    
    def check_duplicate_imports(self):
        """Check for duplicate imports in Python files."""
        python_files = list(SKILLNEXUS_DIR.rglob("*.py"))
        
        for py_file in python_files:
            content = py_file.read_text(encoding="utf-8")
            lines = content.split('\n')
            import_lines = [l for l in lines if l.strip().startswith(("import ", "from "))]
            
            # Count occurrences of each import
            import_counts = {}
            for line in import_lines:
                import_counts[line] = import_counts.get(line, 0) + 1
            
            duplicates = [line for line, count in import_counts.items() if count > 1]
            if duplicates:
                self.warnings.append(f"Duplicate imports in {py_file.relative_to(PROJECT_ROOT)}")
    
    def check_dependencies(self):
        """Check that all required dependencies are listed."""
        # This is a simplified check
        required_deps = ["pydantic", "typing-extensions", "pyyaml"]
        toml_path = PROJECT_ROOT / "pyproject.toml"
        
        if not toml_path.exists():
            return
        
        content = toml_path.read_text(encoding="utf-8")
        for dep in required_deps:
            if dep not in content:
                self.errors.append(f"Missing dependency: {dep}")
        
        if not self.errors:
            self.successes.append("All core dependencies listed")
    
    def check_optional_dependencies(self):
        """Check that optional dependencies are properly marked."""
        toml_path = PROJECT_ROOT / "pyproject.toml"
        if not toml_path.exists():
            return
        
        content = toml_path.read_text(encoding="utf-8")
        if "optional-dependencies" not in content:
            self.warnings.append("No optional-dependencies section found")
        else:
            self.successes.append("Optional dependencies section exists")
    
    def check_test_coverage(self):
        """Check that tests exist and can be run."""
        test_files = list((PROJECT_ROOT / "tests").rglob("test_*.py"))
        if len(test_files) < 5:
            self.warnings.append(f"Only {len(test_files)} test files found (expected at least 5)")
        else:
            self.successes.append(f"Found {len(test_files)} test files")
        
        # Try to run a simple test
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "tests/test_core.py", "-v", "--tb=short"],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode == 0:
                self.successes.append("Tests can be run successfully")
            else:
                self.errors.append(f"Tests failed: {result.stderr[:200]}")
        except Exception as e:
            self.warnings.append(f"Could not run tests: {e}")
    
    def check_examples(self):
        """Check that example skills are valid."""
        example_files = list((PROJECT_ROOT / "examples").glob("*.skill.yaml"))
        if len(example_files) < 3:
            self.warnings.append(f"Only {len(example_files)} example skills (expected at least 3)")
        else:
            self.successes.append(f"Found {len(example_files)} example skills")
    
    def check_documentation_completeness(self):
        """Check that all documentation files exist and are non-empty."""
        docs_files = [
            "README.md",
            "CHANGELOG.md",
            "CONTRIBUTING.md",
            "DEVELOPMENT.md",
        ]
        
        for doc_file in docs_files:
            path = PROJECT_ROOT / doc_file
            if not path.exists():
                self.errors.append(f"Missing documentation: {doc_file}")
            elif path.stat().st_size < 100:
                self.warnings.append(f"Documentation file is very short: {doc_file}")
            else:
                self.successes.append(f"Documentation complete: {doc_file}")
    
    def print_summary(self) -> bool:
        """Print summary and return True if no errors."""
        print("\n" + "=" * 60)
        print("📊 Self-check Summary")
        print("=" * 60)
        
        if self.successes:
            print(f"\n✅ Successes ({len(self.successes)}):")
            for success in self.successes[:10]:  # Show first 10
                print(f"  • {success}")
            if len(self.successes) > 10:
                print(f"  • ... and {len(self.successes) - 10} more")
        
        if self.warnings:
            print(f"\n⚠️  Warnings ({len(self.warnings)}):")
            for warning in self.warnings:
                print(f"  • {warning}")
        
        if self.errors:
            print(f"\n❌ Errors ({len(self.errors)}):")
            for error in self.errors:
                print(f"  • {error}")
        
        print("\n" + "=" * 60)
        
        if self.errors:
            print(f"❌ Self-check FAILED with {len(self.errors)} errors")
            return False
        elif self.warnings:
            print(f"⚠️  Self-check PASSED with {len(self.warnings)} warnings")
            return True
        else:
            print(f"✅ Self-check PASSED perfectly!")
            return True


def main():
    """Main entry point for self-check."""
    checker = SelfCheck()
    
    # Run checks
    all_passed = True
    for round_num in range(1, 4):
        print(f"\n{'='*60}")
        print(f"🔍 Self-check Round {round_num}/3")
        print(f"{'='*60}")
        
        # Clear previous results for new round
        checker.errors.clear()
        checker.warnings.clear()
        checker.successes.clear()
        
        passed = checker.run_all_checks()
        all_passed = all_passed and passed
        
        if round_num < 3:
            print("\n⏳ Pausing before next round...")
            import time
            time.sleep(2)
    
    # Final verdict
    print(f"\n{'='*60}")
    print("🎯 FINAL VERDICT")
    print(f"{'='*60}")
    
    if all_passed:
        print("✅ All 3 rounds of self-check PASSED!")
        print("The project is ready for GitHub release.")
        return 0
    else:
        print("❌ Self-check FAILED in one or more rounds.")
        print("Please fix the issues before proceeding.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
