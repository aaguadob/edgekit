import typer

from edgekit.exit_codes import ExitCode


def run() -> None:
    """Create the folder and deploy.yaml for one model deployment."""
    typer.echo("init: not implemented yet", err=True)
    raise typer.Exit(ExitCode.CANNOT_RUN)
