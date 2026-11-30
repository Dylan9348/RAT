import click

from ..core.rat_initialize import initialize
from ..helpers.formatting import Logger


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
def init():
    initialize()
    Logger.ok("initialized")
