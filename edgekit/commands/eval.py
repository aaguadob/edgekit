import typer

from edgekit.exit_codes import ExitCode


def run() -> None:
    """Measure accuracy (mAP) of each engine against the original model."""
    typer.echo("eval: not implemented yet", err=True)
    raise typer.Exit(ExitCode.CANNOT_RUN)
