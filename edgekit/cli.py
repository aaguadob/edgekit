"""Typer entry point: registers one command per module in edgekit.commands."""

import typer

from edgekit.commands import bench, clean, deploy, doctor, export, init
from edgekit.commands import env as env_cmd
from edgekit.commands import eval as eval_cmd

app = typer.Typer(no_args_is_help=True, add_completion=False)

app.command("doctor")(doctor.run)
app.command("env")(env_cmd.run)
app.command("init")(init.run)
app.command("export")(export.run)
app.command("bench")(bench.run)
app.command("eval")(eval_cmd.run)
app.command("deploy")(deploy.run)
app.command("clean")(clean.run)
