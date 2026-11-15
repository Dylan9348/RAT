import click

from ..core.rat_initialize import initialize
from ..helpers.formatting import Logger


@click.command
def init():
    initialize()
    Logger.success("initialized")
