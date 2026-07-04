#!/usr/bin/env python3
"""
Run tests and validate the SkillNexus project.

This script runs the full test suite and validates all example skills.
"""

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent


def run_tests():
    """Run the full test suite."""
    print("🚀 Running SkillNexus Test Suite")
    print("=" * 60)
    
    # Run pytest with coverage
    cmd = [
        sys.executable, "-m", "pytest",
        "tests/",
        "-v",
        "--tb=short",
        "--cov=skillnexus",
        "--cov-report=term-missing",
        "--cov-report=html",
    ]
    
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True)
    
    if result.returncode == 0:
        print("✅ All tests passed!")
        
        # Extract coverage info
        for line in result.stdout.split('\n'):
            if "TOTAL" in line and "coverage" in line:
                print(f"\n📊 Coverage: {line.strip()}")
    else:
        print("❌ Tests failed!")
        print(f"Stdout:\n{result.stdout}")
        print(f"Stderr:\n{result.stderr}")
    
    return result.returncode == 0


def validate_skills():
    """Validate all example skills."""
    print("\n🔍 Validating Example Skills")
    print("=" * 60)
    
    example_dir = PROJECT_ROOT / "examples"
    skill_files = list(example_dir.glob("*.skill.yaml"))
    
    all_valid = True
    for skill_file in skill_files:
        print(f"Validating: {skill_file.name}")
        
        # Try to import and parse
        try:
            import yaml
            with open(skill_file, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
            
            # Check required fields
            required = ["name", "description", "category", "prompt_template"]
            missing = [field for field in required if field not in data]
            
            if missing:
                print(f"  ❌ Missing fields: {missing}")
                all_valid = False
            else:
                print(f"  ✅ Valid")
                
        except Exception as e:
            print(f"  ❌ Error: {e}")
            all_valid = False
    
    return all_valid


def check_imports():
    """Check that all modules can be imported."""
    print("\n📦 Checking Module Imports")
    print("=" * 60)
    
    modules_to_check = [
        "skillnexus",
        "skillnexus.core",
        "skillnexus.core.spec",
        "skillnexus.core.runtime",
        "skillnexus.core.validator",
        "skillnexus.core.compiler",
        "skillnexus.memory.bridge",
        "skillnexus.orchestration.chain",
        "skillnexus.marketplace.registry",
        "skillnexus.cli.main",
    ]
    
    all_imported = True
    for module in modules_to_check:
        try:
            __import__(module)
            print(f"✅ {module}")
        except ImportError as e:
            print(f"❌ {module}: {e}")
            all_imported = False
    
    return all_imported


def main():
    """Main entry point."""
    print("🔧 SkillNexus Project Validation")
    print("=" * 60)
    
    # Check imports first
    if not check_imports():
        print("\n❌ Import check failed. Aborting.")
        return 1
    
    # Run tests
    tests_passed = run_tests()
    
    # Validate skills
    skills_valid = validate_skills()
    
    # Final verdict
    print("\n" + "=" * 60)
    print("🎯 Validation Summary")
    print("=" * 60)
    
    if tests_passed and skills_valid:
        print("✅ All checks PASSED!")
        print("The project is ready for release.")
        return 0
    else:
        print("❌ Validation FAILED:")
        if not tests_passed:
            print("  • Tests did not pass")
        if not skills_valid:
            print("  • Skills validation failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
