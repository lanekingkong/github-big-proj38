# SkillNexus Development Guide

This document explains the architecture and development workflow for SkillNexus contributors.

## Architecture Overview

```
skillnexus/
├── core/           # Core engine (spec, runtime, validator, compiler)
├── memory/         # Memory Bridge (vector DB backends)
├── orchestration/  # SkillChain (DAG execution)
├── marketplace/    # SkillMarket (registry, discovery, ratings)
├── cli/            # CLI tools (skillnexus, skillforge)
├── integrations/   # Platform adapters (Claude, Cursor, GPT, MCP)
```

### Data Flow

```
USF Skill (.yaml) → Validator → Runtime/Compiler → Platform Adapter → AI Agent
                                         ↓
                                  SkillChain (DAG)
                                         ↓
                                  MemoryBridge (Context)
```

## Key Design Decisions

### 1. Universal Skill Format (USF)
USF is designed to be the "llm.txt for skills" — a single format that compiles to
multiple platform-native formats. This avoids vendor lock-in and enables skill
portability across AI ecosystems.

### 2. Platform-Agnostic Core
The core runtime is platform-agnostic. Platform-specific logic is isolated in
the `integrations/` module, enabling easy addition of new platforms.

### 3. Validator-First Design
Every skill must pass validation before execution. The validator ensures quality
and consistency, preventing runtime errors.

### 4. Chain as DAG
SkillChain uses a directed acyclic graph (DAG) model with topological sorting,
enabling both sequential and parallel execution with dependency resolution.

### 5. Memory as Plugin
MemoryBridge supports multiple backends (ChromaDB, SQLite, planned: Qdrant, pgvector)
through a common interface, allowing users to choose based on their infrastructure.

## Adding a New Platform

1. Create `skillnexus/integrations/<platform>.py`
2. Implement the adapter class with `execute()` method
3. Add platform support to `compiler.py:compile()`
4. Register in `TargetPlatform` enum
5. Add tests in `tests/test_integrations.py`

## Adding a New Memory Backend

1. Create backend class extending `BaseMemoryBackend`
2. Implement all abstract methods
3. Register in `MemoryBackend` enum
4. Add to `MemoryBridge._create_backend()`
5. Add tests

## Release Process

1. Update version in `pyproject.toml`
2. Update CHANGELOG.md with release date
3. Run full test suite: `pytest tests/ -v`
4. Create git tag: `git tag vX.Y.Z`
5. Push tags: `git push --tags`
6. Build package: `python -m build`
