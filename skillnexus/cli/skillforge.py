"""
SkillForge CLI — skill creation, testing, and development toolkit.

Provides interactive and command-line interfaces for creating new USF skills,
running the skill development lifecycle, and managing skill projects.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

import typer
import yaml
from rich.console import Console
from rich.prompt import Prompt, Confirm
from rich.panel import Panel

from skillnexus.core.spec import SkillSpec, SkillCategory, SkillInput, SkillOutput, SkillExample

app = typer.Typer(
    name="skillforge",
    help="SkillForge — create, test, and publish AI skills",
    add_completion=True,
)

console = Console()

SKILL_TEMPLATE = """# {title}
spec_version: "1.0"
name: "{name}"
title: "{title}"
description: "{description}"
category: {category}
tags: [{tags}]

inputs:
{inputs_yaml}

outputs:
  format: markdown
  description: "Analysis results with actionable recommendations"

prompt_template: |
  {prompt_template}

system_prompt: |
  You are an expert {domain} assistant. Provide thorough, accurate, and actionable responses.

examples:
  - name: "Basic usage"
    description: "A simple example of using this skill"
    inputs:
{examples_yaml}
"""


@app.command()
def init(
    name: str = typer.Argument(..., help="Skill name (kebab-case)"),
    category: str = typer.Option("custom", "--category", "-c", help="Skill category"),
    description: Optional[str] = typer.Option(None, "--description", "-d", help="Skill description"),
    interactive: bool = typer.Option(False, "--interactive", "-i", help="Interactive mode"),
):
    """Create a new skill from template or interactively."""
    
    if interactive:
        _create_interactive(name)
    else:
        _create_from_template(name, category, description)


def _create_from_template(name: str, category: str, description: Optional[str] = None):
    """Create skill from template with minimal prompts."""
    title = name.replace("-", " ").title()
    desc = description or f"A {title} skill for AI-powered assistance"
    
    # Generate the skill file
    skill_data = {
        "spec_version": "1.0",
        "name": name,
        "title": title,
        "description": desc,
        "category": category,
        "tags": [category, "skillnexus"],
        "inputs": [
            {"name": "query", "type": "string", "description": "The query or task to process", "required": True},
            {"name": "context", "type": "string", "description": "Additional context", "required": False, "default": ""},
        ],
        "outputs": {
            "format": "markdown",
            "description": "Processed results with recommendations"
        },
        "prompt_template": (
            f"Process the following request related to {title}:\n\n"
            "**Query:** {query}\n\n"
            "**Additional Context:** {context}\n\n"
            "Provide a comprehensive response with:\n"
            "1. Analysis of the request\n"
            "2. Key insights and findings\n"
            "3. Actionable recommendations"
        ),
        "system_prompt": (
            f"You are an expert in {title}. "
            "Provide thorough, accurate, and actionable responses."
        ),
        "examples": [
            {
                "name": "Basic query",
                "description": "A simple query example",
                "inputs": {
                    "query": "Analyze the current state of AI agent technology",
                    "context": "Focus on open-source tools and frameworks"
                }
            }
        ],
        "metadata": {
            "author": os.environ.get("USER", "anonymous"),
            "version": "1.0.0",
            "license": "MIT",
        },
    }
    
    output_file = Path(f"{name}.skill.yaml")
    with open(output_file, "w", encoding="utf-8") as f:
        yaml.dump(skill_data, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
    
    console.print(f"[green]✓[/green] Created skill: {output_file}")
    console.print(f"\nNext steps:")
    console.print(f"  1. Edit [bold]{output_file}[/bold] to customize your skill")
    console.print(f"  2. Run [bold]skillnexus validate {output_file}[/bold] to validate")
    console.print(f"  3. Run [bold]skillnexus run {output_file} --platform generic[/bold] to test")


def _create_interactive(name: str):
    """Create skill with interactive prompts."""
    console.print(Panel.fit(
        "[bold]SkillForge — Interactive Skill Creator[/bold]",
        border_style="cyan"
    ))
    
    title = Prompt.ask("Skill title", default=name.replace("-", " ").title())
    description = Prompt.ask("Description", default=f"A {title} skill")
    category = Prompt.ask(
        "Category",
        choices=[c.value for c in SkillCategory],
        default="custom"
    )
    tags_input = Prompt.ask("Tags (comma-separated)", default=category)
    tags = [t.strip() for t in tags_input.split(",") if t.strip()]
    
    console.print("\n[yellow]Input Parameters[/yellow]")
    inputs = []
    while Confirm.ask("Add an input parameter?", default=True):
        inp_name = Prompt.ask("  Name")
        inp_type = Prompt.ask("  Type", choices=["string", "number", "boolean", "file", "array", "object"], default="string")
        inp_desc = Prompt.ask("  Description", default="")
        inp_required = Confirm.ask("  Required?", default=False)
        inp_default = Prompt.ask("  Default value (optional)", default="") if not inp_required else None
        
        inputs.append({
            "name": inp_name,
            "type": inp_type,
            "description": inp_desc,
            "required": inp_required,
            "default": inp_default if inp_default else None,
        })
    
    console.print("\n[yellow]Prompt Template[/yellow]")
    console.print("Enter the prompt template (use {input_name} for variables).")
    console.print("Type 'END' on a new line to finish:")
    
    prompt_lines = []
    while True:
        line = Prompt.ask("", default="")
        if line.strip() == "END":
            break
        prompt_lines.append(line)
    
    prompt_template = "\n".join(prompt_lines)
    
    # Build skill data
    skill_data = {
        "spec_version": "1.0",
        "name": name,
        "title": title,
        "description": description,
        "category": category,
        "tags": tags,
        "inputs": inputs,
        "outputs": {
            "format": "markdown",
            "description": "Generated output"
        },
        "prompt_template": prompt_template,
        "metadata": {
            "author": os.environ.get("USER", "anonymous"),
            "version": "1.0.0",
            "license": "MIT",
        },
    }
    
    output_file = Path(f"{name}.skill.yaml")
    with open(output_file, "w", encoding="utf-8") as f:
        yaml.dump(skill_data, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
    
    console.print(f"\n[green]✓[/green] Created skill: {output_file}")
    console.print(f"Run [bold]skillnexus validate {output_file}[/bold] to check your skill")


@app.command()
def validate(
    skill_file: Path = typer.Argument(..., help="Path to .skill.yaml file"),
):
    """Validate a skill and show detailed feedback."""
    if not skill_file.exists():
        console.print(f"[red]Error:[/red] File not found: {skill_file}")
        raise typer.Exit(1)

    from skillnexus.core.validator import SkillValidator
    
    try:
        with open(skill_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        skill = SkillSpec.from_dict(data)
    except Exception as e:
        console.print(f"[red]Parse error:[/red] {e}")
        raise typer.Exit(1)
    
    validator = SkillValidator()
    report = validator.validate(skill)
    
    if report.valid:
        console.print(f"[green]✓[/green] All checks passed! Score: {report.score:.0f}/100")
    else:
        console.print(f"[red]✗[/red] Validation failed. Score: {report.score:.0f}/100")
    
    for issue in report.issues:
        icon = {"error": "✗", "warning": "⚠", "info": "ℹ"}.get(issue.severity, "•")
        color = {"error": "red", "warning": "yellow", "info": "blue"}.get(issue.severity, "white")
        console.print(f"  [{color}]{icon} {issue.message}[/{color}]")
        if issue.suggestion:
            console.print(f"    [dim]→ {issue.suggestion}[/dim]")


@app.command()
def test(
    skill_file: Path = typer.Argument(..., help="Path to .skill.yaml file"),
    platform: str = typer.Option("generic", "--platform", "-p"),
    example: int = typer.Option(0, "--example", "-e", help="Example index to run (0=all)"),
):
    """Test a skill with its defined examples."""
    if not skill_file.exists():
        console.print(f"[red]Error:[/red] File not found: {skill_file}")
        raise typer.Exit(1)

    from skillnexus.core.runtime import SkillRuntime, TargetPlatform
    
    try:
        with open(skill_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        skill = SkillSpec.from_dict(data)
    except Exception as e:
        console.print(f"[red]Parse error:[/red] {e}")
        raise typer.Exit(1)
    
    if not skill.examples:
        console.print("[yellow]No examples defined in this skill[/yellow]")
        raise typer.Exit(0)
    
    runtime = SkillRuntime()
    target = TargetPlatform(platform)
    
    examples_to_run = [skill.examples[example]] if example > 0 else skill.examples
    
    for i, ex in enumerate(examples_to_run):
        console.print(f"\n[bold]Example {i+1}:[/bold] {ex.name}")
        
        result = runtime.execute(skill, ex.inputs, target)
        
        if result.success:
            console.print(f"  [green]✓[/green] Passed ({result.duration_ms:.0f}ms, {result.tokens_used} tokens)")
            console.print(f"  Output preview: {result.output[:100]}...")
        else:
            console.print(f"  [red]✗[/red] Failed: {result.error}")


@app.command()
def list_categories():
    """List all available skill categories."""
    from skillnexus.core.spec import SkillCategory
    
    table = __import__("rich.table").Table(title="Skill Categories")
    table.add_column("Category", style="bold")
    table.add_column("Value")
    
    for cat in SkillCategory:
        table.add_row(cat.name, cat.value)
    
    console.print(table)


def main():
    app()


if __name__ == "__main__":
    main()
