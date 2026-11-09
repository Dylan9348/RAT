import click

from ..core.rat_initialize import initialize

@click.command
def init():
    initialize()
