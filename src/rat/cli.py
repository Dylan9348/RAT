import click

from .commands.init import init


@click.group
def cli():
    """
    RAT: Request API Testing
    """

cli.add_command(init)
