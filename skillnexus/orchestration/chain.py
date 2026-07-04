"""
SkillChain Orchestration — compose skills into multi-step pipelines.

Enables complex workflows by chaining skills together with dependency
management, error handling, and result passing between steps.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from skillnexus.core.runtime import SkillRuntime, ExecutionResult, TargetPlatform
from skillnexus.core.spec import SkillSpec

logger = logging.getLogger(__name__)


class ChainStatus(str, Enum):
    """Status of a skill chain execution."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"
    CANCELLED = "cancelled"


class ExecutionMode(str, Enum):
    """Execution strategy for skill chains."""
    SEQUENTIAL = "sequential"  # Run one after another
    PARALLEL = "parallel"      # Run all that can run in parallel
    OPTIMIZED = "optimized"    # Smart parallelization based on dependencies


@dataclass
class ChainNode:
    """A node in the skill chain graph."""
    skill_name: str
    skill_spec: Optional[SkillSpec] = None
    inputs: dict[str, Any] = field(default_factory=dict)
    depends_on: list[str] = field(default_factory=list)
    result: Optional[ExecutionResult] = None
    status: str = "pending"
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


@dataclass
class ChainResult:
    """Result of a skill chain execution."""
    chain_id: str
    status: ChainStatus
    results: dict[str, ExecutionResult] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    total_duration_ms: float = 0.0
    started_at: str = ""
    completed_at: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class SkillChain:
    """
    Orchestrates multiple skills into a directed acyclic graph (DAG).
    
    Supports sequential, parallel, and optimized execution modes with
    dependency resolution and result passing between steps.
    """
    
    def __init__(self, chain_id: Optional[str] = None):
        self.chain_id = chain_id or f"chain_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        self.nodes: dict[str, ChainNode] = {}
        self.runtime = SkillRuntime()
        self.execution_mode = ExecutionMode.OPTIMIZED
        self.platform = TargetPlatform.GENERIC
        self.context: dict[str, Any] = {}
    
    def add(
        self,
        skill_name: str,
        skill_spec: Optional[SkillSpec] = None,
        inputs: Optional[dict[str, Any]] = None,
        depends_on: Optional[list[str]] = None,
    ) -> "SkillChain":
        """
        Add a skill to the chain.
        
        Args:
            skill_name: Unique identifier for this skill in the chain
            skill_spec: SkillSpec definition (or load from registry later)
            inputs: Input parameters for this skill
            depends_on: List of skill names this depends on
            
        Returns:
            Self for chaining
        """
        if skill_name in self.nodes:
            raise ValueError(f"Skill '{skill_name}' already exists in chain")
        
        node = ChainNode(
            skill_name=skill_name,
            skill_spec=skill_spec,
            inputs=inputs or {},
            depends_on=depends_on or [],
        )
        self.nodes[skill_name] = node
        return self
    
    def set_inputs(self, skill_name: str, inputs: dict[str, Any]) -> "SkillChain":
        """Set inputs for a specific skill."""
        if skill_name not in self.nodes:
            raise ValueError(f"Skill '{skill_name}' not found in chain")
        self.nodes[skill_name].inputs = inputs
        return self
    
    def set_platform(self, platform: TargetPlatform) -> "SkillChain":
        """Set target platform for all skills in chain."""
        self.platform = platform
        return self
    
    def set_mode(self, mode: ExecutionMode) -> "SkillChain":
        """Set execution mode."""
        self.execution_mode = mode
        return self
    
    def set_context(self, context: dict[str, Any]) -> "SkillChain":
        """Set shared context for all skills."""
        self.context = context
        return self
    
    def _validate_dag(self) -> list[str]:
        """Validate that the chain forms a valid DAG (no cycles)."""
        errors = []
        
        # Check all dependencies exist
        for node_name, node in self.nodes.items():
            for dep in node.depends_on:
                if dep not in self.nodes:
                    errors.append(
                        f"Skill '{node_name}' depends on non-existent skill '{dep}'"
                    )
        
        # Check for cycles using DFS
        visited = set()
        rec_stack = set()
        
        def dfs(skill_name: str) -> bool:
            if skill_name in rec_stack:
                return True  # Cycle detected
            if skill_name in visited:
                return False
            if skill_name not in self.nodes:
                return False  # Missing dep, already reported
            
            visited.add(skill_name)
            rec_stack.add(skill_name)
            
            for dep in self.nodes[skill_name].depends_on:
                if dfs(dep):
                    return True
            
            rec_stack.remove(skill_name)
            return False
        
        for node_name in self.nodes:
            if node_name not in visited:
                if dfs(node_name):
                    errors.append(f"Cycle detected involving skill '{node_name}'")
        
        return errors
    
    def _topological_sort(self) -> list[str]:
        """Return skills in topological order (dependencies first)."""
        # Kahn's algorithm
        in_degree = {name: 0 for name in self.nodes}
        for node in self.nodes.values():
            for dep in node.depends_on:
                in_degree[node.skill_name] += 1
        
        # Start with nodes with no dependencies
        queue = [name for name, deg in in_degree.items() if deg == 0]
        result = []
        
        while queue:
            node_name = queue.pop(0)
            result.append(node_name)
            
            # Reduce in-degree of dependents
            for other_name, other_node in self.nodes.items():
                if node_name in other_node.depends_on:
                    in_degree[other_name] -= 1
                    if in_degree[other_name] == 0:
                        queue.append(other_name)
        
        if len(result) != len(self.nodes):
            raise ValueError("Graph has cycles, cannot topologically sort")
        
        return result
    
    def _resolve_inputs(self, node: ChainNode, results: dict[str, ExecutionResult]) -> dict[str, Any]:
        """Resolve inputs for a node, including results from dependencies."""
        resolved = node.inputs.copy()
        
        # Add results from dependencies
        for dep_name in node.depends_on:
            if dep_name in results and results[dep_name].success:
                # Pass the entire result as a special variable
                resolved[f"__{dep_name}_result"] = results[dep_name].output
        
        # Add chain context
        resolved["__chain_context"] = self.context
        
        return resolved
    
    def execute(self) -> ChainResult:
        """
        Execute the entire skill chain.
        
        Returns:
            ChainResult with status and individual skill results
        """
        started_at = datetime.utcnow().isoformat()
        
        # Validate
        errors = self._validate_dag()
        if errors:
            return ChainResult(
                chain_id=self.chain_id,
                status=ChainStatus.FAILED,
                errors=errors,
                started_at=started_at,
                completed_at=datetime.utcnow().isoformat(),
            )
        
        # Get execution order
        if self.execution_mode == ExecutionMode.SEQUENTIAL:
            execution_order = self._topological_sort()
        else:
            # For parallel/optimized, we'll execute based on readiness
            execution_order = self._topological_sort()
        
        # Execute
        results: dict[str, ExecutionResult] = {}
        chain_errors = []
        
        if self.execution_mode == ExecutionMode.SEQUENTIAL:
            # Sequential execution
            for skill_name in execution_order:
                node = self.nodes[skill_name]
                
                # Resolve inputs
                inputs = self._resolve_inputs(node, results)
                
                # Execute
                node.started_at = datetime.utcnow().isoformat()
                result = self.runtime.execute(
                    node.skill_spec,
                    inputs,
                    self.platform,
                    self.context,
                )
                node.completed_at = datetime.utcnow().isoformat()
                node.result = result
                node.status = "success" if result.success else "failed"
                
                results[skill_name] = result
                
                if not result.success:
                    chain_errors.append(f"Skill '{skill_name}' failed: {result.error}")
                    if self.execution_mode == ExecutionMode.SEQUENTIAL:
                        break  # Stop chain on failure in sequential mode
        
        elif self.execution_mode in [ExecutionMode.PARALLEL, ExecutionMode.OPTIMIZED]:
            # Parallel execution with dependency resolution
            from concurrent.futures import ThreadPoolExecutor, as_completed
            
            # Group by dependency depth
            depth_map = {}
            for skill_name in execution_order:
                node = self.nodes[skill_name]
                depth = len(node.depends_on)
                depth_map.setdefault(depth, []).append(skill_name)
            
            # Execute levels sequentially, skills within level in parallel
            with ThreadPoolExecutor(max_workers=4) as executor:
                future_to_skill = {}
                
                for depth in sorted(depth_map.keys()):
                    # Submit all skills at this depth
                    for skill_name in depth_map[depth]:
                        node = self.nodes[skill_name]
                        inputs = self._resolve_inputs(node, results)
                        
                        future = executor.submit(
                            self.runtime.execute,
                            node.skill_spec,
                            inputs,
                            self.platform,
                            self.context,
                        )
                        future_to_skill[future] = skill_name
                        node.started_at = datetime.utcnow().isoformat()
                    
                    # Wait for all at this depth to complete
                    for future in as_completed(future_to_skill):
                        skill_name = future_to_skill[future]
                        node = self.nodes[skill_name]
                        
                        try:
                            result = future.result()
                        except Exception as e:
                            result = ExecutionResult(
                                status="failed",
                                error=str(e),
                                skill_id=node.skill_spec.id if node.skill_spec else "",
                                platform=self.platform,
                            )
                        
                        node.completed_at = datetime.utcnow().isoformat()
                        node.result = result
                        node.status = "success" if result.success else "failed"
                        results[skill_name] = result
                        
                        if not result.success:
                            chain_errors.append(f"Skill '{skill_name}' failed: {result.error}")
                    
                    # Clear futures for this depth
                    future_to_skill.clear()
                    
                    # If any failed and we're in optimized mode, stop
                    if chain_errors and self.execution_mode == ExecutionMode.OPTIMIZED:
                        break
        
        completed_at = datetime.utcnow().isoformat()
        total_duration = (
            datetime.fromisoformat(completed_at) - datetime.fromisoformat(started_at)
        ).total_seconds() * 1000
        
        # Determine overall status
        if not results:
            status = ChainStatus.FAILED
        elif chain_errors:
            status = ChainStatus.PARTIAL if len(results) > 0 else ChainStatus.FAILED
        else:
            status = ChainStatus.SUCCESS
        
        return ChainResult(
            chain_id=self.chain_id,
            status=status,
            results=results,
            errors=chain_errors,
            total_duration_ms=total_duration,
            started_at=started_at,
            completed_at=completed_at,
            metadata={
                "execution_mode": self.execution_mode.value,
                "platform": self.platform.value,
                "skill_count": len(self.nodes),
                "success_count": sum(1 for r in results.values() if r.success),
            },
        )
    
    async def execute_async(self) -> ChainResult:
        """Async version of execute."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.execute)
    
    def visualize(self) -> str:
        """Generate a simple text visualization of the chain."""
        lines = [f"Skill Chain: {self.chain_id}", "=" * 40]
        
        for skill_name in self._topological_sort():
            node = self.nodes[skill_name]
            deps = ", ".join(node.depends_on) if node.depends_on else "none"
            lines.append(f"• {skill_name} (depends on: {deps})")
            if node.inputs:
                lines.append(f"  Inputs: {node.inputs}")
        
        lines.append("")
        lines.append(f"Execution mode: {self.execution_mode.value}")
        lines.append(f"Target platform: {self.platform.value}")
        
        return "\n".join(lines)
