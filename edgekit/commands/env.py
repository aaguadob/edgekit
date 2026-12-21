import typer

from edgekit.exit_codes import ExitCode


def run() -> None:
    """Build a container image in which doctor passes: registry first, agents only if allowed and needed."""
    typer.echo("env: not implemented yet", err=True)
    raise typer.Exit(ExitCode.CANNOT_RUN)
