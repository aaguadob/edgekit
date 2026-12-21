import typer

from edgekit.exit_codes import ExitCode


def run() -> None:
    """Measure latency of each engine (model-only and end-to-end); no accuracy."""
    typer.echo("bench: not implemented yet", err=True)
    raise typer.Exit(ExitCode.CANNOT_RUN)
