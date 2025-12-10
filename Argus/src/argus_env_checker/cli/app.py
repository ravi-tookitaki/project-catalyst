from __future__ import annotations

from pathlib import Path
import typer

app = typer.Typer(add_completion=False, help="Argus Environment Checker CLI")


@app.command()
def run(
    env: Path = typer.Option(..., exists=True, dir_okay=False, readable=True, help="Path to .env file"),
    rules: Path = typer.Option(..., exists=True, dir_okay=False, readable=True, help="Path to rules.yaml"),
    repos: Path = typer.Option(..., exists=True, dir_okay=False, readable=True, help="Path to repos.yaml"),
):
    """Run all environment checks.

    This is a scaffold command. Implement the orchestration by importing checks
    from `argus_env_checker.checks` and integrations from `argus_env_checker.integrations`.
    """
    typer.echo(f"Env file: {env}")
    typer.echo(f"Rules file: {rules}")
    typer.echo(f"Repos file: {repos}")
    typer.echo("Checker CLI scaffold ready. Implement checks under src/argus_env_checker/checks/.")
