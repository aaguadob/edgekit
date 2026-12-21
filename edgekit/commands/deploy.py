import typer

from edgekit.exit_codes import ExitCode


def run() -> None:
    """Run the chain, choose the most accurate engine that meets the latency target, or refuse and explain."""
    typer.echo("deploy: not implemented yet", err=True)
    raise typer.Exit(ExitCode.CANNOT_RUN)
