# Contributing to SkillNexus

Thank you for your interest in contributing to SkillNexus! This document provides guidelines for contributing to the project.

## Getting Started

1. Fork the repository
2. Clone your fork: `git clone https://github.com/YOUR_USERNAME/skillnexus.git`
3. Install dependencies: `pip install -e ".[dev]"`

## Development Setup

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows

# Install with dev dependencies
pip install -e ".[dev]"

# Run tests
pytest tests/ -v

# Run linting
ruff check skillnexus/
```

## Code Style

- Follow PEP 8 for Python code
- Use type hints for all public functions
- Write docstrings in Google style format
- Keep lines under 100 characters
- Use meaningful variable names

## Testing

- Write tests for all new functionality
- Tests should be in `tests/` directory
- Run `pytest tests/ -v` before submitting PR

## Creating a Skill

To contribute a new skill:

1. Create a `.skill.yaml` file in `examples/`
2. Follow the USF v1.0 specification
3. Run `skillnexus validate your-skill.skill.yaml`
4. Include examples in the skill definition
5. Submit a PR with your skill

## Pull Request Process

1. Update documentation if needed
2. Add entry to CHANGELOG.md under `[Unreleased]`
3. Ensure all tests pass
4. Request review from maintainers

## Questions?

Open an issue or join the discussion in the [Discussions](https://github.com/lanekingkong/skillnexus/discussions) tab.
