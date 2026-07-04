"""
SkillNexus CLI — command-line interface for the SkillNexus platform.

Provides commands for skill creation, validation, execution, compilation,
publishing, and marketplace operations.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Optional

import typer
import yaml
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.syntax import Syntax
from rich.text import Text

from skillnexus.core.spec import SkillSpec, SkillCategory
from skillnexus.core.runtime import SkillRuntime, TargetPlatform
from skillnexus.core.validator import SkillValidator
from skillnexus.core.compiler import SkillCompiler
from skillnexus.marketplace.registry import SkillMarket, SkillVisibility
from skillnexus.orchestration.chain import SkillChain, ExecutionMode

app = typer.Typer(
    name="skillnexus",
    help="Universal AI Skill Protocol, Marketplace & Runtime",
    add_completion=True,
)

console = Console()
logger = logging.getLogger(__name__)


@app.command()
def version():
    """Show SkillNexus version."""
    from skillnexus import __version__
    console.print(f"[bold green]SkillNexus v{__version__}[/bold green]")


@app.command()
def validate(
    skill_file: Path = typer.Argument(..., help="Path to USF skill file (.yaml or .json)")
):
    """Validate a USF skill definition."""
    if not skill_file.exists():
        console.print(f"[red]Error:[/red] File not found: {skill_file}")
        raise typer.Exit(1)

    try:
        if skill_file.suffix in (".yaml", ".yml"):
            with open(skill_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        else:
            with open(skill_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        
        skill = SkillSpec.from_dict(data)
    except Exception as e:
        console.print(f"[red]Error:[/red] Failed to parse skill file: {e}")
        raise typer.Exit(1)

    validator = SkillValidator()
    report = validator.validate(skill)

    # Display results
    if report.valid:
        console.print(f"[green]✓[/green] Skill '{skill.name}' is valid")
    else:
        console.print(f"[red]✗[/red] Skill '{skill.name}' has errors")

    console.print(f"Score: [bold]{report.score:.0f}/100[/bold]")
    console.print(
        f"Issues: [red]{report.error_count} errors[/red], "
        f"[yellow]{report.warning_count} warnings[/yellow], "
        f"[blue]{len(report.issues) - report.error_count - report.warning_count} info[/blue]"
    )
    
    if report.issues:
        table = Table(title="Validation Report")
        table.add_column("Severity", style="bold")
        table.add_column("Field")
        table.add_column("Message")
        table.add_column("Suggestion")
        
        for issue in report.issues:
            color = {
                "error": "red",
                "warning": "yellow",
                "info": "blue"
            }.get(issue.severity, "white")
            table.add_row(
                f"[{color}]{issue.severity.upper()}[/{color}]",
                issue.field,
                issue.message,
                issue.suggestion or "",
            )
        
        console.print(table)
    
    if not report.valid:
        raise typer.Exit(1)


@app.command()
def run(
    skill_file: Path = typer.Argument(..., help="Path to USF skill file"),
    platform: str = typer.Option("generic", "--platform", "-p", help="Target platform: claude, cursor, gpt, mcp, gemini, generic"),
    inputs: Optional[str] = typer.Option(None, "--inputs", "-i", help="JSON or YAML string of input parameters"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
):
    """Execute a skill on the specified platform."""
    if not skill_file.exists():
        console.print(f"[red]Error:[/red] File not found: {skill_file}")
        raise typer.Exit(1)

    # Load skill
    try:
        if skill_file.suffix in (".yaml", ".yml"):
            with open(skill_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        else:
            with open(skill_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        
        skill = SkillSpec.from_dict(data)
    except Exception as e:
        console.print(f"[red]Error:[/red] Failed to parse skill file: {e}")
        raise typer.Exit(1)

    # Parse inputs
    input_dict = {}
    if inputs:
        try:
            input_dict = json.loads(inputs)
        except json.JSONDecodeError:
            try:
                input_dict = yaml.safe_load(inputs)
            except Exception:
                console.print(f"[red]Error:[/red] Invalid inputs format")
                raise typer.Exit(1)

    # Resolve platform
    try:
        target = TargetPlatform(platform.lower())
    except ValueError:
        console.print(f"[red]Error:[/red] Unknown platform: {platform}")
        console.print(f"Available: {[p.value for p in TargetPlatform]}")
        raise typer.Exit(1)

    # Execute
    runtime = SkillRuntime()
    
    with console.status(f"[bold green]Executing '{skill.name}' on {platform}..."):
        result = runtime.execute(skill, input_dict, target)

    # Display results
    if result.success:
        console.print(f"[green]✓[/green] Skill executed successfully in {result.duration_ms:.0f}ms")
        if result.tokens_used:
            console.print(f"Tokens used: {result.tokens_used}")
        
        if verbose:
            console.print(Panel(result.output, title="Output"))
        
        # Print result as JSON for piping
        console.print_json(json.dumps({
            "status": "success",
            "output": result.output,
            "duration_ms": result.duration_ms,
            "tokens_used": result.tokens_used,
        }))
    else:
        console.print(f"[red]✗[/red] Skill execution failed: {result.error}")
        raise typer.Exit(1)


@app.command()
def compile_cmd(
    skill_file: Path = typer.Argument(..., help="Path to USF skill file"),
    platform: str = typer.Option("all", "--platform", "-p", help="Target platform or 'all'"),
    output_dir: Optional[Path] = typer.Option(None, "--output", "-o", help="Output directory"),
):
    """Compile a USF skill to platform-native format."""
    if not skill_file.exists():
        console.print(f"[red]Error:[/red] File not found: {skill_file}")
        raise typer.Exit(1)

    # Load skill
    try:
        if skill_file.suffix in (".yaml", ".yml"):
            with open(skill_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        else:
            with open(skill_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        
        skill = SkillSpec.from_dict(data)
    except Exception as e:
        console.print(f"[red]Error:[/red] Failed to parse skill file: {e}")
        raise typer.Exit(1)

    compiler = SkillCompiler()

    if platform == "all":
        results = compiler.compile_all(skill)
        
        if output_dir:
            output_dir.mkdir(parents=True, exist_ok=True)
            for plat, compiled in results.items():
                out_file = output_dir / f"{skill.name}.{plat}"
                if plat == "claude":
                    out_file = output_dir / f"{skill.name}.md"
                elif plat in ("gpt", "mcp"):
                    out_file = output_dir / f"{skill.name}.{plat}.json"
                else:
                    out_file = output_dir / f"{skill.name}.{plat}"
                
                with open(out_file, "w", encoding="utf-8") as f:
                    f.write(compiled)
                console.print(f"[green]✓[/green] Compiled to: {out_file}")
        else:
            for plat, compiled in results.items():
                console.print(Panel(
                    Syntax(compiled, "markdown" if plat == "claude" or plat == "cursor" else "json"),
                    title=f"[bold]{plat.upper()}[/bold]"
                ))
    else:
        compiled = compiler.compile(skill, platform)
        
        if output_dir:
            output_dir.mkdir(parents=True, exist_ok=True)
            out_file = output_dir / f"{skill.name}.{platform}"
            with open(out_file, "w", encoding="utf-8") as f:
                f.write(compiled)
            console.print(f"[green]✓[/green] Compiled to: {out_file}")
        else:
            console.print(Panel(
                Syntax(compiled, "markdown" if platform in ("claude", "cursor") else "json"),
                title=f"[bold]{platform.upper()}[/bold]"
            ))


@app.command()
def search(
    query: str = typer.Argument("", help="Search query"),
    category: Optional[str] = typer.Option(None, "--category", "-c", help="Filter by category"),
    tags: Optional[str] = typer.Option(None, "--tags", "-t", help="Filter by tags (comma-separated)"),
    limit: int = typer.Option(20, "--limit", "-n", help="Maximum results"),
):
    """Search the skill marketplace."""
    market = SkillMarket()
    
    tag_list = tags.split(",") if tags else None
    results = market.search(
        query=query,
        category=category,
        tags=tag_list,
        limit=limit,
    )
    
    if not results:
        console.print("[yellow]No skills found.[/yellow]")
        return
    
    table = Table(title=f"Skill Marketplace — {len(results)} results")
    table.add_column("Name", style="bold cyan")
    table.add_column("Rating", justify="right")
    table.add_column("Downloads", justify="right")
    table.add_column("Publisher")
    table.add_column("Description")
    
    for r in results:
        table.add_row(
            r["name"],
            f"{r['rating']:.1f}" if r["rating"] else "N/A",
            str(r.get("downloads", 0)),
            r.get("publisher", ""),
            r["description"][:60] + "..." if len(r["description"]) > 60 else r["description"],
        )
    
    console.print(table)


@app.command()
def install(
    skill_id: str = typer.Argument(..., help="Skill ID to install"),
):
    """Install a skill from the marketplace."""
    market = SkillMarket()
    
    with console.status(f"[bold green]Installing {skill_id}..."):
        skill = market.install(skill_id)
    
    if skill:
        console.print(f"[green]✓[/green] Installed: {skill.name}")
        console.print(f"  Description: {skill.description}")
        console.print(f"  Category: {skill.category.value}")
        console.print(f"  Parameters: {len(skill.inputs)}")
    else:
        console.print(f"[red]✗[/red] Skill not found: {skill_id}")
        raise typer.Exit(1)


@app.command()
def publish(
    skill_file: Path = typer.Argument(..., help="Path to USF skill file"),
    visibility: str = typer.Option("public", "--visibility", "-v", help="public, unlisted, private"),
    publisher: str = typer.Option("anonymous", "--publisher", "-a", help="Publisher name"),
):
    """Publish a skill to the marketplace."""
    if not skill_file.exists():
        console.print(f"[red]Error:[/red] File not found: {skill_file}")
        raise typer.Exit(1)

    try:
        if skill_file.suffix in (".yaml", ".yml"):
            with open(skill_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        else:
            with open(skill_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        
        skill = SkillSpec.from_dict(data)
    except Exception as e:
        console.print(f"[red]Error:[/red] Failed to parse skill file: {e}")
        raise typer.Exit(1)

    market = SkillMarket()
    skill_id = market.publish(
        skill,
        visibility=SkillVisibility(visibility),
        publisher=publisher,
    )
    
    console.print(f"[green]✓[/green] Published: {skill.name}")
    console.print(f"  ID: {skill_id}")
    console.print(f"  Visibility: {visibility}")


@app.command()
def chain(
    skill_files: list[Path] = typer.Argument(..., help="Skill files in execution order"),
    platform: str = typer.Option("generic", "--platform", "-p"),
    mode: str = typer.Option("sequential", "--mode", "-m", help="sequential, parallel, optimized"),
):
    """Execute multiple skills as a chain."""
    if not skill_files:
        console.print("[red]Error:[/red] No skill files provided")
        raise typer.Exit(1)

    # Load all skills
    skills = []
    for sf in skill_files:
        if not sf.exists():
            console.print(f"[red]Error:[/red] File not found: {sf}")
            raise typer.Exit(1)
        try:
            if sf.suffix in (".yaml", ".yml"):
                with open(sf, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f)
            else:
                with open(sf, "r", encoding="utf-8") as f:
                    data = json.load(f)
            skills.append(SkillSpec.from_dict(data))
        except Exception as e:
            console.print(f"[red]Error:[/red] Failed to parse {sf}: {e}")
            raise typer.Exit(1)

    # Build chain
    chain = SkillChain()
    chain.set_platform(TargetPlatform(platform))
    chain.set_mode(ExecutionMode(mode))
    
    for i, skill in enumerate(skills):
        deps = [skills[i-1].name] if i > 0 else []
        chain.add(skill.name, skill, depends_on=deps)

    # Execute
    with console.status("[bold green]Executing skill chain..."):
        result = chain.execute()

    # Display results
    if result.status.value == "success":
        console.print(f"[green]✓[/green] Chain executed successfully in {result.total_duration_ms:.0f}ms")
    elif result.status.value == "partial":
        console.print(f"[yellow]⚠[/yellow] Chain partially completed in {result.total_duration_ms:.0f}ms")
    else:
        console.print(f"[red]✗[/red] Chain failed")

    for skill_name, exec_result in result.results.items():
        icon = "✓" if exec_result.success else "✗"
        color = "green" if exec_result.success else "red"
        console.print(f"  [{color}]{icon}[/{color}] {skill_name} ({exec_result.duration_ms:.0f}ms)")

    if result.errors:
        console.print("\n[red]Errors:[/red]")
        for error in result.errors:
            console.print(f"  - {error}")


@app.command()
def memory(
    action: str = typer.Argument(..., help="search, index, stats, clear"),
    query: Optional[str] = typer.Option(None, "--query", "-q", help="Search query"),
    project_path: Optional[Path] = typer.Option(None, "--project", help="Project directory to index"),
    namespace: str = typer.Option("default", "--namespace", "-n", help="Memory namespace"),
):
    """Manage the memory bridge."""
    from skillnexus.memory.bridge import MemoryBridge
    
    bridge = MemoryBridge()
    
    if action == "search" and query:
        results = bridge.search_memories(query, namespace, limit=10)
        if not results:
            console.print("[yellow]No memories found.[/yellow]")
        else:
            table = Table(title=f"Memory Search: '{query}'")
            table.add_column("Score", justify="right")
            table.add_column("Content")
            table.add_column("Source")
            
            for r in results:
                table.add_row(
                    f"{r['score']:.3f}",
                    r["content"][:80] + "..." if len(r["content"]) > 80 else r["content"],
                    r.get("source", ""),
                )
            
            console.print(table)
    
    elif action == "index" and project_path:
        count = bridge.index_project(str(project_path), namespace)
        console.print(f"[green]✓[/green] Indexed {count} files from {project_path}")
    
    elif action == "stats":
        stats = bridge.stats(namespace)
        table = Table(title="Memory Stats")
        table.add_column("Metric")
        table.add_column("Value")
        table.add_row("Backend", stats["backend"])
        table.add_row("Records", str(stats["count"]))
        table.add_row("Namespaces", ", ".join(stats["namespaces"]) if stats["namespaces"] else "none")
        console.print(table)
    
    elif action == "clear":
        count = bridge.clear(namespace)
        console.print(f"[yellow]Cleared {count} memories from '{namespace}'[/yellow]")
    
    else:
        console.print("[red]Invalid action. Use: search, index, stats, clear[/red]")


def main():
    """Entry point for the CLI."""
    app()


if __name__ == "__main__":
    main()
