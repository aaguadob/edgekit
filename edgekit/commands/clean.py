import typer

from edgekit.exit_codes import ExitCode


def run() -> None:
    """Report, and with --apply delete, engines beaten on both speed and accuracy, and unused Docker items."""
    typer.echo("clean: not implemented yet", err=True)
    raise typer.Exit(ExitCode.CANNOT_RUN)
