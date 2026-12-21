import typer

from edgekit.exit_codes import ExitCode


def run() -> None:
    """Detect the device and versions, and test that each component actually works; never changes anything."""
    typer.echo("doctor: not implemented yet", err=True)
    raise typer.Exit(ExitCode.CANNOT_RUN)
