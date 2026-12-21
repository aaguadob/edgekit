import typer

from edgekit.exit_codes import ExitCode


def run() -> None:
    """Run the chain, choose the fastest engine within the accuracy and latency limits, or refuse and explain."""
    typer.echo("deploy: not implemented yet", err=True)
    raise typer.Exit(ExitCode.CANNOT_RUN)
